"""Which people at an exhibitor to reach: persona rules from `people:` in the config.

Titles are matched with case-insensitive regular expressions. A title matching the global
`exclude` list is dropped. Personas are checked in order and the first that matches (and
whose own `exclude` doesn't) wins; order is also contact priority. Booth staff the exhibitor
listed for the event, and people who said on LinkedIn they're going, come before roster people
of the same persona, because they're the ones who'll be there.

Small companies: below `people.small_company_max` employees (or with no roster titles that
match), the owner or president often IS the sales leader. Personas can include those titles
with `only_small: true` so they're used only for small companies.
"""
from __future__ import annotations

import re

_ABBREV = [(r"\bmgr\b|\bmanger\b", "manager"), (r"\bdir\b\.?", "director"), (r"\bsr\.?\b", "senior"),
           (r"\bvp\b", "vp"), (r"&", " and ")]


def normalise(title: str | None) -> str:
    t = (title or "").lower().strip()
    for pat, rep in _ABBREV:
        t = re.sub(pat, rep, t)
    return re.sub(r"\s+", " ", t)


def classify(title: str | None, people_cfg: dict, small: bool = False) -> tuple[str, int] | None:
    """-> (persona, priority) or None."""
    t = normalise(title)
    if not t or any(re.search(p, t) for p in people_cfg.get("exclude") or []):
        return None
    for i, p in enumerate(people_cfg.get("personas") or []):
        if p.get("only_small") and not small:
            continue
        if any(re.search(m, t) for m in p["match"]) and not any(re.search(x, t) for x in p.get("exclude") or []):
            return p["name"], i
    return None


def same_person(a: dict, b: dict) -> bool:
    """Same name. Some databases mask last names until you pay ('Do***e'): then compare what shows."""
    x, y = (a.get("name") or "").lower(), (b.get("name") or "").lower()
    if x == y:
        return True
    if ("*" in x) == ("*" in y):
        return False
    masked, full = (x, y) if "*" in x else (y, x)
    return bool(re.fullmatch(re.sub(r"(\\\*)+", ".*", re.escape(masked)), full))


def select(candidates: list[dict], people_cfg: dict, small: bool = False) -> list[dict]:
    """Classify, order (persona, then people known to be going) and cap per company."""
    picked = []
    for c in candidates:
        r = classify(c.get("title"), people_cfg, small)
        if r:
            picked.append({**c, "persona": r[0], "priority": r[1]})
    picked.sort(key=lambda p: (p["priority"], 0 if p.get("from_booth") or p.get("attending") else 1, p.get("name") or ""))
    out: list[dict] = []
    for p in picked:
        twin = next((o for o in out if same_person(o, p)), None)
        if twin is None:
            out.append(p)
            continue
        # The same person from the booth list and the roster: keep one, with what each knows.
        if not twin.get("email") and p.get("email"):
            twin.update(email=p["email"], email_source=p.get("email_source"))
        for k in ("provider_id", "database", "linkedin_url", "attending"):
            twin[k] = twin.get(k) or p.get(k)
    return out[: int(people_cfg.get("per_company_cap") or 4)]
