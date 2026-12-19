"""Read-only retrieval. Search results are leads, never authority to read a point."""

import csv
import json
import sqlite3
from pathlib import Path

from .export import load
from .tables import filehash, norm


class Catalog:
    def __init__(self, out, samples=None):
        root = Path(out)
        report = load(root / "validation.json")
        if report["result"] not in ("PASS", "REVIEW"):
            raise ValueError("Run final validation first")
        model = root / "model/plant_context.sqlite"
        if (
            filehash(model)
            != load(root / "model/manifest.json")["outputs"][
                "model/plant_context.sqlite"
            ]
        ):
            raise ValueError("Database changed")
        self.report = root / "validation.json"
        self.model = model
        self.metadata = model.stat().st_mtime_ns
        self.path = model.resolve().as_uri() + "?mode=ro"
        self.samples = samples

    def rows(self, sql, args=()):
        if (
            load(self.report).get("result") not in ("PASS", "REVIEW")
            or self.model.stat().st_mtime_ns != self.metadata
        ):
            raise ValueError(
                "Validation or database changed. Reopen after checking the model."
            )
        db = sqlite3.connect(self.path, uri=True)
        try:
            return [json.loads(r[0]) for r in db.execute(sql, args)]
        finally:
            db.close()

    def search_assets(self, text: str = "", asset_class: str = "") -> list:
        """Find asset paths by substring and optional exact class."""
        return [
            a
            for a in self.rows(
                "select body from assets where instr(lower(path),lower(?))>0", (text,)
            )
            if not asset_class or a["asset_class"] == asset_class
        ][:100]

    def get_tag_context(self, signal_id: str) -> list:
        """Inspect evidence and changes, including unresolved duplicates."""
        return self.rows("select body from signals where id=?", (signal_id,))

    def get_asset_tags(self, asset: str, source: str = "") -> list:
        """List signals for an exact asset ID. Check the full path before choosing."""
        return self.rows(
            "select body from signals where asset=? and (?='' or source=?)",
            (asset, source, source),
        )

    def get_control_loop(self, loop: str, source: str = "") -> list:
        """Return every recorded role of a loop including mode and output."""
        return self.rows(
            "select body from signals where loop=? and (?='' or source=?)",
            (loop, source, source),
        )

    def get_related_assets(self, node: str, kind: str = "") -> list:
        """One hop in either direction. Follow source and target to respect flow direction."""
        return self.rows(
            "select body from edges where (src=? or dst=?) and (?='' or kind=?)",
            (node, node, kind, kind),
        )

    def get_calculation_lineage(self, signal_id: str) -> list:
        """Walk recorded calculation inputs with cycle protection."""
        visited = set()
        stack = ["signal:" + signal_id]
        edges = []
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            for e in self.get_related_assets(node, "CALCULATED_FROM"):
                if e["source"] == node:
                    edges.append(e)
                    stack.append(e["target"])
        return edges

    def find(self, text, asset="", role="", source="", prop="", limit=21):
        exact = (
            self.rows("select body from signals where tag=?", (text,)) if text else []
        )
        tokens = norm(text).split("_") if norm(text) else []
        if not tokens and not asset and not exact:
            return []
        sql = "select body from signals s "
        args = []
        if tokens:
            sql += "join search f on f.rowid=s.rowid where search match ? "
            args.append(" AND ".join('"' + v + '"' for v in tokens))
        else:
            sql += "where 1 "
        for field, val in [
            ("asset", asset),
            ("role", role.upper()),
            ("source", source),
        ]:
            if val:
                sql += f"and s.{field}=? "
                args.append(val)
        if prop:
            sql += "and lower(json_extract(body,'$.property'))=lower(?) "
            args.append(prop)
        if tokens:
            sql += "order by rank "
        if exact:
            return [
                s
                for s in exact
                if all(
                    not v or s[k].casefold() == v.casefold()
                    for k, v in [
                        ("asset", asset),
                        ("role", role),
                        ("source", source),
                        ("property", prop),
                    ]
                )
            ]
        return self.rows(sql + "limit ?", args + [limit])

    def search_tags(
        self,
        text: str,
        asset: str = "",
        role: str = "",
        source: str = "",
        prop: str = "",
    ) -> list:
        """Search by key terms, alias, instrument, tag or structured filters. Up to 20 leads."""
        return [brief(s) for s in self.find(text, asset, role, source, prop)[:20]]

    def resolve_measurement(
        self,
        text: str,
        asset: str = "",
        role: str = "",
        source: str = "",
        prop: str = "",
    ) -> dict:
        """Use a measurement phrase or exact ID. Never select between competing candidates."""
        phrase = " ".join(
            w
            for w in norm(text).split("_")
            if w
            not in [
                "show",
                "me",
                "the",
                "what",
                "was",
                "is",
                "of",
                "in",
                "for",
                "yesterday",
                "today",
                "last",
                "please",
                "trend",
                "plot",
                "give",
            ]
        )
        found = self.find(text, asset, role, source, prop)
        if not found and phrase and phrase != text:
            found = self.find(phrase, asset, role, source, prop)
        eligible = [s for s in found if s["status"] not in ("rejected", "excluded")]
        status = (
            "missing"
            if not eligible
            else "ambiguous"
            if len(eligible) > 1 or len(found) > 20
            else "review"
        )
        if len(eligible) == 1 and len(found) <= 20:
            s = eligible[0]
            terms = [
                s["tag"],
                s["canonical_name"],
                s["description"],
                s["instrument"],
                *s["aliases"].split("|"),
            ]
            if asset and role:
                terms.append(s["property"])
            confirmed = (
                text == s["tag"]
                or (
                    phrase
                    and any(phrase == norm(v).replace("_", " ") for v in terms if v)
                )
                or (asset and prop and role and not text.strip())
            )
            if s["status"] == "approved" and confirmed:
                status = "resolved"
        return {
            "status": status,
            "candidates": [brief(s) for s in eligible[:20]],
            "truncated": len(found) > 20,
        }

    def get_historian_data(
        self, signal_id: str, start: str, end: str, limit: int = 500
    ) -> list:
        """Read a configured local long CSV for one approved ID over [start,end) in UTC ISO 8601."""
        from datetime import datetime

        def stamp(s):
            t = datetime.fromisoformat(s)
            if t.tzinfo is None:
                raise ValueError("Include timezone")
            return t

        rows = self.get_tag_context(signal_id)
        if len(rows) != 1 or rows[0]["status"] != "approved":
            raise ValueError("Unique approved point required")
        if not self.samples:
            raise ValueError("No local sample file configured")
        a, b = stamp(start), stamp(end)
        if a >= b or not 1 <= limit <= 5000:
            raise ValueError("Check bounds")
        out = []
        with open(self.samples, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if (r["source"], r["tag"]) == (
                    rows[0]["source"],
                    rows[0]["tag"],
                ) and a <= stamp(r["timestamp"]) < b:
                    out.append({k: r[k] for k in ("timestamp", "value", "quality")})
                    if len(out) == limit:
                        break
        return out


def brief(s):
    return {
        k: s[k]
        for k in (
            "signal_id",
            "source",
            "tag",
            "site",
            "area",
            "unit",
            "asset",
            "property",
            "role",
            "units",
            "engineering",
            "status",
        )
    }


def serve(catalog):
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("Historian Context Builder")
    for method in [
        "search_assets",
        "search_tags",
        "resolve_measurement",
        "get_asset_tags",
        "get_control_loop",
        "get_related_assets",
        "get_tag_context",
        "get_calculation_lineage",
        "get_historian_data",
    ]:
        server.tool()(getattr(catalog, method))
    server.run(transport="stdio")
