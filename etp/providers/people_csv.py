"""Any other database: a people export (ZoomInfo, Cognism, Clay, Lusha, your CRM...) as a CSV.

    enrichment:
      database: csv
      file: exports/my_people.csv

One row per person. Needs a company website or domain column (a work email also works) to tie
people to exhibitors, plus a name and a title. Column names are matched loosely. Free: no API calls.

How to use it: run stages 10-45 and `export`, upload the good-fit websites to your database, export
the people it has there, then run stages 50 and 60 on that file.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from ..common import FREE_MAIL, ROOT, root_domain

COLS = {
    "first_name": ("firstname", "first"), "last_name": ("lastname", "last", "surname"),
    "name": ("fullname", "name", "contactname", "personname"),
    "title": ("title", "jobtitle", "position", "role"),
    "email": ("email", "workemail", "emailaddress", "businessemail"),
    "linkedin_url": ("linkedinurl", "linkedin", "personlinkedinurl", "linkedinprofile", "linkedinprofileurl",
                     "linkedincontactprofileurl"),
    "domain": ("domain", "companydomain", "website", "companywebsite", "companyurl", "url"),
}


class PeopleCSV:
    LABEL, KEY, PAGE_SIZE, ROSTER_COST = "your CSV", None, 0, 0
    COST_NOTE = "read from your file, no credits"

    def __init__(self, file: str):
        p = Path(file) if Path(file).is_absolute() else ROOT / file
        if not p.exists():
            raise SystemExit(f"enrichment.file not found: {p}")
        with p.open(newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        norm = {re.sub(r"[^a-z]", "", (h or "").lower()): h for h in (rows[0] if rows else {})}
        col = {k: next((norm[a] for a in names if a in norm), None) for k, names in COLS.items()}
        if not (col["domain"] or col["email"]) or not col["title"] or not (col["name"] or col["first_name"]):
            raise SystemExit(f"{p.name} needs a name, a title, and a company website or email column. "
                             f"Found: {', '.join(norm.values()) or 'no rows'}")
        self.by_domain: dict[str, list[dict]] = {}
        for r in rows:
            g = {k: (r.get(h) or "").strip() if h else "" for k, h in col.items()}
            first, last = g["first_name"], g["last_name"]
            if not first and g["name"]:
                first, _, last = g["name"].partition(" ")
            mail_domain = root_domain(g["email"])
            dom = root_domain(g["domain"]) or (None if mail_domain in FREE_MAIL else mail_domain)
            if not dom or not first:
                continue
            li = g["linkedin_url"]
            self.by_domain.setdefault(dom, []).append({
                "provider_id": None, "first_name": first, "last_name": last, "name": f"{first} {last}".strip(),
                "title": g["title"], "linkedin_url": li if "/in/" in li else None,
                "email": g["email"].lower() or None, "email_source": "csv"})

    def roster(self, domain: str, page: int = 1):
        return self.by_domain.get(domain, []) if page == 1 else [], 1, 0

    def reveal_by_id(self, provider_id: str) -> dict:
        return {"email": None, "status": "not_in_file"}

    def reveal_by_name(self, first: str, last: str, domain: str) -> dict:
        for p in self.by_domain.get(domain, []):
            if p["name"].lower() == f"{first} {last}".strip().lower():
                return {"email": p["email"], "status": "in_file", "linkedin_url": p["linkedin_url"], "credits": 0}
        return {"email": None, "status": "not_in_file"}
