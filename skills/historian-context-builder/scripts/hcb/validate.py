"""Reopen the delivered files. Distinguish consistency from physical verification."""

import html
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from . import browser, llm
from .export import load, records, tree
from .reconcile import issues, name, split
from .tables import dump, filehash, read


def audit(
    out, tags, *, evidence=None, graph=None, policy=None, review=None, truth=None
):
    out = Path(out)
    m = out / "model"
    dump(
        out / "validation.json", {"result": "FAIL", "errors": ["Validation incomplete"]}
    )
    manifest = load(m / "manifest.json")
    p = manifest["policy"]
    errors = []
    warnings = []

    def require(ok, msg):
        if not ok:
            errors.append(msg)

    for k, v in {
        "tags": tags,
        "evidence": evidence,
        "graph": graph,
        "policy": policy,
        "review": review,
    }.items():
        if k in manifest["inputs"] and not v:
            errors.append("missing validation input " + k)
        if v:
            require(filehash(v) == manifest["inputs"].get(k), "changed source " + k)
    for key, h in manifest["outputs"].items():
        f = out / key
        require(
            f.resolve().is_relative_to(out.resolve())
            and f.is_file()
            and filehash(f) == h,
            "altered export " + key,
        )
    ss = records(out)
    raw = read(tags, p.get("columns"))
    require(raw == [s["raw"] for s in ss], "inventory or raw fields changed")
    require(
        [r["tag"] for r in raw] == [s["tag"] for s in ss], "native identifiers changed"
    )
    require(
        Counter(i for a in load(m / "assets.json") for i in a["signals"])
        == Counter(s["signal_id"] for s in ss),
        "asset membership mismatch",
    )
    live = [s for s in ss if s["status"] == "approved"]
    for k in ("signal_id", "canonical_name"):
        require(len({s[k] for s in live}) == len(live), "duplicate approved " + k)
    db = sqlite3.connect(
        (m / "plant_context.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    )
    try:
        require(
            [
                json.loads(b)
                for (b,) in db.execute("select body from signals order by rowid")
            ]
            == ss,
            "database mismatch",
        )
        require(
            db.execute("select count(*) from search").fetchone()[0] == len(ss),
            "search inventory",
        )
    finally:
        db.close()
    for file in ["master_tag_dictionary", "asset_hierarchy", "engineering_review"]:
        rows = read(out / (file + ".xlsx"))
        require(
            Counter((r["tag"], r["canonical_name"], r["status"]) for r in rows)
            == Counter((s["tag"], s["canonical_name"], s["status"]) for s in ss),
            file + " mismatch",
        )
    if "tag_hierarchy.html" in manifest["outputs"]:
        require(
            browser.extract(out / "tag_hierarchy.html") == browser.payload(ss, display_labels=p.get("display_labels")),
            "tag_hierarchy mismatch",
        )
    if "llm_context.md" in manifest["outputs"]:
        require(
            (out / "llm_context.md").read_text(encoding="utf-8")
            == llm.render(ss, load(m / "relationships.json")),
            "llm_context mismatch",
        )
    loops = defaultdict(list)
    classes = defaultdict(set)
    lines = {}
    for s in ss:
        tag = s["tag"]
        require(
            name(s, p) == s["canonical_name"]
            and re.fullmatch("[A-Z0-9._-]+", s["canonical_name"]),
            tag + " naming violation",
        )
        if s["status"] == "approved":
            require(
                s.get("review", {}).get("reason") and not issues(s),
                tag + " insufficient review",
            )
        if not s["site"] or not s["area"]:
            warnings.append(tag + " incomplete hierarchy")
        if not s["asset_class"]:
            warnings.append(tag + " unclassified asset")
        elif s["status"] == "approved":
            classes[tree(s)].add(s["asset_class"])
        if s["loop"]:
            loops[s["source"], s["loop"]].append(s)
        if s["status"] == "approved":
            lines[s["source"], tag] = [(s["source"], i) for i in split(s["inputs"])]
    for a, c in classes.items():
        require(len(c) <= 1, "inconsistent equipment class " + a)
    for key, group in loops.items():
        units = {
            s["units"]
            for s in group
            if s["role"] in ("PV", "SP") and s["status"] == "approved"
        }
        require(len(units) <= 1, "inconsistent approved loop units " + key[1])
        roles = Counter(s["role"] for s in group)
        if any(roles[r] > 1 for r in ("PV", "SP", "OP", "MODE")):
            warnings.append("check repeated loop roles " + key[1])
    seen = set()

    def visit(k, path):
        if k in path:
            errors.append("cyclic calculation " + k[1])
            return
        if k in seen:
            return
        seen.add(k)
        for i in lines.get(k, []):
            require(i in lines, "unapproved calculation dependency " + i[1])
            visit(i, path | {k})

    for k in lines:
        visit(k, set())
    exceptions = load(m / "exceptions.json")
    for key, values in exceptions.items():
        if values:
            warnings.append(f"{key} = {len(values)}")
    checked = 0
    ix = {(s["source"], s["tag"]): s for s in ss}
    for r in read(truth):
        key = (r.get("source") or p.get("source", "local"), r["tag"])
        for field, value in r.items():
            if value and field not in ("source", "tag", "evidence"):
                checked += 1
                require(
                    key in ix and ix[key].get(field) == value,
                    "reference mismatch " + key[1] + " " + field,
                )
    if truth:
        require(checked > 0, "empty reference checks")
    status = Counter(s["status"] for s in ss)
    summary = {
        "result": "FAIL"
        if errors
        else "REVIEW"
        if warnings or status["review"] or status["proposed"] or status["rejected"]
        else "PASS",
        "total": len(ss),
        "status": status,
        "reference_fields_checked": checked,
        "reference_hash": filehash(truth) if truth else None,
        "source_gaps": {
            k: sum(not s["raw"].get(k, "").strip() for s in ss)
            for k in ("description", "asset", "units", "role", "property")
        },
        "change_basis": Counter(c[3] for s in ss for c in s["changes"]),
        "role_counts": Counter(s["role"] for s in ss),
        "fields_changed": sum(len(s["changes"]) for s in ss),
        "issue_counts": Counter(v for s in ss for v in s["issues"]),
        "errors": errors,
        "warnings": warnings,
    }
    dump(out / "validation.json", summary)

    def esc(v):
        return html.escape(str(v))

    items = "".join(
        "<tr>"
        + "".join(
            "<td>" + esc(v) + "</td>"
            for v in (s["tag"], s["status"], s["engineering"], ", ".join(s["issues"]))
        )
        + "</tr>"
        for s in ss
    )
    (out / "data_quality_report.html").write_text(
        '<meta charset="utf-8"><title>Point review</title><style>body{font:16px system-ui;margin:4%;color:#183654}td,th{padding:8px;text-align:left;border-bottom:1px solid #abc}th{background:#dceded}pre{white-space:pre-wrap}</style><h1>Historian point review / '
        + summary["result"]
        + "</h1><p>Checks cover consistency and the supplied reference fields. Confirm measurement locations, units, roles and calculations with plant personnel.</p><pre>"
        + esc(json.dumps(summary, indent=2))
        + "</pre><table><tr><th>Point</th><th>Status</th><th>Meaning</th><th>Issues</th></tr>"
        + items
        + "</table>",
        encoding="utf-8",
    )
    return summary
