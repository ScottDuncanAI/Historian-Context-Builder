"""Produce parallel human, graph and query representations of one revision."""

import json
import sqlite3
from collections import defaultdict
from pathlib import Path

from . import browser, llm
from .reconcile import EDIT, PATH, ROLES, reconcile, split
from .tables import csvout, dump, excel, filehash, read


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig")) if p else {}


def tree(s):
    return " / ".join(s[k] or "[unassigned]" for k in PATH[:4])


def edges_for(signals, graph, policy):
    lookup = {(s["source"], s["tag"]): s["signal_id"] for s in signals}
    edges = list(graph.get("edges", [])) + policy.get("relationships", [])

    def add(a, r, b, s):
        if a and b:
            edges.append(
                {
                    "source": a,
                    "type": r,
                    "target": b,
                    "signal_id": s["signal_id"],
                    "status": s["status"],
                }
            )

    for s in signals:
        ident = "signal:" + s["signal_id"]
        add(s["instrument"], "HISTORIZED_AS", ident, s)
        add(ident, "ASSOCIATED_WITH", s["asset"], s)
        add(
            ident,
            {
                "SP": "SETPOINT_OF",
                "FB": "FEEDBACK_OF",
                "OP": "OUTPUT_OF",
                "PV": "PROCESS_VALUE_OF",
            }.get(s["role"], "MEMBER_OF"),
            s["loop"] or (s["asset"] if s["role"] == "FB" else ""),
            s,
        )
        for t in split(s["inputs"]):
            if (s["source"], t) in lookup:
                add(ident, "CALCULATED_FROM", "signal:" + lookup[s["source"], t], s)
        for alias in split(s["aliases"]):
            add("alias:" + alias, "ALIAS_OF", ident, s)
    return edges


def create_db(path, signals, assets, edges):
    db = sqlite3.connect(path)
    try:
        db.executescript("""
          create table signals(id,source,tag,asset,loop,role,status,body);
          create index points on signals(source,tag);
          create index ids on signals(id);
          create index equipment on signals(asset);
          create index loops on signals(loop);
          create virtual table search using fts5(words);
          create table edges(src,dst,kind,body);
          create index forward on edges(src);
          create index backward on edges(dst);
          create table assets(path,body);
        """)
        for s in signals:
            db.execute(
                "insert into signals values (?,?,?,?,?,?,?,?)",
                (
                    *(
                        s[k]
                        for k in (
                            "signal_id",
                            "source",
                            "tag",
                            "asset",
                            "loop",
                            "role",
                            "status",
                        )
                    ),
                    json.dumps(s),
                ),
            )
            db.execute(
                "insert into search values (?)",
                (
                    " ".join(
                        s[k]
                        for k in (
                            "tag",
                            "canonical_name",
                            "context",
                            "asset_class",
                            "property",
                            "unit",
                            "area",
                            "site",
                            "source",
                        )
                    ),
                ),
            )
        db.executemany(
            "insert into edges values (?,?,?,?)",
            [(e["source"], e["target"], e["type"], json.dumps(e)) for e in edges],
        )
        db.executemany(
            "insert into assets values (?,?)",
            [(a["path"], json.dumps(a)) for a in assets],
        )
        db.commit()
    finally:
        db.close()


def package(out, signals, graph, policy, exceptions):
    m = out / "model"
    m.mkdir()
    pi = out / "pi_af"
    pi.mkdir()
    groups = defaultdict(list)
    for s in signals:
        groups[tree(s)].append(s)
    templates = load(Path(__file__).with_name("templates.json")) | policy.get(
        "templates", {}
    )
    assets = []
    for key, items in sorted(groups.items()):
        first = items[0]
        cls = next((i["asset_class"] for i in items if i["asset_class"]), "")
        assets.append(
            dict(
                path=key,
                **{k: first[k] for k in PATH[:4]},
                asset_class=cls,
                signals=[s["signal_id"] for s in items],
                suggested_attributes=templates.get(cls, []),
            )
        )
    edges = edges_for(signals, graph, policy)
    for asset in assets:
        observed = {
            s["property"].lower().replace("_", " ") for s in groups[asset["path"]]
        }
        asset["template_review"] = [
            v for v in asset["suggested_attributes"] if v.lower() not in observed
        ]
    dump(m / "assets.json", assets)
    dump(m / "drawing.json", graph)
    dump(m / "relationships.json", edges)
    dump(
        m / "aliases.json",
        [
            {"alias": a, "signal_id": s["signal_id"]}
            for s in signals
            for a in split(s["aliases"])
        ],
    )
    dump(m / "exceptions.json", exceptions)
    with (m / "signals.jsonl").open("w", encoding="utf-8") as f:
        for s in signals:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    create_db(m / "plant_context.sqlite", signals, assets, edges)
    keys = ["source", "tag", "canonical_name", "status", "signal_id"]
    csvout(out / "tag_cross_reference.csv", signals, keys)
    excel(out / "asset_hierarchy.xlsx", sorted(signals, key=tree), PATH + keys)
    browser.write(out / "tag_hierarchy.html", signals, display_labels=policy.get("display_labels"))
    llm.write(out / "llm_context.md", signals, edges)
    excel(
        out / "master_tag_dictionary.xlsx",
        signals,
        keys
        + ["engineering", "context", "strength", "issues", "changes", "evidence"]
        + EDIT[:-3],
    )
    excel(
        out / "engineering_review.xlsx",
        signals,
        ["source", "tag", "status", "issues", "decision", "reviewer", "reason"]
        + EDIT[:-3]
        + ["canonical_name", "signal_id", "fingerprint", "evidence", "changes"],
    )
    excel(
        pi / "element_templates.xlsx",
        [{"Template": c, "Attribute": a} for c, v in templates.items() for a in v],
    )
    excel(
        pi / "elements.xlsx",
        [
            {
                "Parent": "\\".join(a["path"].split(" / ")[:-1]),
                "Name": a["asset"],
                "Template": a["asset_class"],
            }
            for a in assets
        ],
    )
    excel(
        pi / "attribute_mappings.xlsx",
        [
            {
                "Element": tree(s).replace(" / ", "\\"),
                "Attribute": s["property"] + " " + s["role"],
                "Description": s["engineering"],
                "UOM": s["units"],
                "Data Reference": "PI Point",
                "ConfigString": "\\\\" + s["source"] + "\\" + s["tag"]
                if s["status"] == "approved"
                else "",
                "Status": s["status"],
            }
            for s in signals
        ],
    )
    pattern = policy.get("separator", ".").join(policy.get("order", PATH))
    (out / "naming_convention.md").write_text(
        "# Proposed point names\n\n"
        + pattern
        + "\n\nUse uppercase ASCII words with underscores. UNKNOWN flags missing context. Resolve collisions before use. Retain native names and IDs.\n\n"
        + "\n".join(f"- {k} = {v}" for k, v in ROLES.items())
        + "\n\n## Observed properties\n\n"
        + "\n".join("- " + v for v in sorted({s["property"] for s in signals})),
        encoding="utf-8",
    )


def build(
    tags, out, evidence=None, graph=None, policy=None, review=None, previous=None
):
    out = Path(out)
    p = load(policy)
    g = load(graph)
    rows = read(tags, p.get("columns"))
    if not rows:
        raise ValueError("No points")
    signals, exceptions = reconcile(rows, read(evidence), p, g, read(review))
    out.mkdir(parents=True, exist_ok=False)
    package(out, signals, g, p, exceptions)
    if previous:
        old = records(previous)
        a = {s["signal_id"]: s for s in old}
        b = {s["signal_id"]: s for s in signals}
        dump(
            out / "changes.json",
            {
                "added": sorted(b.keys() - a.keys()),
                "removed": sorted(a.keys() - b.keys()),
                "changed": sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
            },
        )
    src = {
        "tags": tags,
        "evidence": evidence,
        "graph": graph,
        "policy": policy,
        "review": review,
    }
    dump(
        out / "model/manifest.json",
        {
            "version": 1,
            "policy": p,
            "inputs": {k: filehash(v) for k, v in src.items() if v},
            "outputs": {
                f.relative_to(out).as_posix(): filehash(f)
                for f in out.rglob("*")
                if f.is_file()
            },
        },
    )
    from .validate import audit

    return audit(out, **src)


def records(out):
    return [
        json.loads(l)
        for l in (Path(out) / "model/signals.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
