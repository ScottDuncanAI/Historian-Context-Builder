import pytest
from hcb.export import build, records
from hcb.query import Catalog
from hcb.reconcile import reconcile
from hcb.tables import read
from hcb.validate import audit

BASE = {
    "tag": "PT-9",
    "source": "H1",
    "site": "S",
    "area": "A",
    "unit": "U",
    "asset": "P-9",
    "property": "suction_pressure",
    "description": "Pump suction pressure",
    "role": "PV",
    "units": "barg",
    "asset_class": "Pump",
}


def run(*rows, approve=False, graph=None):
    signals, _ = reconcile(rows, [], {}, graph or {}, [])
    if approve:
        reviews = [
            {
                "signal_id": s["signal_id"],
                "fingerprint": s["fingerprint"],
                "decision": "approve",
                "reviewer": "test",
                "reason": "simulated",
            }
            for s in signals
        ]
        signals, _ = reconcile(rows, [], {}, graph or {}, reviews)
    return signals


@pytest.mark.parametrize(
    "change",
    [
        {"description": "Pump discharge pressure"},
        {"property": "temperature", "units": "degC"},
        {"property": "flow", "description": "feed flow"},
        {"role": "PV", "description": "Pressure setpoint"},
        {"role": "TRAVEL"},
        {"site": ""},
        {"description": "TBD", "property": ""},
        {"range_lo": "10", "range_hi": "2"},
        {"range_lo": "nan", "range_hi": "2"},
        {"tag": "  PT-9"},
        {"units": ""},
        {"role": "CALC", "inputs": "missing", "formula": "missing * 3"},
    ],
)
def test_defects(change):
    assert run(BASE | change, approve=True)[0]["status"] == "review"


def test_point_id():
    old = run(BASE | {"point_id": "17"})[0]
    new = run(BASE | {"point_id": "17", "tag": "PT-10"})[0]
    assert old["signal_id"] == new["signal_id"]
    assert old["fingerprint"] != new["fingerprint"]
    assert run(BASE, BASE | {"tag": "PT-8"})[0]["issues"] == [
        "name collision",
        "repeated description in unit",
    ]
    assert (
        run(BASE, BASE | {"source": "H2", "area": "B"}, approve=True)[0]["status"]
        == "approved"
    )


def test_graph():
    g = {
        "nodes": [
            {"id": "PT-9", "type": "Instrument"},
            {"id": "P-9", "type": "Equipment"},
        ],
        "edges": [
            {"type": "MEASURES", "source": "PT-9", "target": "P-9", "confidence": 0.98}
        ],
    }
    s = run(BASE | {"asset": ""}, graph=g)[0]
    assert s["asset"] == "P-9" and s["instrument"] == "PT-9"
    g["edges"][0]["confidence"] = 0.5
    assert not run(BASE | {"asset": ""}, graph=g)[0]["asset"]
    g["nodes"][1]["type"] = "PipeSegment"
    g["edges"][0]["confidence"] = 1
    s = run(BASE | {"asset": ""}, graph=g)[0]
    assert not s["asset"] and s["location"] == "P-9"
    g["nodes"].pop()
    with pytest.raises(ValueError):
        run(BASE, graph=g)


def test_alias_headers_and_formulas(tmp_path):
    f = tmp_path / "input.csv"
    f.write_bytes(
        "Point Name;Descriptor;EngUnits;Role;Process Unit\n=2+2;Feed température;°C;PV;U".encode(
            "cp1252"
        )
    )
    out = tmp_path / "out"
    build(f, out)
    assert records(out)[0]["units"] == "degC"
    assert read(out / "engineering_review.xlsx")[0]["tag"] == "=2+2"
    assert "'=2+2" in (out / "tag_cross_reference.csv").read_text(encoding="utf-8-sig")
    (out / "naming_convention.md").write_text("modified")
    assert audit(out, f)["result"] == "FAIL"
    with pytest.raises(ValueError):
        Catalog(out)


@pytest.mark.parametrize(
    "body", ["Tag,Point Name\na,b", "tag,desc\nx,y,z", "name,,x\nx,y,z", "tag\n"]
)
def test_bad_headers(tmp_path, body):
    f = tmp_path / "t.csv"
    f.write_text(body)
    with pytest.raises(ValueError):
        build(f, tmp_path / "o")


def test_correction():
    row = BASE | {"asset": "OLD"}
    evidence = [
        {"source": "H1", "tag": "PT-9", "asset": "P-9", "evidence": "sheet A rev3"}
    ]
    orig = reconcile([row], evidence, {}, {}, [])[0][0]
    assert orig["conflicts"]
    d = {
        "signal_id": orig["signal_id"],
        "fingerprint": orig["fingerprint"],
        "asset": "P-9",
        "decision": "approve",
        "reviewer": "test",
        "reason": "sheet A walkdown",
    }
    fixed = reconcile([row], evidence, {}, {}, [d])[0][0]
    assert fixed["status"] == "approved" and fixed["asset"] == "P-9"
    assert fixed["raw"]["asset"] == "OLD" and fixed["conflicts"]


def test_placeholder_repair():
    result = run(BASE | {"description": "TBD"})[0]
    assert result["status"] == "proposed"
    assert result["description"] == "P-9 suction pressure process value"
    assert result["changes"] == [
        ["description", "TBD", result["description"], "structured fields"]
    ]


def test_formula_gaps():
    result = run(
        BASE,
        BASE
        | {
            "tag": "D",
            "role": "CALC",
            "property": "derived",
            "formula": "PT-9 + E",
            "inputs": "E",
        },
    )[1]
    assert "missing formula input PT-9" in result["issues"]
    assert "invalid input E" in result["issues"]


def test_unit_column_holding_engineering_units():
    s = run({**BASE, "unit": "barg", "units": ""})[0]
    assert "unit looks like engineering units. Map that column to units" in s["issues"]
    assert s["status"] == "review"
    assert not any("engineering units" in i for i in run(BASE)[0]["issues"])
    percent = run({**BASE, "unit": "%"})[0]
    assert any("engineering units" in i for i in percent["issues"])
    blank = run({**BASE, "unit": ""})[0]
    assert "missing unit" in blank["issues"]
    assert not any("engineering units" in i for i in blank["issues"])


def decide(rows, decisions, evidence=()):
    first, _ = reconcile(rows, list(evidence), {}, {}, [])
    reviews = [
        {
            "signal_id": s["signal_id"],
            "fingerprint": s["fingerprint"],
            "decision": d,
            "reviewer": "test",
            "reason": "simulated",
        }
        for s, d in zip(first, decisions)
    ]
    return reconcile(rows, list(evidence), {}, {}, reviews)[0]


def test_dimensionless_ratio_can_be_approved():
    row = BASE | {
        "tag": "RATIO", "property": "ratio", "description": "Steam to feed ratio", "units": "-",
    }
    assert "missing units" in decide([row], ["approve"])[0]["issues"]
    cited = [{"source": "H1", "tag": "RATIO", "units": "unitless", "evidence": "narrative 3"}]
    s = decide([row], ["approve"], cited)[0]
    assert s["status"] == "approved" and s["units"] == "dimensionless"
    assert not s["conflicts"] and "in dimensionless" not in s["engineering"]


@pytest.mark.parametrize(
    "description,role,flagged",
    [
        ("TIC-1 output to FIC-2 setpoint", "OP", False),
        ("TIC-1 output to FIC-2 setpoint", "PV", True),
        ("TIC-1 setpoint", "OP", True),
        ("Controller setpoint output", "OP", True),
    ],
)
def test_output_that_drives_a_setpoint(description, role, flagged):
    row = BASE | {"property": "demand", "units": "%", "description": description, "role": role}
    assert ("description suggests setpoint" in run(row)[0]["issues"]) is flagged


@pytest.mark.parametrize("out", ["exclude", "reject"])
def test_excluded_duplicate_does_not_block_the_valid_point(out):
    rows = [BASE | {"point_id": "1"}, BASE | {"point_id": "2", "tag": "pt-9"}]
    both = decide(rows, ["approve", "approve"])
    assert all("duplicate identity" in s["issues"] for s in both)
    kept, dropped = decide(rows, ["approve", out])
    assert kept["status"] == "approved" and dropped["status"] == out.rstrip("e") + "ed"


def test_instrument_tag_header(tmp_path):
    f = tmp_path / "t.csv"
    f.write_text("Point Name,InstrumentTag\nFIC-1.PV,FT-1\n")
    assert read(f) == [{"tag": "FIC-1.PV", "instrument": "FT-1"}]
