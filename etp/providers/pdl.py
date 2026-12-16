"""People Data Labs (https://peopledatalabs.com): company rosters with work emails included.

- roster: Person Search. 1 credit per PERSON returned, not per page, so a full page of 25 costs 25.
  Work emails come with the record, so stage 60 buys nothing more for these people.
- reveal_by_name: Person Enrichment, for booth staff. Charged per match, with or without an email.

Free plans return true/false in place of emails. Those people are kept with no email, so they end
as `hold_no_email` (and can still go to LinkedIn).
"""
from __future__ import annotations

from ..common import env, need
from ._http import body, cached, call, store

LABEL, KEY = "People Data Labs", "PDL_API_KEY"
PAGE_SIZE = 25
ROSTER_COST = 25
COST_NOTE = "1 credit per person returned, emails included; booth staff cost 1 credit per match"
BASE = "https://api.peopledatalabs.com/v5/person"


def _person(p: dict) -> dict:
    li = p.get("linkedin_url")
    email = p.get("work_email")
    return {"first_name": (p.get("first_name") or "").title(), "last_name": (p.get("last_name") or "").title(),
            "linkedin_url": (li if li.startswith("http") else f"https://www.{li.removeprefix('www.')}")
            if isinstance(li, str) and li else None,
            "email": email.lower() if isinstance(email, str) and email else None}


def roster(domain: str, page: int = 1) -> tuple[list[dict], int, float]:
    d, used = cached("pdl", domain, page), 0
    if d is None:
        need(KEY)
        q = {"query": {"term": {"job_company_website": domain}}, "size": PAGE_SIZE}
        if page > 1:
            token = (cached("pdl", domain, page - 1) or {}).get("scroll_token")
            if not token:
                return [], page - 1, 0
            q["scroll_token"] = token
        # Search allows about 10 requests a minute by default, so back off in longer steps.
        r = call("pdl search", "POST", f"{BASE}/search", json=q, headers={"X-Api-Key": env(KEY)}, wait=8)
        d = {"data": [], "total": 0} if r.status_code == 404 else body("pdl search", r)
        used = len(d.get("data") or [])
        store("pdl", d, domain, page)
    people = []
    for p in d.get("data") or []:
        x = _person(p)
        people.append({**x, "provider_id": p.get("id"), "name": f"{x['first_name']} {x['last_name']}".strip(),
                       "title": p.get("job_title"), "email_source": "pdl"})
    return people, -(-int(d.get("total") or 0) // PAGE_SIZE), used


def reveal_by_id(provider_id: str) -> dict:
    """Search already returned everything PDL has on this person; asking again would cost a credit."""
    return {"email": None, "status": "no_email"}


def reveal_by_name(first: str, last: str, domain: str) -> dict:
    if not (first and last):
        return {"email": None, "status": "no_name"}
    need(KEY)
    r = call("pdl enrich", "GET", f"{BASE}/enrich", headers={"X-Api-Key": env(KEY)},
             params={"first_name": first, "last_name": last, "company": domain, "min_likelihood": 6})
    if r.status_code == 404:
        return {"email": None, "status": "no_match"}
    x = _person(body("pdl enrich", r).get("data") or {})
    return {"email": x["email"], "status": "match", "linkedin_url": x["linkedin_url"], "credits": 1}
