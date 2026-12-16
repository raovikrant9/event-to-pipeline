"""50 · People: who to reach at each exhibitor that fits.

For every exhibitor with fit at or above `icp.min_fit` and no hard exclusion:

1. Booth staff listed for the event (from a MapYourShow export) are candidates first.
2. The company roster is pulled from the contact database you chose (`enrichment.database`),
   `people.max_pages` pages of 25 (default 1).
   No title filter on purpose: provider title filters are literal and miss most of a sales
   org, so the persona rules in the config classify every title instead (etp/people.py).
3. The best people per persona, booth staff first, up to `people.per_company_cap`.

Companies that aren't exhibiting (`attending_only`, from stage 15) get no roster pull: only the people seen
going are considered, because nobody else there has anything to do with the event.

Companies whose roster is smaller than `people.small_company_max` count as small, which
switches on personas marked `only_small` (e.g. Owner / President, who is the sales lead there).

Cost depends on the database (etp/providers/databases.py). Rosters are cached for 30 days.
Stops unless --spend.
"""
from __future__ import annotations

import hashlib

from etp.common import load, need, say
from etp.fit import meets
from etp.people import same_person, select
from etp.providers import databases
from etp.runner import record_spend, run_pool, spend_ok


def pid(company_key: str, name: str) -> str:
    return hashlib.sha1(f"{company_key}|{(name or '').lower()}".encode()).hexdigest()[:12]


def staff_names(e: dict) -> list[str]:
    return sorted(s["name"] for s in e.get("staff") or [])


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    ex, res, fit, done = (load(slug, n) for n in ("exhibitors", "resolve", "fit", "people"))
    if opts.get("force"):
        done = {}
    pc = cfg["people"]
    min_fit = (cfg["icp"].get("min_fit") or "medium")
    max_pages = int(pc.get("max_pages") or 1)
    todo = [e for k, e in ex.items() if (k not in done or done[k].get("error") or done[k].get("staff", staff_names(e)) != staff_names(e))
            and (res.get(k) or {}).get("domain")
            and meets((fit.get(k) or {}).get("fit"), min_fit) and (fit.get(k) or {}).get("exclusion", "none") == "none"]
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    say(f"50 people: {len(todo)} exhibitors at fit '{min_fit}' or better to staff up")
    if not todo:
        say("50 done. Next: stage 60 (emails).")
        return
    db, db_name = databases.get(cfg), databases.name_of(cfg)
    cost = f"up to {sum(1 for e in todo if not e.get('attending_only')) * max_pages * db.ROSTER_COST} {db.LABEL} credits" if db.ROSTER_COST else "no credits"
    if not spend_ok(opts, f"{cost} ({db.LABEL}: {db.COST_NOTE})", "s50_people"):
        return
    if db.KEY:
        need(db.KEY)

    def staff_up(e):
        dom = res[e["key"]]["domain"]
        people, pages, used = [], 1, 0
        page = 1
        while not e.get("attending_only") and page <= min(pages, max_pages):
            rows, pages, credits = db.roster(dom, page)
            used += credits
            people += rows
            page += 1
        small = not e.get("attending_only") and len(people) < int(pc.get("small_company_max") or 0)
        staff = [{**s, "company": e["company"]} for s in e.get("staff") or []]
        for s in staff:  # someone tagged in a post comes without a title: the roster may know it
            twin = None if s.get("title") else next((p for p in people if same_person(s, p)), None)
            s["title"] = s.get("title") or (twin or {}).get("title") or ""
        cands = staff + \
                [{**p, "company": e["company"], "from_booth": False, "database": db_name} for p in people]
        picked = select(cands, pc, small)
        for p in picked:
            p["id"] = pid(e["key"], p.get("name"))
        # On a re-run for newly found people, keep everyone already picked: they may have been contacted.
        have = {p["id"] for p in picked}
        picked += [p for p in (before.get(e["key"]) or {}).get("people") or [] if p["id"] not in have]
        return {"people": picked, "roster_size": len(people), "credits": used, "staff": staff_names(e)}

    before = {e["key"]: done[e["key"]] for e in todo if (done.get(e["key"]) or {}).get("people")}
    done = run_pool(todo, staff_up, done, slug, "people", workers=3)  # databases throttle above ~3
    record_spend(slug, "s50_people", db_name, sum((done.get(e["key"]) or {}).get("credits", 0) for e in todo))
    personas: dict = {}
    none = 0
    for e in todo:
        ps = (done.get(e["key"]) or {}).get("people") or []
        none += 0 if ps or (done.get(e["key"]) or {}).get("error") else 1
        for p in ps:
            personas[p["persona"]] = personas.get(p["persona"], 0) + 1
    failed = [done[e["key"]]["error"] for e in todo if (done.get(e["key"]) or {}).get("error")]
    if failed:
        say(f"   ! {len(failed)} lookups failed and will be retried on the next run. First: {failed[0]}")
    say(f"50 done: {sum(personas.values())} people | " + ", ".join(f"{k} {v}" for k, v in personas.items())
        + (f" | {none} exhibitors with nobody matching" if none else "") + ". Next: stage 60.")
