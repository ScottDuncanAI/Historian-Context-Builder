import json
from pathlib import Path

import pytest
from hcb import llm
from hcb.export import build, load, records
from hcb.query import Catalog
from hcb.tables import dump, filehash
from hcb.validate import audit

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
RCA = EXAMPLES / "historianrca"
PINE = EXAMPLES / "pine-hollow"
CASES = {
    "historianrca": (
        RCA,
        {"evidence": RCA / "evidence.csv", "policy": RCA / "policy.json"},
    ),
    "pine-hollow": (
        PINE,
        {"evidence": PINE / "instrument_index.csv", "policy": PINE / "policy.json"},
    ),
}


@pytest.fixture(scope="module")
def rca(tmp_path_factory):
    out = tmp_path_factory.mktemp("llm") / "out"
    build(RCA / "tags.csv", out, **CASES["historianrca"][1])
    return out


@pytest.mark.parametrize("name", CASES)
def test_example_context_is_current(name, tmp_path):
    folder, opts = CASES[name]
    build(folder / "tags.csv", tmp_path / "out", **opts)
    made = (tmp_path / "out/llm_context.md").read_text(encoding="utf-8")
    assert made == (folder / "results/llm_context.md").read_text(encoding="utf-8")


def test_context_holds_every_tag_and_the_links(rca):
    text = (rca / "llm_context.md").read_text(encoding="utf-8")
    listed = [
        r.split(" | ")[0][2:]
        for r in text.splitlines()
        if r.startswith("- ") and r.count(" | ") == 5
    ]
    assert sorted(listed) == sorted(s["tag"] for s in records(rca))
    assert "TIC-101 CASCADES_TO FIC-201" in text
    assert "FIC-201 ACTUATES TV-101" in text
    assert "TV-101 in TK-101 has FIC-201.OP" in text
    assert "69 proposed, 21 review" in text
    # Small enough to paste. The full records are more than ten times larger.
    assert len(text) * 10 < (rca / "model/signals.jsonl").stat().st_size


def test_checker_catches_edited_context(rca, tmp_path):
    folder, opts = CASES["historianrca"]
    out = tmp_path / "out"
    build(folder / "tags.csv", out, **opts)
    page = out / "llm_context.md"
    page.write_text(
        page.read_text(encoding="utf-8").replace("proposed", "approved"),
        encoding="utf-8",
    )
    manifest = load(out / "model/manifest.json")
    manifest["outputs"]["llm_context.md"] = filehash(page)
    dump(out / "model/manifest.json", manifest)
    assert "llm_context mismatch" in audit(out, folder / "tags.csv", **opts)["errors"]


def test_records_stay_on_one_line_and_rejected_tags_are_left_out(rca):
    ss = [dict(s) for s in records(rca)[:3]]
    ss[0]["description"] = "Tank\n## Links\n| fake | row"
    ss[1]["status"] = "rejected"
    ss[2]["status"] = "excluded"
    text = llm.render(ss, [])
    assert text.count("\n## Links") == 1
    assert "Tank ## Links / fake / row" in text
    assert ss[1]["tag"] not in text and ss[2]["tag"] not in text
    assert "2 rejected or excluded tags are left out" in text
    assert "No links between equipment or loops are recorded" in text


def test_unknown_links_are_counted_not_shown(rca):
    text = llm.render(records(rca), [{"source": "N1", "type": "PIPE", "target": "N2"}])
    assert "PIPE" not in text and "1 other links" in text


def test_symptom_words_give_leads_only(rca):
    c = Catalog(rca)
    assert [s["tag"] for s in c.search_tags("low steam flow", role="PV")] == [
        "FIC-201.PV"
    ]
    found = c.resolve_measurement("steam valve sticking")
    assert {s["tag"] for s in found["candidates"]} == {"TV-101.POS", "FIC-201.OP"}
    assert found["ignored_words"] == ["sticking"]
    assert c.resolve_measurement("why is it low")["status"] == "missing"
    assert c.resolve_measurement("steam flow", role="PV")["ignored_words"] == []


def test_relaxed_match_never_resolves(tmp_path):
    """Asking for low pressure steam must not settle on a different, approved header."""
    from test_plant import decide

    tags = tmp_path / "tags.csv"
    tags.write_text(
        "tag,description,site,area,unit,asset,property,role,units\n"
        "PI-1,Steam pressure,S,A,U,H-1,pressure,IND,barg\n",
        encoding="utf-8",
    )
    build(tags, tmp_path / "a")
    review = decide(tmp_path / "a", tmp_path / "d.xlsx")
    build(tags, tmp_path / "b", review=review)
    c = Catalog(tmp_path / "b")
    assert c.resolve_measurement("steam pressure")["status"] == "resolved"
    assert c.resolve_measurement("low steam pressure")["status"] == "review"


def test_equipment_tools_are_short(rca):
    c = Catalog(rca)
    assert [a["asset"] for a in c.search_assets("heating coil")] == ["E-101"]
    assert c.search_assets("coil", asset_class="Tank") == []
    tags = c.get_asset_tags("E-101")
    assert len(tags) == 9 and all("raw" not in s and "evidence" not in s for s in tags)
    assert len(json.dumps(tags)) < 6000
    assert [e["type"] for e in c.get_related_assets("E-101")] == ["HEATS"]
    assert {e["type"] for e in c.get_related_assets("FIC-201")} == {
        "CASCADES_TO",
        "ACTUATES",
    }
    assert c.get_tag_context(tags[0]["signal_id"])[0]["evidence"]
