"""Load an exhibitor list from any CSV.

Column names are matched loosely (case-insensitive): company / exhibitor / name / organisation
for the company; booth / stand; website / url / domain; email; city; state; country;
categories. With no header row that names a company column, the first column is the company
and the second (if any) the booth. Virtual-grid exports (a `slick-cell` style header) are
detected and the header row is kept as data, because it's actually the first exhibitor.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

COLS = {
    "company": ("company", "exhibitor", "exhibitor name", "company name", "name", "organization", "organisation"),
    "booth": ("booth", "booth number", "booths", "stand"),
    "website": ("website", "url", "web", "domain", "homepage"),
    "email": ("email", "e-mail", "company email"),
    "city": ("city",), "state": ("state", "province", "region"), "country": ("country",),
    "categories": ("categories", "category", "products"),
}


def load(path: str) -> list[dict]:
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"exhibitor list not found: {p}")
    with p.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if not rows:
        return []
    header = [h.strip().lower() for h in rows[0]]
    idx = {k: next((header.index(c) for c in names if c in header), None) for k, names in COLS.items()}
    if idx["company"] is None:
        # no usable header: column 0 = company, column 1 = booth; keep row 0 unless it's a grid artefact
        idx = {k: None for k in COLS}
        idx["company"], idx["booth"] = 0, (1 if len(rows[0]) > 1 else None)
        if re.match(r"^(slick|cell|column)", rows[0][0].strip(), re.I):
            rows = rows[1:]
    else:
        rows = rows[1:]
    out = []
    for r in rows:
        get = lambda k: (r[idx[k]].strip() if idx[k] is not None and idx[k] < len(r) else "")  # noqa: E731
        if get("company"):
            out.append({k: get(k) for k in COLS} | {"source": f"csv:{p.name}", "staff": []})
    return out
