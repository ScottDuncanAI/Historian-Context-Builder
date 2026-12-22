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
HOLLOW = CASE.parent / "pine-hollow"
PINE = {
    "evidence": HOLLOW / "instrument_index.csv",
    "policy": HOLLOW / "policy.json",
}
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
                assert g["label"] == browser.variable(s)


def test_variables_hold_the_tags(rca):
    ss = records(rca)
    page = browser.extract(rca / "tag_hierarchy.html")
    eqs = dict(walk(page["tree"]))

    def groups(asset):
        eq = eqs[("DEMO", "SIM", "TK-101", asset)]
        return {g["label"]: [ss[i]["tag"] for i in g["signals"]] for g in eq["groups"]}

    # Loop members stay together in PV, SP, OP order.
    assert groups("E-101")["Flow"] == ["FIC-201.PV", "FIC-201.SP", "FIC-201.MODE"]
    assert groups("TK-101")["Temperature"][:4] == [
        "TIC-101.PV",
        "TIC-101.SP",
        "TIC-101.OP",
        "TIC-101.MODE",
    ]
    # Valve demand and measured travel sit side by side on the valve.
    assert groups("TV-101") == {"Position": ["FIC-201.OP", "TV-101.POS"]}


@pytest.mark.parametrize(
    "prop,expected",
    [
        ("jacket_inlet_temperature", "Temperature"),
        ("steam_mass_flow", "Flow"),
        ("ph", "Quality"),
        ("effective_UA", "Other"),
        ("TBD", "Variable not recorded"),
        ("", "Variable not recorded"),
        # Whole words only, and the last match wins.
        ("overflow_count", "Other"),
        ("flow_valve_position", "Position"),
    ],
)
def test_variable_from_property_words(prop, expected):
    assert browser.variable({"property": prop}) == expected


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
        found["A"][0] == ("S", "A", "U1", "P-101") and found["A"][1]["label"] == "Pressure"
    )
    assert found["B"][0] == ("Unassigned", "S", "A", "Unit not recorded", "P-101")
    assert found["C"][0] == (
        "Unassigned",
        "S",
        "A",
        "U1",
        "Equipment not recorded (TBD)",
    )
    assert found["D"][0] == (
        "Unassigned",
        "Site not recorded",
        "Area not recorded",
        "Unit not recorded",
        "Equipment not recorded",
    )
    # A placeholder loop is not treated as a loop; the original value is kept.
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
        "U1": {"Pressure": ["U1.FIC-1.PV", "U1.FIC-1.SP"]},
        "U2": {"Pressure": ["U2.FIC-1.PV", "U2.FIC-1.OP", "U2.TI-5"]},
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
    [("historianrca", OPTS), ("tag-browser", {}), ("pine-hollow", PINE)],
)
def test_committed_examples_are_current(tmp_path, example, opts):
    """The pages in examples/*/results must match a fresh build. Rebuild them if this fails."""
    folder = CASE.parent / example
    out = tmp_path / "out"
    build(folder / "tags.csv", out, **opts)
    fresh = (out / "tag_hierarchy.html").read_text(encoding="utf-8")
    assert (folder / "results/tag_hierarchy.html").read_text(encoding="utf-8") == fresh


def test_pine_hollow_places_every_bare_tag(tmp_path):
    """500 tags with no descriptions or equipment, organised from the instrument index."""
    head = (HOLLOW / "tags.csv").read_text(encoding="utf-8").splitlines()[0]
    assert head == "tag,units"
    out = tmp_path / "out"
    build(HOLLOW / "tags.csv", out, **PINE)
    page = browser.extract(out / "tag_hierarchy.html")
    assert page["total"] == 500 and page["status"] == {"proposed": 500}
    assert [n["label"] for n in page["tree"]] == ["Pine Hollow Plant"]
    assert len(page["tree"][0]["children"]) == 8
    assert all(s["description"] and s["asset"] for s in page["signals"])


def test_display_branches_keep_distinct_units_and_original_codes(tmp_path):
    import json
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js needed to exercise the offline browser")
    ss = signals(
        {"tag": "A", "area": "300", "unit": "PUR"},
        {"tag": "B", "area": "400", "unit": "U2"},
        {"tag": "C", "area": "400", "unit": "U3"},
        {"tag": "D", "area": "500", "unit": "U3"},
        {"tag": "E", "area": "600", "unit": ""},
    )
    labels = [{"path": ["S", "300"], "name": "Purification"},
              {"path": ["S", "300", "PUR", "P-101"], "name": "Feed pump"}]
    path = tmp_path / "page.html"
    browser.write(path, ss, display_labels=labels)
    page = path.read_text(encoding="utf-8")
    script = page[page.index("function prepareDisplayTree"):page.index("prepareDisplayTree(DATA.tree")]
    result = subprocess.run(
        [node, "-e", script + """
const data = JSON.parse(require('fs').readFileSync(0, 'utf8'));
prepareDisplayTree(data.tree, data.signals, data.display_labels);
console.log(JSON.stringify(data.tree));
"""], input=json.dumps(browser.extract(path)), encoding="utf-8", capture_output=True, check=True)
    site, unassigned = json.loads(result.stdout)
    purification, multi, shared = site["children"]
    assert purification["label"] == "Purification (300)"
    assert purification["children"][0]["label"] == "P-101 · Feed pump"
    assert [u["value"] for u in multi["children"]] == ["U2", "U3"]
    assert shared["children"][0]["value"] == "U3"
    assert unassigned["level"] == "unassigned"
    assert browser.extract(path)["signals"][0]["unit"] == "PUR"
