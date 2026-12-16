"""Prospeo (https://prospeo.io): company rosters and work emails.

- roster(domain, page): everyone Prospeo has at a company, 25 per page. 1 credit per page
  that returns results; cached for 30 days (repeats are free on Prospeo's side too).
  Deliberately NO title filter: Prospeo's title filter is literal and misses most of a sales
  org. Pull the roster and let the persona rules in the config classify titles.
- reveal_by_id / reveal_by_name: a work email. 1 credit, charged only when one is found.
  Not cached on disk: emails belong in your state files, where you can delete them.

Throttling (HTTP 429) raises instead of returning an empty list: a throttled request is not
"nobody works there".
"""
from __future__ import annotations

import hashlib
import json
import time

import requests

from ..common import ROOT, env, need

LABEL, KEY = "Prospeo", "PROSPEO_API_KEY"
PAGE_SIZE = 25
ROSTER_COST = 1
COST_NOTE = "1 credit per roster page, 1 per email found"
BASE = "https://api.prospeo.io"
CACHE = ROOT / "data" / "cache" / "prospeo"


class Throttled(RuntimeError):
    pass


def _post(endpoint: str, body: dict, tries: int = 5) -> dict:
    need("PROSPEO_API_KEY")
    for a in range(tries):
        try:
            r = requests.post(f"{BASE}/{endpoint}", json=body, timeout=60,
                              headers={"X-KEY": env("PROSPEO_API_KEY"), "Content-Type": "application/json"})
        except requests.RequestException:
            time.sleep(1.5 * (a + 1))
            continue
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 ** a)
            continue
        d = r.json() if r.text else {}
        if d.get("error_code") == "NO_RESULTS":
            return {"results": [], "pagination": {"total_count": 0, "total_page": 0}}
        return d
    raise Throttled(f"prospeo {endpoint}: still throttled after {tries} tries")


def roster(domain: str, page: int = 1) -> tuple[list[dict], int, float]:
    """-> ([{provider_id, first_name, last_name, name, title, linkedin_url}], total_pages, credits used)."""
    used = 0
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (hashlib.md5(f"roster|{domain}|{page}".encode()).hexdigest() + ".json")
    if f.exists() and time.time() - f.stat().st_mtime < 30 * 86400:
        d = json.loads(f.read_text())
    else:
        d = _post("search-person", {"page": page, "filters": {"company": {"websites": {"include": [domain]}}}})
        if d.get("error"):
            raise RuntimeError(f"prospeo search-person: {d.get('error_code') or d}")
        f.write_text(json.dumps(d))
        used = 1 if d.get("results") else 0
    people = []
    for r in d.get("results") or []:
        p = r.get("person") or {}
        people.append({"provider_id": p.get("person_id"), "first_name": p.get("first_name"),
                       "last_name": p.get("last_name"), "name": p.get("full_name"),
                       "title": p.get("current_job_title"), "linkedin_url": p.get("linkedin_url")})
    return people, (d.get("pagination") or {}).get("total_page") or 0, used


def _email(d: dict) -> dict:
    if d.get("error"):
        return {"email": None, "status": (d.get("error_code") or "error").lower()}
    em = (d.get("person") or {}).get("email") or {}
    return {"email": (em.get("email") or "").lower() or None, "status": (em.get("email_status") or "").lower() or None,
            "linkedin_url": (d.get("person") or {}).get("linkedin_url")}


def reveal_by_id(provider_id: str) -> dict:
    return _email(_post("enrich-person", {"data": {"person_id": provider_id}, "enrich_mobile": False}))


def reveal_by_name(first: str, last: str, domain: str) -> dict:
    """For booth staff from a portal: name + company website, no pattern guessing."""
    return _email(_post("enrich-person", {"data": {"first_name": first, "last_name": last,
                                                   "company_website": domain}, "enrich_mobile": False}))
