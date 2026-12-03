"""40 · Fit: an LLM judges every exhibitor against your ICP, from the website evidence.

The prompt is built from `event.industry` and `icp:` in the config (etp/fit.py), so your
product and what a good customer looks like live in the config, never in code. Each verdict
has: what they sell, who to, category, whether they're relevant to the event at all, fit
(high / medium / low), a hard exclusion if one applies, a one-sentence reason, the evidence
used, and a confidence. Temperature 0, cached by prompt.

Cost: 1 LLM call per exhibitor (DeepSeek: well under a cent each). Stops unless --spend.
"""
from __future__ import annotations

from etp.common import load, say
from etp.fit import system_prompt, user_prompt
from etp.providers import llm_json
from etp.runner import record_spend, run_pool, spend_ok


def judge(cfg: dict, company: str, res: dict, research: dict) -> dict:
    return llm_json(system_prompt(cfg), user_prompt(company, res.get("url"), research.get("signals") or {},
                                                    research.get("text") or "", res.get("snippets") or ""))


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    ex, res, rs, done = (load(slug, n) for n in ("exhibitors", "resolve", "research", "fit"))
    if opts.get("force"):
        done = {}
    todo = [e for k, e in ex.items() if k in res and k not in done]
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    say(f"40 fit: {len(todo)} exhibitors to judge")
    if not todo:
        say("40 done. Next: stage 45 (re-check doubtful matches).")
        return
    if not spend_ok(opts, f"{len(todo)} LLM calls", "s40_fit"):
        return
    done = run_pool(todo, lambda e: judge(cfg, e["company"], res[e["key"]], rs.get(e["key"]) or {}),
                    done, slug, "fit", workers=8)
    record_spend(slug, "s40_fit", "llm", len(todo))
    counts: dict = {}
    for e in todo:
        f = (done.get(e["key"]) or {}).get("fit", "error")
        counts[f] = counts.get(f, 0) + 1
    say("40 done: " + ", ".join(f"{k} {counts[k]}" for k in ("high", "medium", "low", "error") if k in counts)
        + ". Next: stage 45.")
