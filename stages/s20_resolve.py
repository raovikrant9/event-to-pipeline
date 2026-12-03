"""20 · Resolve: find each exhibitor's real website.

Free first: a website column in the list wins, then the domain of a company email (unless
it's a free-mail address). Everyone else is searched on Serper ('"<name>" official website',
then '<name> <event industry> company' if the first isn't conclusive).

Candidates are scored on how well the domain matches the name (exact, prefix, acronym,
distinctive words), result position, and whether it's a homepage. Directories, social
networks, data brokers and event platforms can never win. The result carries a confidence:
high (strong name match), medium, low, or none. **Low-confidence matches are the main source
of wrong-company emails**: stage 45 re-checks them and stage 60 holds them.

Cost: up to 2 Serper searches per exhibitor without a website (cached). Stops unless --spend.
"""
from __future__ import annotations

import re
import urllib.parse

from etp.common import FREE_MAIL, load, root_domain, save, say
from etp.providers import search
from etp.runner import record_spend, run_pool, spend_ok

BLOCKED = {
    "linkedin.com", "facebook.com", "twitter.com", "x.com", "instagram.com", "youtube.com", "tiktok.com",
    "pinterest.com", "wikipedia.org", "reddit.com", "zoominfo.com", "crunchbase.com", "bloomberg.com", "dnb.com",
    "manta.com", "rocketreach.co", "apollo.io", "lusha.com", "owler.com", "pitchbook.com", "opencorporates.com",
    "yelp.com", "yellowpages.com", "bbb.org", "indeed.com", "glassdoor.com", "ziprecruiter.com", "amazon.com",
    "ebay.com", "alibaba.com", "thomasnet.com", "mapyourshow.com", "a2zinc.net", "expocad.com", "swapcard.com",
    "eventscribe.com", "cvent.com", "eventbrite.com", "10times.com", "example.com",
}
LEGAL = {"inc", "llc", "ltd", "co", "corp", "corporation", "company", "incorporated", "limited", "lp", "llp",
         "plc", "gmbh", "sa", "ag", "usa", "us", "international", "group", "holdings", "the"}
WEAK = {"technologies", "technology", "systems", "solutions", "services", "products", "industries",
        "industrial", "engineering", "global", "american", "national", "and", "of", "supply", "equipment"}


def tokens(name: str) -> list[str]:
    n = re.sub(r"\(.*?\)", " ", name.lower())
    return [t for t in re.sub(r"[^a-z0-9]+", " ", n).split() if t not in LEGAL]


def score(company: str, url: str, position: int) -> float:
    """Higher is better; -1 = never this one."""
    host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
    dom = root_domain(host)
    if not dom or dom in BLOCKED:
        return -1
    label = re.sub(r"[^a-z0-9]", "", dom.split(".")[0])
    toks = tokens(company)
    if not toks:
        return -1
    flat, strong = "".join(toks), [t for t in toks if t not in WEAK]
    s = 0.0
    if label == flat:
        s += 10
    elif (flat.startswith(label) or label.startswith(flat)) and min(len(label), len(flat)) >= 5:
        s += 8
    elif flat in label or label in flat:
        s += 6
    s += 2.0 * len([t for t in strong if len(t) >= 4 and t in label])
    if len(toks) >= 3 and len(acro := "".join(t[0] for t in toks)) >= 3 and label.startswith(acro):
        s += 5
    s -= 0.6 * position
    s += 1.0 if dom.endswith(".com") else 0
    s += 1.5 if urllib.parse.urlparse(url).path.strip("/") == "" else 0
    return s


def resolve(company: str, industry: str, forced: bool = False) -> dict:
    """Search for the website. forced=True puts the industry in every query (used by stage 45)."""
    queries = ([f"{company} {industry}", f'"{company}" {industry} official site'] if forced
               else [f'"{company}" official website', f"{company} {industry} company"])
    best, best_s, snippets, used = None, 0.0, [], 0
    for q in queries:
        used += 1
        for i, r in enumerate(search(q, 8)):
            snippets.append(f"{r['title']} -- {r['snippet']}")
            sc = score(company, r["link"], i)
            if sc > best_s:
                best, best_s = r["link"], sc
        if best_s >= 8 and not forced:
            break
    snip = " | ".join(snippets[:5])[:1200]
    if not best:
        return {"url": None, "domain": None, "confidence": "none", "snippets": snip, "searches": used}
    dom = root_domain(best)
    return {"url": f"https://{dom}", "domain": dom, "score": round(best_s, 2), "via": "search",
            "confidence": "high" if best_s >= 8 else "medium" if best_s >= 4 else "low",
            "snippets": snip, "searches": used}


def free_guess(e: dict) -> dict | None:
    if e.get("website") and root_domain(e["website"]):
        d = root_domain(e["website"])
        return {"url": f"https://{d}", "domain": d, "confidence": "high", "via": "list", "snippets": "", "searches": 0}
    d = root_domain(e.get("email"))
    if d and d not in FREE_MAIL:
        return {"url": f"https://{d}", "domain": d, "confidence": "high", "via": "email", "snippets": "", "searches": 0}
    return None


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    ex, done = load(slug, "exhibitors"), load(slug, "resolve")
    if opts.get("force"):
        done = {}
    todo = [e for k, e in ex.items() if k not in done]
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    free = {e["key"]: g for e in todo if (g := free_guess(e))}
    done.update(free)
    paid = [e for e in todo if e["key"] not in free]
    say(f"20 resolve: {len(todo)} exhibitors to resolve, {len(free)} free (website/email in the list), "
        f"{len(paid)} need a search")
    save(slug, "resolve", done)
    if not paid:
        say("20 done. Next: stage 30 (read each website).")
        return
    if not spend_ok(opts, f"up to {2 * len(paid)} Serper searches (~${2 * len(paid) / 1000:.2f})", "s20_resolve"):
        return
    industry = cfg["event"]["industry"]
    done = run_pool(paid, lambda e: resolve(e["company"], industry), done, slug, "resolve", workers=8)
    record_spend(slug, "s20_resolve", "serper", sum((done.get(e["key"]) or {}).get("searches", 0) for e in paid))
    conf: dict = {}
    for e in todo:
        c = (done.get(e["key"]) or {}).get("confidence", "error")
        conf[c] = conf.get(c, 0) + 1
    say("20 done: " + ", ".join(f"{k} {v}" for k, v in sorted(conf.items())) + ". Next: stage 30.")
