"""Write tag_hierarchy.html: an offline, read-only browser over the reconciled signals.

The page is built from the same signal records as the workbooks and model/signals.jsonl.
It groups records by the fields they already carry (site, area, unit, asset, loop) and
never infers a relationship or changes a mapping. Data, styles and script are embedded.
"""

import html
import json
from pathlib import Path

from .reconcile import ROLES, empty

LEVELS = ["site", "area", "unit", "asset"]
LEVEL_NAMES = {"site": "Site", "area": "Area", "unit": "Unit", "asset": "Equipment"}
ROLE_ORDER = ["PV", "SP", "OP", "FB", "CMD", "MODE", "IND", "STATUS"] + [
    r
    for r in ROLES
    if r not in ("PV", "SP", "OP", "FB", "CMD", "MODE", "IND", "STATUS")
]
UNASSIGNED = "Unassigned"
KEYS = [
    "signal_id",
    "source",
    "tag",
    "point_id",
    "canonical_name",
    "status",
    "strength",
    "site",
    "area",
    "unit",
    "asset",
    "asset_class",
    "property",
    "role",
    "units",
    "description",
    "engineering",
    "instrument",
    "loop",
    "location",
    "aliases",
    "formula",
    "inputs",
    "range_lo",
    "range_hi",
    "states",
    "material",
    "issues",
    "conflicts",
    "warnings",
    "changes",
    "evidence",
    "drawing_taps",
    "review",
    "raw",
]
TEMPLATE = Path(__file__).with_name("tag_hierarchy_template.html")


def unrecorded(s):
    """Hierarchy and loop fields that are blank or a placeholder such as TBD."""
    return [k for k in LEVELS + ["loop"] if empty(s.get(k, ""))]


def label(k, v):
    if not empty(v):
        return v
    text = LEVEL_NAMES.get(k, k.capitalize()) + " not recorded"
    return f"{text} ({v})" if v.strip() else text


def _order(key):
    value, missing = key
    return (missing, value.casefold(), value)


def tree(signals):
    """Site, area, unit and equipment branches, then loop groups, from recorded fields only.

    A signal with any blank or placeholder level goes under one top-level Unassigned branch,
    nested by the levels it does carry. Every signal appears in exactly one group.
    """
    roots = {False: {}, True: {}}
    for i, s in enumerate(signals):
        gaps = unrecorded(s)
        node = roots[any(k in gaps for k in LEVELS)]
        for k in LEVELS:
            node = node.setdefault((s[k], k in gaps), {})
        if "loop" in gaps:
            key = ("", "", True)
        else:
            key = (s["source"], s["loop"], False)
        node.setdefault(key, []).append(i)
    rank = {r: n for n, r in enumerate(ROLE_ORDER)}
    sources = {s["source"] for s in signals}
    counter = iter(range(1, 10**9))

    def branch(children, depth, path):
        out = []
        for key in sorted(children, key=_order):
            value, missing = key
            k = LEVELS[depth]
            item = {
                "id": f"n{next(counter)}",
                "level": "equipment" if k == "asset" else k,
                "label": label(k, value),
                "value": value,
                "unrecorded": missing,
            }
            here = path + [item["label"]]
            if k == "asset":
                item["path"] = here
                item["groups"] = groups(children[key])
            else:
                item["children"] = branch(children[key], depth + 1, here)
            out.append(item)
        return out

    def groups(found):
        out = []
        for key in sorted(found, key=lambda g: (g[2], g[1].casefold(), g[1], g[0])):
            source, loop, missing = key
            members = sorted(
                found[key],
                key=lambda i: (
                    rank.get(signals[i]["role"], len(rank)),
                    signals[i]["role"],
                    signals[i]["tag"],
                ),
            )
            text = "No loop recorded" if missing else loop
            if not missing and len(sources) > 1:
                text += f" ({source})"
            out.append(
                {
                    "id": f"n{next(counter)}",
                    "level": "loop",
                    "label": text,
                    "loop": "" if missing else loop,
                    "source": source,
                    "unrecorded": missing,
                    "signals": members,
                }
            )
        return out

    nodes = branch(roots[False], 0, [])
    if roots[True]:
        nodes.append(
            {
                "id": "unassigned",
                "level": "unassigned",
                "label": UNASSIGNED,
                "value": "",
                "unrecorded": True,
                "children": branch(roots[True], 0, []),
            }
        )
    return nodes


def payload(signals, title="Tag hierarchy"):
    rows = []
    for s in signals:
        row = {k: s.get(k, "") for k in KEYS}
        row["review"] = s.get("review") or {}
        row["unrecorded"] = unrecorded(s)
        rows.append(row)
    status = {}
    for s in signals:
        status[s["status"]] = status.get(s["status"], 0) + 1
    return {
        "title": title,
        "total": len(signals),
        "status": status,
        "sources": sorted({s["source"] for s in signals}),
        "roles": ROLES,
        "role_order": ROLE_ORDER,
        "signals": rows,
        "tree": tree(signals),
    }


def embed(obj):
    """JSON that cannot close the script element or break the page, whatever the tag text."""
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    for a, b in (
        ("&", "\\u0026"),
        ("<", "\\u003c"),
        (">", "\\u003e"),
        ("\u2028", "\\u2028"),
        ("\u2029", "\\u2029"),
    ):
        text = text.replace(a, b)
    return text


def write(path, signals, title="Tag hierarchy"):
    page = TEMPLATE.read_text(encoding="utf-8")
    page = page.replace("__TITLE__", html.escape(title)).replace(
        "__DATA__", embed(payload(signals, title))
    )
    Path(path).write_text(page, encoding="utf-8")


def extract(path):
    """Read back the embedded catalogue, for checks and tests."""
    page = Path(path).read_text(encoding="utf-8")
    start = page.index(">", page.index('id="catalogue-data"')) + 1
    return json.loads(page[start : page.index("</script>", start)])
