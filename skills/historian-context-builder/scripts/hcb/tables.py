"""Read exports without discarding original point identifiers."""

import csv
import hashlib
import json
import re
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def filehash(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def norm(v):
    return re.sub("[^a-z0-9]+", "_", v.casefold()).strip("_")


HEADERS = {
    "tag": "tag_name point point_name tagname historian_tag pi_point name",
    "units": "eu engunits eng_units engineering_units uom",
    "description": "descriptor desc point_description",
    "unit": "process_unit owning_unit",
    "asset": "equipment equipment_id asset_id element",
    "role": "signal_role",
    "instrument": "instrument_id instrument_tag instrumenttag",
    "source": "historian_server server",
    "point_id": "pointid",
    "range_lo": "low lrv range_low",
    "range_hi": "high urv range_high",
    "property": "attribute measured_property",
    "loop": "loop_id",
}
LOOKUP = {v: k for k, line in HEADERS.items() for v in line.split()}


def read(path, columns=None):
    if not path:
        return []
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        book = load_workbook(path, read_only=True)
        rows = list(book.worksheets[0].values)
        book.close()
    else:
        b = path.read_bytes()
        try:
            data = b.decode("utf-8-sig")
        except UnicodeDecodeError:
            data = b.decode("cp1252")
        head = data.splitlines()[0] if data else ""
        rows = list(
            csv.reader(
                data.splitlines(keepends=True), delimiter=max(",;\t|", key=head.count)
            )
        )
    if not rows:
        raise ValueError(f"Empty input {path.name}")
    headers = [str(x or "") for x in rows.pop(0)]
    mapped = [(columns or {}).get(h, LOOKUP.get(norm(h), norm(h))) for h in headers]
    if len(set(mapped)) != len(mapped) or "" in mapped:
        raise ValueError(
            f"Ambiguous headers in {path.name}. Use a column map or fix blank headers."
        )
    out = []
    for i, row in enumerate(rows, 2):
        if not any(v is not None and v != "" for v in row):
            continue
        if len(row) != len(headers):
            raise ValueError(f"{path.name} row {i} has shifted columns")
        vals = ["" if v is None else str(v) for v in row]
        out.append(dict(zip(mapped, vals)))
    return out


def dump(path, obj):
    path.write_text(
        json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def display(v):
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def excel(path, rows, keys=None):
    book = Workbook(write_only=True)
    ws = book.create_sheet("Records")
    ws.freeze_panes = "B2"
    keys = keys or (list(rows[0]) if rows else ["empty"])
    from openpyxl.utils import get_column_letter

    for n, k in enumerate(keys, 1):
        ws.column_dimensions[get_column_letter(n)].width = (
            55
            if k
            in ("engineering", "issues", "description", "evidence", "context", "reason")
            else 24
        )
    for row in [keys] + [[display(r.get(k, "")) for k in keys] for r in rows]:
        cells = []
        for value in row:
            if len(value) > 32767:
                raise ValueError("Excel cell too long")
            cell = WriteOnlyCell(ws, value=value)
            cell.data_type = "s"
            cells.append(cell)
        ws.append(cells)
    ws.auto_filter.ref = (
        ws.dimensions
        if hasattr(ws, "dimensions")
        else f"A1:{get_column_letter(len(keys))}{len(rows) + 1}"
    )
    book.save(path)


def csvout(path, rows, keys):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(keys)
        for r in rows:
            vals = [display(r.get(k, "")) for k in keys]
            w.writerow(
                [
                    "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
                    for v in vals
                ]
            )
