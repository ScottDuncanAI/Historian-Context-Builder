import asyncio
import csv
import sys
from pathlib import Path

import pytest
from hcb.export import build, load, records
from hcb.query import Catalog
from hcb.tables import read
from hcb.validate import audit
from openpyxl import load_workbook

CASE = Path(__file__).resolve().parents[1] / "examples/historianrca"
TAGS = CASE / "tags.csv"
OPTS = {"evidence": CASE / "evidence.csv", "policy": CASE / "policy.json"}


def put(p, data):
    p.write_text(data, encoding="utf-8")
    return p


def decide(out, path, select=lambda s: True, changes=None):
    wb = load_workbook(out / "engineering_review.xlsx")
    ws = wb.active
    for row in list(ws.rows)[1:]:
        cols = dict(zip([c.value for c in ws[1]], row))
        if select(cols["tag"].value):
            for k, v in dict(
                decision="approve",
                reviewer="simulated test",
                reason="test fixture",
                **(changes or {}),
            ).items():
                cols[k].value = v
    wb.save(path)
    wb.close()
    return path


@pytest.fixture(scope="module")
def rca(tmp_path_factory):
    out = tmp_path_factory.mktemp("plant") / "context"
    report = build(TAGS, out, **OPTS)
    assert report["status"] == {"proposed": 69, "review": 21}
    assert report["issue_counts"] == {
        "missing state labels": 15,
        "repeated description in unit": 8,
    }
    return out


def test_reference(rca, tmp_path):
    rows = records(rca)
    assert len({s["canonical_name"] for s in rows}) == len(rows) == 90
    assert [s["tag"] for s in rows] == [r["tag"] for r in read(TAGS)]
    truth = put(
        tmp_path / "ref.csv",
        "tag,asset,instrument,role,units\nTIC-101.PV,TK-101,TT-101,PV,degC\nFIC-201.PV,E-101,FT-201,PV,kg/h\nLIC-101.PV,TK-101,LT-101,PV,m\nTV-101.POS,TV-101,,FB,%\nFIC-201.OP,TV-101,,OP,%\n",
    )
    result = audit(rca, TAGS, truth=truth, **OPTS)
    assert result["reference_fields_checked"] == 18 and result["errors"] == []


@pytest.mark.parametrize(
    "text,role,point",
    [
        ("What was the tank temperature yesterday", "PV", "TIC-101.PV"),
        ("tank temperature setpoint", "SP", "TIC-101.SP"),
        ("actual steam valve position", "FB", "TV-101.POS"),
        ("steam valve command", "OP", "FIC-201.OP"),
        ("steam flow", "PV", "FIC-201.PV"),
        ("FT-201", "PV", "FIC-201.PV"),
        ("steam flow target", "SP", "FIC-201.SP"),
        ("redundant level", "IND", "LI-102"),
        ("process side duty", "CALC", "CALC-DUTY-PROC"),
        ("steam side duty", "CALC", "CALC-DUTY"),
    ],
)
def test_query(rca, text, role, point):
    result = Catalog(rca).resolve_measurement(text, role=role)
    assert result["status"] == "review"
    assert [s["tag"] for s in result["candidates"]] == [point]


def test_uncertainty(rca):
    c = Catalog(rca)
    assert (
        c.resolve_measurement("cooling water skid flow", role="PV")["status"]
        == "ambiguous"
    )
    assert c.resolve_measurement("unknown vibration")["status"] == "missing"
    assert len(c.get_control_loop("TIC-101")) == 4
    assert c.get_related_assets("TIC-101", "CASCADES_TO")[0]["target"] == "FIC-201"
    ident = c.search_tags("CALC-EBAL")[0]["signal_id"]
    assert len(c.get_calculation_lineage(ident)) == 7
    with pytest.raises(ValueError, match="approved"):
        c.get_historian_data(ident, "a", "b")


def test_damaged_dictionary(tmp_path, rca):
    rows = read(TAGS)
    by = {r["tag"]: r for r in rows}
    for tag in ("TIC-101.PV", "LIC-101.PV", "FIC-201.PV", "TI-100", "TI-102"):
        by[tag].update(description="TBD", units="", role="")
    by["TIC-101.SP"]["units"] = "barg"
    by["FIC-201.OP"]["description"] = "Stem position feedback"
    by["FI-101"]["range_lo"] = "300"
    by["TI-201"]["asset"] = "Unrelated pump"
    by["LIC-101.SP"]["role"] = "PV"
    rows.append(by["TI-901"].copy())
    damaged = tmp_path / "damaged.csv"
    with damaged.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*rows[0], "asset"])
        w.writeheader()
        w.writerows(rows)
    out = tmp_path / "out"
    result = build(damaged, out, previous=rca, **OPTS)
    assert result["total"] == 91
    assert result["issue_counts"]["duplicate identity"] == 2
    clean = {s["tag"]: s for s in records(rca)}
    new = {s["tag"]: s for s in records(out)}
    for t in ("TIC-101.PV", "LIC-101.PV", "FIC-201.PV", "TI-100", "TI-102"):
        for k in ("description", "role", "units"):
            assert new[t][k] == clean[t][k]
        assert new[t]["raw"]["description"] == "TBD"
    for t in ("TIC-101.SP", "FIC-201.OP", "FI-101", "TI-201", "LIC-101.SP", "TI-901"):
        assert new[t]["status"] == "review"
    assert len(load(out / "changes.json")["changed"]) >= 10


def test_workbook(tmp_path, rca):
    rev = decide(rca, tmp_path / "decisions.xlsx", lambda t: t == "TIC-101.PV")
    out = tmp_path / "approved"
    build(TAGS, out, review=rev, **OPTS)
    samples = put(
        tmp_path / "samples.csv",
        "source,tag,timestamp,value,quality\nHistorianRCA,TIC-101.PV,2026-01-01T00:00:00Z,75,Good\nHistorianRCA,TIC-101.SP,2026-01-01T00:00:00Z,77,Good\n",
    )
    c = Catalog(out, samples)
    res = c.resolve_measurement("tank temperature", role="PV")
    assert res["status"] == "resolved"
    ident = res["candidates"][0]["signal_id"]
    assert (
        len(c.get_historian_data(ident, "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z"))
        == 1
    )
    assert (
        len(
            [
                r
                for r in read(out / "pi_af/attribute_mappings.xlsx")
                if r["configstring"]
            ]
        )
        == 1
    )
    wrong = put(tmp_path / "wrong.csv", "tag,role\nTIC-101.PV,OP\n")
    assert audit(out, TAGS, truth=wrong, review=rev, **OPTS)["result"] == "FAIL"
    with pytest.raises(ValueError):
        c.get_tag_context(ident)
    with pytest.raises(ValueError):
        Catalog(out)
    changed = put(
        tmp_path / "renamed.csv",
        TAGS.read_text().replace("Tank temperature,", "Incorrect,"),
    )
    assert (
        build(changed, tmp_path / "stale", review=rev, **OPTS)["issue_counts"][
            "stale review"
        ]
        == 1
    )


def test_server(rca):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def exercise():
        settings = StdioServerParameters(
            command=sys.executable, args=["-m", "hcb.cli", "serve", str(rca)]
        )
        async with stdio_client(settings) as (rd, wr):  # noqa: SIM117
            async with ClientSession(rd, wr) as client:
                await client.initialize()
                assert len((await client.list_tools()).tools) == 9
                r = await client.call_tool(
                    "resolve_measurement", {"text": "FT-201", "role": "PV"}
                )
                assert not r.isError and "FIC-201.PV" in r.content[0].text

    asyncio.run(exercise())
