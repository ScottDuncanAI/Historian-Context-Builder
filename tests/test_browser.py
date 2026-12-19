"""tag_hierarchy.html: coverage, missing fields, repeated names and safe text."""

from collections import Counter
from pathlib import Path

import pytest
from hcb import browser
from hcb.export import build, records
from hcb.reconcile import reconcile
from hcb.validate import audit

CASE = Path(__file__).resolve().parents[1] / "examples/historianrca"
TAGS = CASE / "tags.csv"
OPTS = {"evidence": CASE / "evidence.csv", "policy": CASE / "policy.json"}
ROW = {
    "tag": "PT-9",
    "source": "H1",
    "site": "S",
    "area": "A",
    "unit": "U1",
    "asset": "P-101",
    "property": "suction_pressure",
    "description": "Pump suction pressure",
    "role": "PV",
    "units": "barg",
    "asset_class": "Pump",
    "loop": "",
}


def signals(*rows):
    return reconcile([ROW | r for r in rows], [], {}, {}, [])[0]


def walk(nodes, path=()):
    """Yield (path of labels, equipment node) for every equipment item."""
    for n in nodes:
        if n["level"] == "equipment":
            yield path + (n["label"],), n
        else:
            yield from walk(n["children"], path + (n["label"],))


def members(tree):
    return [i for _, eq in walk(tree) for g in eq["groups"] for i in g["signals"]]


@pytest.fixture(scope="module")
def rca(tmp_path_factory):
    out = tmp_path_factory.mktemp("browse") / "context"
    build(TAGS, out, **OPTS)
    return out


def test_every_signal_once(rca):
    ss = records(rca)
    page = browser.extract(rca / "tag_hierarchy.html")
    assert page == browser.payload(ss)
    assert [s["signal_id"] for s in page["signals"]] == [s["signal_id"] for s in ss]
    assert sorted(members(page["tree"])) == list(range(len(ss)))
    assert page["total"] == 90 and page["status"] == {"proposed": 69, "review": 21}
    # Site is the top level: no invented Plant level, no Unassigned branch here.
    assert [n["label"] for n in page["tree"]] == ["DEMO"]
    for path, eq in walk(page["tree"]):
        for g in eq["groups"]:
            for i in g["signals"]:
                s = ss[i]
                assert path == (s["site"], s["area"], s["unit"], s["asset"])
                assert g["loop"] == s["loop"]
                assert g["source"] == (s["source"] if s["loop"] else "")


def test_real_loop_matches_catalogue(rca):
    ss = records(rca)
    page = browser.extract(rca / "tag_hierarchy.html")
    eq = dict(walk(page["tree"]))[("DEMO", "SIM", "TK-101", "E-101")]
    loops = {
        g["label"]: [(ss[i]["role"], ss[i]["tag"]) for i in g["signals"]]
        for g in eq["groups"]
    }
    assert loops["FIC-201"] == [
        ("PV", "FIC-201.PV"),
        ("SP", "FIC-201.SP"),
        ("MODE", "FIC-201.MODE"),
    ]
    assert "No loop recorded" in loops
    # The controller output is recorded against the valve, and stays there.
    tv = dict(walk(page["tree"]))[("DEMO", "SIM", "TK-101", "TV-101")]
    assert {g["label"]: [ss[i]["tag"] for i in g["signals"]] for g in tv["groups"]} == {
        "FIC-201": ["FIC-201.OP"],
        "No loop recorded": ["TV-101.POS"],
    }


def test_checker_catches_edited_page(rca, tmp_path):
    import shutil

    copy = tmp_path / "copy"
    shutil.copytree(rca, copy)
    page = copy / "tag_hierarchy.html"
    page.write_text(
        page.read_text(encoding="utf-8").replace(
            '"status":"proposed"', '"status":"approved"', 1
        ),
        encoding="utf-8",
    )
    result = audit(copy, TAGS, **OPTS)
    assert result["result"] == "FAIL"
    assert "altered export tag_hierarchy.html" in result["errors"]
    assert "tag_hierarchy mismatch" in result["errors"]


def test_missing_hierarchy_and_loop():
    ss = signals(
        {"tag": "A", "loop": "PIC-1"},
        {"tag": "B", "unit": ""},
        {"tag": "C", "asset": "TBD", "loop": "PIC-1"},
        {"tag": "D", "site": "", "area": "", "unit": "", "asset": ""},
        {"tag": "E", "loop": "TBD"},
    )
    page = browser.payload(ss)
    tree = page["tree"]
    assert [n["label"] for n in tree] == ["S", "Unassigned"]
    assert tree[-1]["level"] == "unassigned"
    found = {
        ss[i]["tag"]: (path, g)
        for path, eq in walk(tree)
        for g in eq["groups"]
        for i in g["signals"]
    }
    assert sorted(found) == ["A", "B", "C", "D", "E"]
    assert (
        found["A"][0] == ("S", "A", "U1", "P-101") and found["A"][1]["label"] == "PIC-1"
    )
    assert found["B"][0] == ("Unassigned", "S", "A", "Unit not recorded", "P-101")
    assert found["C"][0] == (
        "Unassigned",
        "S",
        "A",
        "U1",
        "Equipment not recorded (TBD)",
    )
    assert found["C"][1]["label"] == "PIC-1"
    assert found["D"][0] == (
        "Unassigned",
        "Site not recorded",
        "Area not recorded",
        "Unit not recorded",
        "Equipment not recorded",
    )
    # A placeholder loop is not treated as a loop; the original value is kept.
    assert found["E"][1]["label"] == "No loop recorded" and found["E"][1]["unrecorded"]
    e = page["signals"][[s["tag"] for s in ss].index("E")]
    assert e["loop"] == "TBD" and e["unrecorded"] == ["loop"]
    assert page["signals"][[s["tag"] for s in ss].index("D")]["unrecorded"] == [
        "site",
        "area",
        "unit",
        "asset",
        "loop",
    ]


def test_repeated_equipment_and_loops_across_units():
    ss = signals(
        {"tag": "U1.FIC-1.PV", "loop": "FIC-1", "unit": "U1"},
        {"tag": "U1.FIC-1.SP", "loop": "FIC-1", "unit": "U1", "role": "SP"},
        {"tag": "U2.FIC-1.PV", "loop": "FIC-1", "unit": "U2"},
        {
            "tag": "U2.FIC-1.OP",
            "loop": "FIC-1",
            "unit": "U2",
            "role": "OP",
            "units": "%",
        },
        {"tag": "U2.TI-5", "unit": "U2", "role": "IND"},
    )
    page = browser.payload(ss)
    eqs = list(walk(page["tree"]))
    assert [p for p, _ in eqs] == [("S", "A", "U1", "P-101"), ("S", "A", "U2", "P-101")]
    ids = [eq["id"] for _, eq in eqs] + [g["id"] for _, eq in eqs for g in eq["groups"]]
    assert len(ids) == len(set(ids))
    tags = {
        p[2]: {g["label"]: [ss[i]["tag"] for i in g["signals"]] for g in eq["groups"]}
        for p, eq in eqs
    }
    assert tags == {
        "U1": {"FIC-1": ["U1.FIC-1.PV", "U1.FIC-1.SP"]},
        "U2": {
            "FIC-1": ["U2.FIC-1.PV", "U2.FIC-1.OP"],
            "No loop recorded": ["U2.TI-5"],
        },
    }


def test_text_is_inert(tmp_path):
    nasty = '</script><img src=x onerror="alert(1)"> & <b>bold</b> \u2028 \u00b0C'
    ss = signals({"tag": "X-1</script>", "description": nasty, "asset": "<P&ID>"})
    path = tmp_path / "tag_hierarchy.html"
    browser.write(path, ss)
    text = path.read_text(encoding="utf-8")
    data = text[text.index('id="catalogue-data"') :]
    assert (
        "</script><img" not in text and "<b>bold" not in text and "<P&ID>" not in data
    )
    page = browser.extract(path)
    assert page["signals"][0]["description"] == ss[0]["description"]
    assert ss[0]["description"].startswith('</script><img src=x onerror="alert(1)">')
    assert page["signals"][0]["tag"] == "X-1</script>"
    assert [p for p, _ in walk(page["tree"])] == [("S", "A", "U1", "<P&ID>")]
    # The script renders text nodes only and the page cannot load anything.
    assert "innerHTML" not in text and "default-src 'none'" in text
    assert "http://" not in text and "https://" not in text


def test_counts_cover_build_outputs(rca):
    page = browser.extract(rca / "tag_hierarchy.html")
    roles = Counter(s["role"] for s in page["signals"])
    assert roles == Counter(s["role"] for s in records(rca))
    assert (rca / "asset_hierarchy.xlsx").exists() and (
        rca / "data_quality_report.html"
    ).exists()


@pytest.mark.parametrize(
    "example,opts",
    [("historianrca", OPTS), ("tag-browser", {})],
)
def test_committed_examples_are_current(tmp_path, example, opts):
    """The pages in examples/*/results must match a fresh build. Rebuild them if this fails."""
    folder = CASE.parent / example
    out = tmp_path / "out"
    build(folder / "tags.csv", out, **opts)
    fresh = (out / "tag_hierarchy.html").read_text(encoding="utf-8")
    assert (folder / "results/tag_hierarchy.html").read_text(encoding="utf-8") == fresh
