"""The fit judge: an LLM prompt built from your config, plus the website evidence for one company.

Nothing about your product is in code. The system prompt is assembled from `event.industry`
and the `icp:` section (what you sell, what a good and a bad fit look like, hard exclusions),
so the same code judges exhibitors at a packaging show for a CRM vendor or at a hotel expo
for a linen supplier. The model must answer in a fixed JSON shape (FIELDS) at temperature 0.

`relevant_to_event` doubles as a check on stage 20: a hair-care brand at an industrial show
means the website lookup found the wrong company, and stage 45 re-checks it.
"""
from __future__ import annotations

FIELDS = {
    "what_they_sell": "one specific sentence: the actual product category, not marketing language",
    "who_they_sell_to": "the buyer, e.g. 'plant maintenance managers'",
    "category": "manufacturer | distributor | dealer | service_contractor | consultant | software | "
                "association | government | end_user | media | other",
    "relevant_to_event": "true if they genuinely sell into the event's industry, else false",
    "fit": "high | medium | low",
    "exclusion": "none, or the name of the hard exclusion that applies",
    "fit_reason": "one sentence, specific to this company",
    "evidence": "the concrete evidence you used, or 'none found'",
    "confidence": "high | medium | low (low when the evidence is thin)",
}


def _bullets(items) -> str:
    return "\n".join(f"  - {i}" for i in items or []) or "  - (none given)"


def system_prompt(cfg: dict) -> str:
    icp, ev = cfg["icp"], cfg["event"]
    excl = icp.get("exclusions") or {}
    excl_txt = "\n".join(f'  "{k}": {v}' for k, v in excl.items()) or "  (none)"
    keys = "\n".join(f'  "{k}": "{v}"' for k, v in FIELDS.items())
    return f"""You are a B2B go-to-market analyst qualifying the exhibitors at an event as prospects.

THE EVENT: {ev['name']}, serving this industry: {ev['industry']}.

WHAT WE SELL AND TO WHOM:
{icp['product'].strip()}

A HIGH FIT LOOKS LIKE:
{_bullets(icp.get('good_fit'))}

A LOW FIT LOOKS LIKE:
{_bullets(icp.get('bad_fit'))}

HARD EXCLUSIONS (if one applies, fit is "low" and exclusion is its name):
{excl_txt}

Rules: judge the company's sales motion from the evidence, not its size or fame. "medium" is
for plausible but qualified fits. "low" is a normal, common answer. If the evidence is thin,
say so with confidence "low" instead of inventing detail.

Respond ONLY with a JSON object with exactly these keys:
{{
{keys}
}}"""


def user_prompt(company: str, url: str | None, signals: dict, text: str, snippets: str) -> str:
    sig = [f"{fam}: {', '.join(hits[:12])}" for fam, hits in (signals or {}).items() if hits]
    parts = [f"COMPANY: {company}", f"WEBSITE: {url or '(not found)'}", "",
             "PHRASES FOUND ON THE WEBSITE:", "\n".join(f"  - {s}" for s in sig) or "  - none (site may block scrapers)"]
    if snippets:
        parts += ["", "SEARCH SNIPPETS:", snippets[:1500]]
    parts += ["", "WEBSITE TEXT (truncated):", text[:7000]] if text else \
             ["", "WEBSITE TEXT: (could not be read: judge from the name and snippets)"]
    return "\n".join(parts)


ORDER = {"high": 0, "medium": 1, "low": 2}


def meets(fit: str | None, min_fit: str) -> bool:
    return ORDER.get(fit or "low", 2) <= ORDER[min_fit]
