"""15 · Attendance: people who said on LinkedIn that they're going. Optional.

Runs only if the config has an `attendance:` section (docs/CONFIG.md). It searches LinkedIn posts for
the event, keeps the recent ones where someone says they'll be there, and works out who's going: the
author, and people tagged by a company page (etp/attendance.py has the rules).

- At an exhibitor: added to that exhibitor's people, ahead of roster people with the same persona.
- At a company that isn't exhibiting: the company joins the list marked `attending_only`, and stages
  20-45 find its website and judge its fit like any other. Only the people seen going are contacted.
- Press, organisers, and people whose company isn't clear: listed in exports/<slug>_attendance.csv only.

Most people post in the last two weeks, so run it again then:

    python run.py stage s15_attendance --spend --force

New posts are added to the saved ones, and stages 20-60 pick up only what's new.

Cost: 1 RapidAPI call per page of 10 posts. Stops unless --spend.
"""
from __future__ import annotations

import datetime as dt

from etp import attendance as att
from etp.common import load, save, say
from etp.providers import linkedin_posts, search_posts
from etp.runner import record_spend, spend_ok


def collect(cfg: dict) -> tuple[dict, int]:
    """-> ({post key: post}, calls made)"""
    a = cfg["attendance"]
    if a["source"] == "csv":
        posts, calls = linkedin_posts.from_csv(a["file"]), 0
        return {p["url"] or f"{p['author']['name']}|{p['date']}": p for p in posts}, calls
    found, calls = {}, 0
    for kw in a["keywords"]:
        for page in range(1, int(a.get("max_pages") or 10) + 1):
            posts, total = search_posts(str(kw), page)
            calls += 1
            found.update({p["url"] or f"{p['author']['name']}|{p['date']}": p for p in posts})
            if not posts or page * linkedin_posts.PER_PAGE >= total:
                break
    return found, calls


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    a = cfg.get("attendance")
    if not a:
        say("15 attendance: skipped (optional: add `attendance:` to the config to find people posting about the event)")
        return
    saved = load(slug, "attendance")
    posts = saved.get("posts") or {}
    if not posts or opts.get("force"):
        pages = len(a["keywords"]) * int(a.get("max_pages") or 10)
        say(f"15 attendance: posts mentioning {', '.join(map(str, a['keywords']))}")
        if a["source"] != "csv" and not spend_ok(opts, f"up to {pages} RapidAPI calls", "s15_attendance"):
            return
        new, calls = collect(cfg)
        record_spend(slug, "s15_attendance", "rapidapi", calls)
        posts = {**new, **posts}

    ex = load(slug, "exhibitors")
    # Judge each post by the day it was collected, so a later re-run doesn't age out people already found.
    today = dt.date.today().isoformat()
    kept, why = [], {}
    for p in posts.values():
        p.setdefault("collected", today)
        reason = att.keep(p, cfg, dt.date.fromisoformat(p["collected"]))
        if reason:
            why[reason] = why.get(reason, 0) + 1
        else:
            kept.append(p)
    people = att.people(kept, cfg, ex)
    save(slug, "attendance", {"posts": posts, "people": people, "review": att.names_without_tag(kept, cfg)})
    save(slug, "exhibitors", att.attach(ex, {"people": people}))

    roles: dict = {}
    for r in people:
        roles[r["role"]] = roles.get(r["role"], 0) + 1
    say(f"15 attendance: {len(posts)} posts, {len(kept)} from people going"
        + (" (dropped: " + ", ".join(f"{k} {v}" for k, v in sorted(why.items())) + ")" if why else ""))
    say(f"15 done: {len(people)} people | " + ", ".join(f"{k} {v}" for k, v in roles.items()) + ". Next: stage 20.")
