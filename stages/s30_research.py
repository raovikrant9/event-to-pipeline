"""30 · Research: read each exhibitor's website for evidence of how they sell.

Fetches the homepage, then up to 5 subpages chosen by link text and path (products, about,
find-a-rep, distributors, careers, shop...), keeps the visible text, and records which phrases
from each `research.signals` family appear (e.g. outside_sales: "find a rep", "territory
manager"; ecommerce: "add to cart"). Those phrases go to the fit judge as evidence.

Free (plain HTTP). Sites behind bot protection or rendered entirely in JavaScript return
little; they're judged from search snippets and marked `ok: false`.
"""
from __future__ import annotations

import re

from etp.common import load, say
from etp.providers import fetch, links, visible_text
from etp.runner import run_pool

DEFAULT_SIGNALS = {
    "outside_sales": ["find a rep", "rep locator", "sales rep", "territory manager", "regional sales",
                      "area sales manager", "outside sales", "field sales", "sales engineer", "request a quote",
                      "contact sales", "where to buy", "find a distributor", "dealer locator", "branch locator"],
    "ecommerce": ["add to cart", "shopping cart", "checkout", "buy now", "shop now", "free shipping", "order online"],
    "software": ["saas", "free trial", "per user", "book a demo", "api", "cloud platform"],
    "hiring_sales": ["territory sales manager", "outside sales representative", "sales representative",
                     "account executive", "business development"],
}
LINK_WORDS = [("about", 5), ("product", 6), ("solution", 5), ("services", 4), ("industries", 4), ("rep", 7),
              ("distributor", 7), ("dealer", 7), ("where-to-buy", 8), ("find-a", 8), ("sales", 6), ("contact", 4),
              ("career", 5), ("jobs", 5), ("shop", 6), ("store", 5)]


def pick_subpages(base: str, html: str, limit: int = 5) -> list[str]:
    scored: dict = {}
    for url, label in links(base, html):
        path = url.split("://", 1)[-1].split("/", 1)[-1].lower() if "/" in url.split("://", 1)[-1] else ""
        if not path or path.endswith((".pdf", ".jpg", ".png", ".zip")):
            continue
        s = sum(w for kw, w in LINK_WORDS if kw in path) + sum(w - 1 for kw, w in LINK_WORDS if kw in label.lower())
        if s > 0:
            scored[url] = max(scored.get(url, 0), s - 0.01 * len(path))
    return [u for u, _ in sorted(scored.items(), key=lambda kv: -kv[1])[:limit]]


def research(url: str, families: dict) -> dict:
    home = fetch(url) or (fetch(url.replace("https://", "http://")) if url.startswith("https://") else None)
    if home is None:
        return {"ok": False, "reason": "fetch_failed", "text": "", "signals": {}, "pages": 0}
    pages = {url: home}
    for sub in pick_subpages(url, home):
        h = fetch(sub)
        if h:
            pages[sub] = h
    texts = {u: visible_text(h) for u, h in pages.items()}
    low = " ".join(texts.values()).lower()
    careers = " ".join(t for u, t in texts.items() if re.search(r"career|job", u, re.I)).lower()
    signals = {}
    for fam, phrases in families.items():
        hay = careers if fam == "hiring_sales" else low
        signals[fam] = sorted({p for p in phrases if p in hay})
    return {"ok": True, "text": " ".join(texts.values())[:20000], "signals": signals, "pages": len(pages)}


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    res, done = load(slug, "resolve"), load(slug, "research")
    if opts.get("force"):
        done = {}
    families = (cfg.get("research") or {}).get("signals") or DEFAULT_SIGNALS
    todo = [{"key": k, "url": r["url"]} for k, r in res.items() if r.get("url") and k not in done]
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    say(f"30 research: {len(todo)} websites to read (free)")
    done = run_pool(todo, lambda t: research(t["url"], families), done, slug, "research", workers=10)
    ok = sum(1 for t in todo if (done.get(t["key"]) or {}).get("ok"))
    say(f"30 done: {ok} read, {len(todo) - ok} unreadable (judged from search snippets). Next: stage 40 (fit).")
