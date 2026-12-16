"""Apollo (https://apollo.io): company rosters and work emails.

- roster: People API Search, 0 credits. It hides two things until you enrich someone: last names
  come back masked ("Hu***n") and there is no LinkedIn URL. Stage 60 fills both in.
- reveal_*: People Enrichment. Apollo charges 1 credit for a match that returns data, so a person
  can cost a credit (and come back with a LinkedIn URL) even when no email is found.

The key needs access to both endpoints (`mixed_people/api_search`, `people/match`), or be a master key.
"""
from __future__ import annotations

from ..common import env, need
from ._http import body, cached, call, store

LABEL, KEY = "Apollo", "APOLLO_API_KEY"
PAGE_SIZE = 25
ROSTER_COST = 0          # most credits one roster page can cost
COST_NOTE = "roster search is free; 1 credit per person enriched, even if only a LinkedIn URL is found"
BASE = "https://api.apollo.io/api/v1"


def _post(path: str, params: dict) -> dict:
    need(KEY)
    label = f"apollo {path}"
    return body(label, call(label, "POST", f"{BASE}/{path}", params=params,
                            headers={"x-api-key": env(KEY), "Cache-Control": "no-cache"}))


def roster(domain: str, page: int = 1) -> tuple[list[dict], int, float]:
    d = cached("apollo", domain, page)
    if d is None:
        d = _post("mixed_people/api_search", {"q_organization_domains_list[]": [domain], "page": page,
                                              "per_page": PAGE_SIZE})
        store("apollo", d, domain, page)
    people = []
    for p in d.get("people") or []:
        first, last = p.get("first_name") or "", p.get("last_name") or p.get("last_name_obfuscated") or ""
        people.append({"provider_id": p.get("id"), "first_name": first, "last_name": last,
                       "name": f"{first} {last}".strip(), "title": p.get("title"),
                       "linkedin_url": p.get("linkedin_url")})
    return people, -(-int(d.get("total_entries") or 0) // PAGE_SIZE), 0


def _match(params: dict) -> dict:
    d = _post("people/match", {**params, "reveal_personal_emails": "false"})
    p = d.get("person") or {}
    if not p or p.get("match_confidence") == "none":
        return {"email": None, "status": "no_match", "credits": 0}
    email = (p.get("email") or "").lower()
    if "@" not in email or email.startswith("email_not_unlocked"):
        email = None
    li = p.get("linkedin_url") or ""
    return {"email": email, "status": p.get("email_status"), "credits": 1,
            "linkedin_url": li if "/in/" in li else None,      # it can be a Sales Navigator link
            "first_name": p.get("first_name"), "last_name": p.get("last_name")}


def reveal_by_id(provider_id: str) -> dict:
    return _match({"id": provider_id})


def reveal_by_name(first: str, last: str, domain: str) -> dict:
    return _match({"first_name": first, "last_name": last, "domain": domain})
