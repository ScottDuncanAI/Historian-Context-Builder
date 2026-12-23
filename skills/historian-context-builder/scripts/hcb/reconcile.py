"""Propose field repairs, preserving disagreement for engineering review."""

import math
import re
from collections import Counter, defaultdict

from .tables import digest, norm

ROLES = {
    "PV": "process value",
    "SP": "setpoint",
    "OP": "controller output",
    "CMD": "command",
    "FB": "feedback",
    "IND": "indication",
    "MODE": "controller mode",
    "STATUS": "operating status",
    "ALM": "alarm",
    "TRIP": "trip",
    "CALC": "calculation",
    "TOTAL": "total",
    "QUAL": "quality",
}
ROLE_ALIAS = {
    "OUT": "OP",
    "OUTPUT": "OP",
    "SETPOINT": "SP",
    "FEEDBACK": "FB",
    "COMMAND": "CMD",
    "ACTUAL": "PV",
    "ALARM": "ALM",
}
UNIT_ALIAS = {
    "°C": "degC",
    "°F": "degF",
    "KG/HR": "kg/h",
    "kg/hr": "kg/h",
    "kg/h": "kg/h",
    "m³/h": "m3/h",
    "m3/hr": "m3/h",
    "DEGC": "degC",
    "% open": "% open",
    "DIMENSIONLESS": "dimensionless",
    "UNITLESS": "dimensionless",
    "unitless": "dimensionless",
    "Dimensionless": "dimensionless",
}
FIELDS = [
    "site",
    "area",
    "unit",
    "asset",
    "asset_class",
    "property",
    "role",
    "units",
    "description",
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
]
EDIT = FIELDS + ["decision", "reviewer", "reason"]
PATH = ["site", "area", "unit", "asset", "property", "role"]
PLACEHOLDERS = {
    "unknown",
    "tbd",
    "na",
    "n_a",
    "none",
    "null",
    "spare",
    "test",
    "unused",
    "tbc",
    "xxx",
    "default",
    "no_description",
}


def empty(v):
    return not norm(v) or norm(v) in PLACEHOLDERS


def code(x):
    return norm(x).upper() or "UNKNOWN"


def name(s, policy):
    parts = [code(s[k]) for k in policy.get("order", PATH)]
    return policy.get("separator", ".").join(parts)


def check_policy(p):
    order = p.get("order", PATH)
    if (
        sorted(order) != sorted(PATH)
        or order[-1] != "role"
        or p.get("separator", ".") not in [".", "_", "-"]
    ):
        raise ValueError(
            "Use all six naming fields once, role last and a supported separator"
        )


def split(x):
    return [a.strip() for a in x.split("|") if a.strip()]


def canonical(k, v):
    v = " ".join(v.split())
    if k == "role":
        return ROLE_ALIAS.get(v.upper(), v.upper())
    if k == "units":
        return UNIT_ALIAS.get(v, v)
    return v


# Engineering unit spellings that suggest a "Unit" column holds units, not the process unit.
ENG_UNITS = {
    norm(u)
    for u in "degC degF °C °F % bar barg bara kPa Pa MPa psi psig psia mbar kg/h kg/s t/h "
    "lb/h m3/h L/min gpm mm kW MW rpm Hz ppm pH mS/cm".split()
}


def drives_setpoint(description):
    """True for "output to TIC-202 setpoint" or "sets FIC-303 setpoint", where the
    setpoint belongs to the loop being driven and the point itself is an output."""
    return bool(
        re.search(
            r"\boutput\b.*\b(?:to|sets|drives)\b.*\bsetpoint\b",
            description,
            re.IGNORECASE,
        )
    )


def issues(s):
    out = []
    unit = norm(s["unit"])
    # "%" normalises to an empty string, so check it separately from a blank unit.
    if (unit and unit in ENG_UNITS) or str(s["unit"]).strip() == "%":
        out.append("unit looks like engineering units. Map that column to units")
    for k in ["asset", "property", "description", "role", "unit"]:
        if empty(s[k]) or (k == "description" and norm(s[k]) == norm(s["tag"])):
            out.append("missing " + k)
    if s["role"] not in ROLES:
        out.append("unknown role")
    if s["role"] in ("PV", "IND", "SP", "OP", "FB", "CALC", "TOTAL", "CMD") and (
        not s["units"] or s["units"] == "-" or norm(s["units"]) in PLACEHOLDERS
    ):
        out.append("missing units")
    if s["role"] == "CALC" and not (s["formula"] and s["inputs"]):
        out.append("incomplete calculation lineage")
    if s["role"] == "MODE" and not s["states"]:
        out.append("missing state labels")
    if s["range_lo"] or s["range_hi"]:
        try:
            a, b = float(s["range_lo"]), float(s["range_hi"])
            if not (math.isfinite(a) and math.isfinite(b) and a < b):
                raise ValueError
        except ValueError:
            out.append("invalid range")
    p = norm(s["property"])
    for word, allowed in [
        ("temperature", {"degC", "K", "degF"}),
        (
            "pressure",
            {"bar", "barg", "bara", "kPa", "Pa", "psi", "psig", "psia", "MPa", "mbar"},
        ),
        ("mass_flow", {"kg/h", "kg/s", "t/h", "lb/h", "kg/min"}),
        ("volumetric_flow", {"m3/h", "L/min", "gpm", "m3/s"}),
        ("position", {"%", "% open", "deg", "mm"}),
    ]:
        if (
            word in p
            and s["role"] in ("PV", "SP", "IND", "FB", "CMD")
            and s["units"] not in allowed
        ):
            out.append("check units for " + word)
    desc = norm(s["description"]).split("_")
    if s["role"] in ("PV", "IND", "SP", "FB"):
        terms = set(p.split("_"))
        dimensions = {
            "temperature",
            "flow",
            "pressure",
            "level",
            "position",
            "speed",
            "current",
            "voltage",
        }
        left = terms & dimensions
        right = set(desc) & dimensions
        if left and right and left.isdisjoint(right):
            out.append("description and property disagree")
        if "flow" in terms and s["units"] in (
            "barg",
            "bar",
            "kPa",
            "psi",
            "degC",
            "K",
            "V",
            "A",
        ):
            out.append("incompatible flow unit")
        for a, b in [
            ("suction", "discharge"),
            ("inlet", "outlet"),
            ("upstream", "downstream"),
        ]:
            if (a in terms and b in desc and a not in desc) or (
                b in terms and a in desc and b not in desc
            ):
                out.append("conflicting measurement location")
    for word, roles in [
        ("setpoint", ("SP",)),
        ("feedback", ("FB", "IND", "PV")),
        ("demand", ("OP", "CMD")),
        ("mode", ("MODE",)),
        ("output", ("OP", "CMD")),
    ]:
        if (
            word == "setpoint"
            and s["role"] in ("OP", "CMD")
            and drives_setpoint(s["description"])
        ):
            continue
        if word in desc and s["role"] not in roles:
            out.append("description suggests " + word)
    return out


def graph_index(graph):
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    if len(nodes) != len(graph.get("nodes", [])):
        raise ValueError("Duplicate graph id")
    taps = defaultdict(list)
    for e in graph.get("edges", []):
        if e["source"] not in nodes or e["target"] not in nodes:
            raise ValueError("Dangling drawing edge")
        if e["type"] == "MEASURES":
            taps[e["source"]].append(e)
    return nodes, taps


def propose(raw, refs, policy, nodes, taps, graph_hash):
    tag = raw["tag"]
    source = raw.get("source", "") or policy.get("source", "local")
    ident = raw.get("point_id", "").strip() or tag
    s = {
        "signal_id": digest([source, ident])[:24],
        "source": source,
        "tag": tag,
        "point_id": raw.get("point_id", ""),
        "raw": raw,
        "evidence": refs,
        "changes": [],
        "warnings": [],
        "conflicts": [],
    }
    for k in FIELDS:
        v = raw.get(k, "")
        s[k] = canonical(k, v)
        if v != s[k]:
            s["changes"].append([k, v, s[k], "format"])

    def update(k, v, why, override=False):
        old = s[k]
        v = canonical(k, v)
        if not v or v == old:
            return
        absent = (
            not old
            or (k != "units" and empty(old))
            or (k == "description" and norm(old) == norm(tag))
        )
        if k == "units" and (norm(old) in PLACEHOLDERS or old == "-"):
            absent = True
        if not absent and not override:
            s["conflicts"].append(f"{k}: {old} vs {v} ({why})")
            return
        s["changes"].append([k, old, v, why])
        s[k] = v

    for k in ("site", "area", "unit"):
        if not s[k]:
            update(k, policy.get(k, ""), "site defaults")
    for ref in refs:
        if not ref.get("evidence", "").strip():
            raise ValueError("Evidence citation required for " + tag)
        for k in FIELDS:
            if ref.get(k):
                update(k, ref[k], ref["evidence"])
    suffix = re.split(r"[.:/]", tag.strip())[-1].upper()
    if suffix in ROLES or suffix in ROLE_ALIAS:
        update("role", suffix, "point suffix")
    if (
        suffix == "POS"
        and "feedback" in s["description"].lower()
        and s["role"] in ("IND", "")
    ):
        update("role", "FB", "POS and feedback description", True)
    if not s["loop"] and "." in tag and suffix in ("PV", "SP", "OP", "MODE"):
        update("loop", tag.rsplit(".", 1)[0], "candidate from point stem")
    if not s["role"]:
        for word, r in [
            ("setpoint", "SP"),
            ("feedback", "FB"),
            ("controller output", "OP"),
            ("controller mode", "MODE"),
        ]:
            if word in s["description"].lower():
                update("role", r, "description")
    if not s["instrument"] and tag in nodes and nodes[tag]["type"] == "Instrument":
        update("instrument", tag, "drawing id")
    inst = s["instrument"]
    if inst and nodes and inst not in nodes:
        s["warnings"].append("instrument absent from graph")
    for e in taps.get(inst, []):
        t = nodes[e["target"]]
        if min(
            e.get("confidence", 1),
            t.get("confidence", 1),
            nodes[inst].get("confidence", 1),
        ) < 0.9 or e.get("derived"):
            s["warnings"].append("uncertain drawing tap")
            continue
        if t["type"] == "Equipment":
            update("asset", t["id"], "drawing MEASURES")
        if not s["location"]:
            update("location", t["id"], "drawing tap")
    if (
        not s["property"]
        and not empty(s["description"])
        and norm(s["description"]) != norm(tag)
    ):
        short = re.sub(
            r"\b(controller|process value|output|setpoint|feedback|demand|mode)\b",
            " ",
            s["description"],
            flags=re.IGNORECASE,
        )
        if norm(short):
            update("property", norm(short), "description candidate")
    if (
        (empty(s["description"]) or norm(s["description"]) == norm(tag))
        and s["asset"]
        and s["property"]
        and s["role"] in ROLES
    ):
        update(
            "description",
            f"{s['asset']} {s['property'].replace('_', ' ')} {ROLES[s['role']]}",
            "structured fields",
        )
    s["drawing_taps"] = taps.get(inst, [])
    if len({e["target"] for e in s["drawing_taps"]}) > 1:
        s["warnings"].append("multiple measurement taps")
    s["fingerprint"] = digest([s, policy, graph_hash])
    return s


def reconcile(rows, evidence, policy, graph, reviews):
    check_policy(policy)
    nodes, taps = graph_index(graph)
    gh = digest(graph)
    refs = defaultdict(list)
    for r in evidence:
        refs[r.get("source") or policy.get("source", "local"), r["tag"]].append(r)
    decisions = {}
    for r in reviews:
        if not r.get("decision", "").strip():
            continue
        if r["signal_id"] in decisions:
            raise ValueError("Duplicate review")
        decisions[r["signal_id"]] = r
    signals = []
    used = set()
    for raw in rows:
        if "tag" not in raw:
            raise ValueError("Missing tag header")
        key = (raw.get("source") or policy.get("source", "local"), raw["tag"])
        used.add(key)
        s = propose(raw, refs.get(key, []), policy, nodes, taps, gh)
        d = decisions.get(s["signal_id"], {})
        action = d.get("decision", "").strip().lower()
        if action and d.get("fingerprint") != s["fingerprint"]:
            s["warnings"].append("stale review")
            action = ""
        if action and any(k in d and d[k] != s[k] for k in ("tag", "source")):
            raise ValueError("Review identity changed")
        if action:
            if action not in ("approve", "reject", "exclude") or not all(
                d.get(k, "").strip() for k in ("reviewer", "reason")
            ):
                raise ValueError(
                    "Review needs approve/reject/exclude, reviewer and reason"
                )
            s["review"] = {k: d[k] for k in ("reviewer", "reason", "decision")}
            for k in FIELDS:
                if k in d and d[k] != s[k]:
                    s["changes"].append([k, s[k], d[k], "review"])
                    s[k] = canonical(k, d[k])
        s["canonical_name"] = name(s, policy)
        s["action"] = action
        signals.append(s)
    # A point the reviewer took out no longer competes with the one that stays.
    kept = [s for s in signals if s["action"] not in ("exclude", "reject")]
    tagcounts = Counter(
        (s["source"].casefold(), s["tag"].strip().casefold()) for s in kept
    )
    idcounts = Counter(s["signal_id"] for s in signals)
    names = Counter(s["canonical_name"] for s in kept)
    bytag = {(s["source"], s["tag"]): s for s in signals}
    duplicates = Counter(
        (s["source"], s["unit"], norm(s["description"]), s["role"]) for s in kept
    )
    for s in signals:
        problems = issues(s)
        if duplicates[s["source"], s["unit"], norm(s["description"]), s["role"]] > 1:
            s["warnings"].append("repeated description in unit")
        if s["tag"].strip().startswith(("=", "+", "@")):
            problems.append("check text identifier")
        if not s["source"].strip() or s["source"] != s["source"].strip():
            problems.append("invalid server")
        if any(empty(s[k]) for k in ["site", "area"]):
            problems.append("incomplete hierarchy")
        if s["action"] == "approve" and any(code(s[k]) == "UNKNOWN" for k in PATH):
            problems.append("unassigned naming field")
        if s["tag"] != s["tag"].strip() or not s["tag"].strip():
            problems.append("blank or padded point")
        if (
            tagcounts[s["source"].casefold(), s["tag"].strip().casefold()] > 1
            or idcounts[s["signal_id"]] > 1
        ):
            problems.append("duplicate identity")
        if names[s["canonical_name"]] > 1:
            problems.append("name collision")
        if s["instrument"] and nodes and s["instrument"] not in nodes:
            problems.append("unknown instrument link")
        if s["formula"]:
            for token in re.findall(r"[A-Za-z][A-Za-z0-9_.:-]*", s["formula"]):
                if (s["source"], token) in bytag and token not in split(s["inputs"]):
                    problems.append("missing formula input " + token)
        for t in split(s["inputs"]):
            if (s["source"], t) not in bytag or t == s["tag"]:
                problems.append("invalid input " + t)
        if s["loop"] and s["role"] == "SP":
            peers = bytag.get((s["source"], s["loop"] + ".PV"))
            if peers and peers["units"] != s["units"]:
                problems.append("SP/PV units disagree")
        if s["action"] != "approve":
            problems += s["conflicts"] + s["warnings"]
        s["issues"] = problems
        s["status"] = {"exclude": "excluded", "reject": "rejected"}.get(
            s["action"]
        ) or (
            "review"
            if problems
            else "approved"
            if s["action"] == "approve"
            else "proposed"
        )
        s["engineering"] = ". ".join(
            filter(
                None,
                [
                    s["description"].rstrip("."),
                    "Associated asset " + s["asset"] if s["asset"] else "",
                    s["location"].rstrip("."),
                    ROLES.get(s["role"], "Unknown role").capitalize()
                    + (" in " + s["units"]
                       if s["units"] not in ("", "-", "dimensionless")
                       else ""),
                ],
            )
        )
        s["engineering"] += "."
        s["context"] = " | ".join(
            filter(
                None,
                [
                    s["engineering"],
                    s["instrument"],
                    s["loop"],
                    s["material"],
                    s["aliases"],
                    s["formula"],
                    s["states"],
                ],
            )
        )
        s["strength"] = (
            "disputed"
            if problems
            else "documented"
            if s["evidence"]
            else "single source"
        )
    return signals, {
        "unmatched_evidence": [list(k) for k in sorted(set(refs) - used)],
        "orphan_reviews": sorted(set(decisions) - set(idcounts)),
        "unlinked_instruments": sorted(
            {i for i, n in nodes.items() if n["type"] == "Instrument"}
            - {s["instrument"] for s in signals}
            - {s["loop"] for s in signals}
        ),
    }
