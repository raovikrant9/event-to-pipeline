"""Hunter (https://hunter.io): people with a known email at a domain, and an email finder.

- roster: Domain Search, personal addresses only. The email comes with the person, so stage 60 has
  nothing more to buy for them. Hunter lists people it has an address for, not everyone at the
  company, so expect fewer names than from Prospeo, Apollo or PDL.
- reveal_by_name: Email Finder, for booth staff. Charged only when an email is found.

Free plans can only see the first 10 people per company; that is handled below.
Hunter's status codes are unusual: 403 = slow down, 429 = your plan's quota is used up.
"""
from __future__ import annotations

from ..common import env, need
from ._http import body, cached, call, store

LABEL, KEY = "Hunter", "HUNTER_API_KEY"
PAGE_SIZE = 25
ROSTER_COST = 3          # estimate: about 1 credit per 10 addresses. The ledger uses Hunter's own count.
COST_NOTE = "emails come with the roster; the finder charges only when it finds one"
BASE = "https://api.hunter.io/v2"


def _get(path: str, params: dict):
    need(KEY)
    return call(f"hunter {path}", "GET", f"{BASE}/{path}", params=params, retry=(403,),
                headers={"X-API-KEY": env(KEY)})


def _linkedin(v: str | None) -> str | None:
    if not v:
        return None
    return v if "/in/" in v else None if "/" in v else f"https://www.linkedin.com/in/{v}"


def roster(domain: str, page: int = 1) -> tuple[list[dict], int, float]:
    d, used = cached("hunter", domain, page), 0.0
    if d is None:
        q = {"domain": domain, "type": "personal", "limit": PAGE_SIZE, "offset": (page - 1) * PAGE_SIZE}
        r = _get("domain-search", q)
        if r.status_code == 400 and "pagination_error" in r.text:  # free plan
            if page > 1:
                return [], 1, 0
            r = _get("domain-search", {**q, "limit": 10})
        d = body("hunter domain-search", r)
        n = len((d.get("data") or {}).get("emails") or [])
        try:
            used = float(r.headers["X-Credits-Used"])
        except (KeyError, ValueError):
            used = -(-n // 10)
        store("hunter", d, domain, page)
    people = []
    for e in (d.get("data") or {}).get("emails") or []:
        first, last = e.get("first_name") or "", e.get("last_name") or ""
        if not (first and last):
            continue
        people.append({"provider_id": None, "first_name": first, "last_name": last, "name": f"{first} {last}",
                       "title": e.get("position_raw") or e.get("position"), "linkedin_url": _linkedin(e.get("linkedin")),
                       "email": (e.get("value") or "").lower() or None, "email_source": "hunter"})
    meta = d.get("meta") or {}
    return people, -(-int(meta.get("results") or 0) // int(meta.get("limit") or PAGE_SIZE)), used


def reveal_by_id(provider_id: str) -> dict:
    return {"email": None, "status": "not_supported"}


def reveal_by_name(first: str, last: str, domain: str) -> dict:
    if not (first and last):
        return {"email": None, "status": "no_name"}
    r = _get("email-finder", {"domain": domain, "first_name": first, "last_name": last})
    if r.status_code in (400, 404, 451):  # unusable name, nothing found, or the person asked to be removed
        return {"email": None, "status": f"http_{r.status_code}"}
    d = body("hunter email-finder", r).get("data") or {}
    return {"email": (d.get("email") or "").lower() or None, "status": (d.get("verification") or {}).get("status"),
            "linkedin_url": _linkedin(d.get("linkedin_url"))}
