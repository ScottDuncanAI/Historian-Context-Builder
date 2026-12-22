"""Write tag_hierarchy.html: an offline, read-only browser over the reconciled signals.

The page is built from the same signal records as the workbooks and model/signals.jsonl.
It groups records by the fields they already carry (site, area, unit, asset, property) and
never infers a relationship or changes a mapping. The process variable is a display group
read from words in the recorded property. The property itself is kept on every tag. Data, styles and script are embedded.
"""

import html
import json
from pathlib import Path

from .reconcile import ROLES, empty, norm

LEVELS = ["site", "area", "unit", "asset"]
LEVEL_NAMES = {"site": "Site", "area": "Area", "unit": "Unit", "asset": "Equipment"}
ROLE_ORDER = ["PV", "SP", "OP", "FB", "CMD", "MODE", "IND", "STATUS"] + [
    r
    for r in ROLES
    if r not in ("PV", "SP", "OP", "FB", "CMD", "MODE", "IND", "STATUS")
]
UNASSIGNED = "Unassigned"
# Display groups under equipment, in reading order, with the property words that select them.
VARIABLES = [
    ("Temperature", {"temperature"}),
    ("Pressure", {"pressure", "vacuum"}),
    ("Flow", {"flow"}),
    ("Level", {"level"}),
    ("Position", {"position", "travel"}),
    ("Speed", {"speed"}),
    ("Composition", {"purity", "composition", "concentration", "moisture", "oxygen"}),
    ("Quality", {"ph", "conductivity", "density", "viscosity", "turbidity"}),
    ("Electrical", {"current", "voltage"}),
    ("Energy", {"energy", "duty", "power"}),
]
OTHER = "Other"
NO_VARIABLE = "Variable not recorded"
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


def variable(s):
    """Process variable group for a signal. The last matching property word wins."""
    if empty(s.get("property", "")):
        return NO_VARIABLE
    for word in reversed(norm(s["property"]).split("_")):
        for text, words in VARIABLES:
            if word in words:
                return text
    return OTHER


def _order(key):
    value, missing = key
    return (missing, value.casefold(), value)


def tree(signals):
    """Site, area, unit and equipment branches, then process variables holding the tags.

    A signal with any blank or placeholder level goes under one top-level Unassigned branch,
    nested by the levels it does carry. Every signal appears in exactly one group.
    """
    roots = {False: {}, True: {}}
    for i, s in enumerate(signals):
        gaps = unrecorded(s)
        node = roots[any(k in gaps for k in LEVELS)]
        for k in LEVELS:
            node = node.setdefault((s[k], k in gaps), {})
        node.setdefault(variable(s), []).append(i)
    rank = {r: n for n, r in enumerate(ROLE_ORDER)}
    names = [text for text, _ in VARIABLES] + [OTHER, NO_VARIABLE]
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

    def member(i):
        # Loop members stay together in PV, SP, OP order. Tags without a loop follow.
        s = signals[i]
        loose = empty(s.get("loop", ""))
        return (
            loose,
            "" if loose else s["loop"].casefold(),
            s["source"],
            rank.get(s["role"], len(rank)) if not loose else 0,
            s["tag"],
        )

    def groups(found):
        return [
            {
                "id": f"n{next(counter)}",
                "level": "variable",
                "label": text,
                "unrecorded": text == NO_VARIABLE,
                "signals": sorted(found[text], key=member),
            }
            for text in sorted(found, key=names.index)
        ]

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


def payload(signals, title="Tag hierarchy", display_labels=None):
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
        **({"display_labels": display_labels} if display_labels else {}),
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


def write(path, signals, title="Tag hierarchy", display_labels=None):
    page = TEMPLATE.read_text(encoding="utf-8")
    page = page.replace("__TITLE__", html.escape(title)).replace(
        "__DATA__", embed(payload(signals, title, display_labels))
    )
    Path(path).write_text(page, encoding="utf-8")


def extract(path):
    """Read back the embedded catalogue, for checks and tests."""
    page = Path(path).read_text(encoding="utf-8")
    start = page.index(">", page.index('id="catalogue-data"')) + 1
    return json.loads(page[start : page.index("</script>", start)])
