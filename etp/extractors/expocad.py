"""ExpoCAD: pull the complete exhibitor list from an event's public floorplan site.

The floorplan page (`https://<host>.expocad.com/Events/<code>/index.html`) is a JavaScript
shell that renders from two JSON endpoints. Copying rows out of the rendered table gives a
partial list (it's a virtualised grid that only renders what's on screen). The endpoints give
everything:

  /<code>/Directory/List?pageNo=N   the directory: name, booths, location, contact, categories (50/page)
  /<code>/webdrawing                every booth polygon with its display name

The floorplan is used as a cross-check: an exhibitor on the floor but missing from the
directory is kept and flagged (`source = floorplan_only`), never silently dropped.

These are the same requests your browser makes when you open the public floorplan. Check
the event's terms of use before running it, and keep the request rate polite (it fetches one
page at a time).
"""
from __future__ import annotations

import re
import sys
import time
import urllib.parse

import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def parse_target(url: str) -> tuple[str, str]:
    """'https://x.expocad.com/Events/26abc/index.html' -> ('x.expocad.com', '26abc')."""
    p = urllib.parse.urlparse(url)
    parts = [x for x in p.path.split("/") if x and x.lower() not in ("events", "index.html", "directory")]
    if not p.netloc or not parts:
        raise SystemExit(f"could not find an ExpoCAD host and event code in {url}")
    return p.netloc, parts[0]


def _get(session, url: str):
    last = None
    for a in range(3):
        try:
            r = session.get(url, timeout=40)
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}"
        except (requests.RequestException, ValueError) as e:
            last = str(e)[:120]
        time.sleep(1.5 * (a + 1))
    print(f"  ! failed: {url} ({last})", file=sys.stderr)
    return None


def floor_names(drawing) -> dict:
    """Booth display names from a /webdrawing response -> {name: {booths, held}}."""
    root = drawing[0] if isinstance(drawing, list) else (drawing or {})
    out: dict = {}
    for b in root.get("booths") or []:
        name = re.sub(r"^[*\s]+", "", (b.get("displayName") or "").strip())  # strip stacked '*' markers
        if not name or b.get("status") in ("0", "4"):  # available / deleted
            continue
        held = b.get("status") == "1"  # on hold, not a confirmed exhibitor
        rec = out.setdefault(name, {"booths": set(), "held": held})
        rec["booths"].add(b.get("boothNumber") or "")
        rec["held"] = rec["held"] and held
    return out


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def merge(records: list[dict], floor: dict) -> list[dict]:
    """Directory records + floorplan names -> exhibitors (pure function, tested)."""
    rows, seen = [], {}
    for r in records:
        name = (r.get("exhibitorName") or "").strip()
        if not name:
            continue
        info = r.get("directoryInfo") or {}
        booths = [b.get("boothNumber") for b in info.get("booths") or [] if b.get("boothNumber")]
        cats = r.get("categories") or info.get("categories") or []
        if isinstance(cats, list):
            cats = "; ".join(c.get("name", str(c)) if isinstance(c, dict) else str(c) for c in cats)
        key = _norm(name)
        if key in seen:  # same company listed twice: merge booths
            prev = seen[key]
            prev["booth"] = " ".join(sorted(set(prev["booth"].split() + booths)))
            continue
        row = {"company": name, "booth": " ".join(booths), "website": r.get("website") or "",
               "email": r.get("email") or "", "city": r.get("city") or "", "state": r.get("state") or "",
               "country": r.get("country") or "", "categories": cats or "", "source": "expocad", "staff": []}
        seen[key] = row
        rows.append(row)
    for name, rec in floor.items():
        if _norm(name) not in seen:
            rows.append({"company": name, "booth": " ".join(sorted(b for b in rec["booths"] if b)), "website": "",
                         "email": "", "city": "", "state": "", "country": "", "categories": "",
                         "source": "floorplan_held" if rec["held"] else "floorplan_only", "staff": []})
    return rows


def load(url: str) -> list[dict]:
    host, code = parse_target(url)
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*",
                      "Referer": f"https://{host}/{code}/directory"})
    base = f"https://{host}/{code}/Directory/List"
    first = _get(s, f"{base}?pageNo=1&searchFilter=&sort=company")
    if not first:
        raise SystemExit("ExpoCAD directory returned nothing: is the floorplan URL right?")
    records = list(first.get("results") or [])
    total = first.get("totalPages") or 1
    for n in range(2, total + 1):
        d = _get(s, f"{base}?pageNo={n}&searchFilter=&sort=company")
        records += (d or {}).get("results") or []
        time.sleep(0.5)
    return merge(records, floor_names(_get(s, f"https://{host}/{code}/webdrawing?requestedWidth=1000")))
