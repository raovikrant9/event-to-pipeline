"""45 · Re-check: second look at exhibitors whose website match is doubtful.

Exact name matches lie: a short or generic exhibitor name often resolves to a consumer brand
or an unrelated company with the same name. A company is re-checked when any of these hold:

- the fit judge said it isn't relevant to the event (a strong hint the wrong site was found),
- the website match confidence was low or none,
- the website couldn't be read.

For each, it searches again with the event's industry forced into the query, and if that finds
a different website, reads it and judges it. The new match is accepted only if it's relevant
to the event or the old one wasn't, so a good match is never replaced by a worse one.

Cost per suspect: up to 2 Serper searches + 1 LLM call. Stops unless --spend.
"""
from __future__ import annotations

from etp.common import load, save, say
from etp.runner import record_spend, run_pool, spend_ok
from stages.s20_resolve import resolve
from stages.s30_research import DEFAULT_SIGNALS, research
from stages.s40_fit import judge


def suspicious(res: dict, rs: dict, fit: dict) -> bool:
    return (fit.get("relevant_to_event") is False or res.get("confidence") in ("low", "none")
            or not rs.get("ok"))


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    ex, res, rs, fit, done = (load(slug, n) for n in ("exhibitors", "resolve", "research", "fit", "recheck"))
    todo = [e for k, e in ex.items() if k in fit and k not in done
            and suspicious(res.get(k) or {}, rs.get(k) or {}, fit[k])]
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    say(f"45 recheck: {len(todo)} doubtful matches to re-check")
    if not todo:
        say("45 done. Next: stage 50 (people).")
        return
    if not spend_ok(opts, f"up to {2 * len(todo)} Serper searches + {len(todo)} LLM calls", "s45_recheck"):
        return
    families = (cfg.get("research") or {}).get("signals") or DEFAULT_SIGNALS
    industry = cfg["event"]["industry"]

    def check(e):
        k = e["key"]
        old = res.get(k) or {}
        new = resolve(e["company"], industry, forced=True)
        if not new.get("url") or new["url"] == old.get("url"):
            return {"changed": False, "searches": new.get("searches", 0)}
        new_rs = research(new["url"], families)
        new_fit = judge(cfg, e["company"], new, new_rs)
        if new_fit.get("relevant_to_event") or not fit[k].get("relevant_to_event"):
            return {"changed": True, "old_url": old.get("url"), "resolve": new, "research": new_rs, "fit": new_fit,
                    "searches": new.get("searches", 0), "llm": 1}
        return {"changed": False, "rejected": new["url"], "searches": new.get("searches", 0), "llm": 1}

    done = run_pool(todo, check, done, slug, "recheck", workers=6)
    changed = 0
    for e in todo:
        r = done.get(e["key"]) or {}
        if r.get("changed"):
            res[e["key"]], rs[e["key"]], fit[e["key"]] = r["resolve"], r["research"], r["fit"]
            changed += 1
    save(slug, "resolve", res)
    save(slug, "research", rs)
    save(slug, "fit", fit)
    record_spend(slug, "s45_recheck", "serper", sum((done.get(e["key"]) or {}).get("searches", 0) for e in todo))
    record_spend(slug, "s45_recheck", "llm", sum((done.get(e["key"]) or {}).get("llm", 0) for e in todo))
    say(f"45 done: {changed} corrected to a better-matching website. Next: stage 50.")
