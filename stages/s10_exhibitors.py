"""10 · Exhibitors: load the list from `source:` and clean it.

- Reads the list from a CSV, an ExpoCAD floorplan, or a MapYourShow export (see etp/extractors/).
- Optional `source.booth_staff`: a MapYourShow export whose booth contacts are attached to the
  matching exhibitors (matched on normalised company name).
- Strips sponsor labels from names ("Acme Corp - GOLD SPONSOR"), drops booths that are show
  infrastructure (registration, lounges, stages...), and merges duplicates (booths and staff
  are combined).
- Warns when whole letters of the alphabet are missing, or when the list is much shorter than
  `source.expected_count`: the classic sign of a partial copy from a virtualised page.

Writes data/<slug>/exhibitors.json. Free. Re-running reloads the source; later stages keep
their results because exhibitors are keyed by normalised name.
"""
from __future__ import annotations

import re

from etp.attendance import attach
from etp.common import company_key, load, save, say
from etp.extractors import csv_list, expocad, mapyourshow

SPONSOR = re.compile(r"\s*[-|(]?\s*\b(corporate |title |platinum |gold |silver |bronze )?sponsor\b\)?", re.I)
INFRA = re.compile(
    r"^(show office|office|lounge|registration|entrance|theater|theatre|pavilion|cafe|food court|first aid|"
    r"storage|security|press room|hall|hold|held|reserved|available|tbd|tba|parking|restroom|atm|shuttle|"
    r"stage|booth)\b|(presentation stage|learning lab|resource center|innovation hub|exhibit hall|coat check)",
    re.I)


def clean_name(name: str) -> str:
    return re.sub(r"\s+", " ", SPONSOR.sub(" ", name)).strip(" ,-|")


def load_source(src: dict) -> list[dict]:
    t = src["type"]
    if t == "csv":
        return csv_list.load(src["path"])
    if t == "expocad":
        return expocad.load(src["url"])
    return mapyourshow.load(src["path"])


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    src = cfg["source"]
    raw = load_source(src)
    staff_by_key: dict = {}
    if src.get("booth_staff"):
        for rec in mapyourshow.load(src["booth_staff"]):
            staff_by_key.setdefault(company_key(rec["company"]), []).extend(rec["staff"])

    out: dict = {}
    infra = 0
    for r in raw:
        name = clean_name(r["company"])
        if not name or INFRA.search(name):
            infra += 1
            continue
        key = company_key(name)
        if not key:
            continue
        staff = [{**s, "from_booth": True} for s in (r.get("staff") or []) + staff_by_key.get(key, [])]
        if key in out:  # duplicate listing: merge booths, staff and any missing fields
            prev = out[key]
            prev["booth"] = " ".join(sorted(set((prev["booth"] + " " + (r.get("booth") or "")).split())))
            prev["staff"] += [s for s in staff if s["name"] not in {p["name"] for p in prev["staff"]}]
            for f in ("website", "email", "city", "state", "country", "categories"):
                prev[f] = prev[f] or r.get(f) or ""
            continue
        out[key] = {"key": key, "company": name, "booth": r.get("booth") or "", "website": r.get("website") or "",
                    "email": r.get("email") or "", "city": r.get("city") or "", "state": r.get("state") or "",
                    "country": r.get("country") or "", "categories": r.get("categories") or "",
                    "source": r.get("source") or src["type"], "staff": staff}
    n_staff = sum(len(e["staff"]) for e in out.values())
    save(slug, "exhibitors", attach(dict(out), load(slug, "attendance")))  # keep what stage 15 found

    say(f"10 exhibitors: {len(raw)} rows -> {len(out)} unique exhibitors"
        + (f", {infra} show-infrastructure booths dropped" if infra else "")
        + (f", {n_staff} booth staff attached" if n_staff else ""))
    letters = {e["company"][:1].upper() for e in out.values()}
    missing = [c for c in "ABCDEFGHIJKLMNOPRSTW" if c not in letters]  # letters almost every big list has
    if len(out) >= 100 and missing:
        say(f"   WARNING: no exhibitors starting with {', '.join(missing)}. The list may be partial "
            "(virtualised page?). See README 'Getting the exhibitor list'.")
    exp = src.get("expected_count")
    if exp and len(out) < 0.9 * int(exp):
        say(f"   WARNING: {len(out)} exhibitors but the event advertises ~{exp}. The list may be partial.")
    say("10 done. Next: stage 15 (who's posting about it, optional), then stage 20.")
