"""90 · Export: three CSVs in exports/, ready for a spreadsheet, a CRM or a sequencer.

- `<slug>_exhibitors.csv`: every exhibitor, best fit first: booth, website + match confidence,
  what they sell, fit, reason, evidence, people found, sendable contacts.
- `<slug>_contacts.csv`: every person picked in stage 50 with their email decision
  (`status`, `hold_reason`, `verification`, `esp`).
- `<slug>_sequencer.csv`: only `send` contacts, with the columns most sequencers import
  (email, first_name, last_name, company_name, website, title) plus event fields you can use
  as merge variables (booth, persona, what_they_sell, fit_reason, event). Check `exhibiting` before
  writing "saw you're exhibiting": people stage 15 found can be going without a booth.
- `<slug>_attendance.csv`: everyone stage 15 saw going, with the post, including press and the people
  it couldn't place.

Free. `--min-fit high` limits the exhibitors file to that fit and better.
"""
from __future__ import annotations

import csv

from etp.common import ROOT, load, say
from etp.fit import ORDER, meets

EX_COLS = ["company", "booth", "website", "url_confidence", "what_they_sell", "who_they_sell_to", "category",
           "relevant_to_event", "fit", "exclusion", "fit_reason", "evidence", "confidence", "people", "sendable",
           "exhibiting", "city", "state", "country", "source"]
CT_COLS = ["company", "exhibiting", "booth", "fit", "persona", "name", "first_name", "last_name", "title", "from_booth",
           "seen_going", "post_url", "linkedin_url", "email", "email_source", "status", "hold_reason", "verification", "esp"]
SQ_COLS = ["email", "first_name", "last_name", "company_name", "website", "title", "linkedin_url", "booth",
           "persona", "what_they_sell", "fit_reason", "event", "exhibiting", "seen_going"]
AT_COLS = ["role", "name", "title", "company", "how", "booth_in_post", "booth_owner", "linkedin_url", "posted_by",
           "post_date", "post_url", "post_text"]


def rows(ctx) -> tuple[list[dict], list[dict]]:
    slug = ctx["slug"]
    ex, res, fit, ppl, ct = (load(slug, n) for n in ("exhibitors", "resolve", "fit", "people", "contacts"))
    exs, cts = [], []
    for k, e in ex.items():
        r, f = res.get(k) or {}, fit.get(k) or {}
        people = (ppl.get(k) or {}).get("people") or []
        send = 0
        for p in people:
            c = ct.get(p["id"]) or {}
            send += c.get("status") == "send"
            cts.append({**p, **{n: c[n] for n in ("name", "first_name", "last_name") if c.get(n)},
                        "key": k, "company": e["company"], "booth": e["booth"], "fit": f.get("fit", ""),
                        "exhibiting": "no" if e.get("attending_only") else "yes",
                        "seen_going": (p.get("attending") or {}).get("how") or "",
                        "post_url": (p.get("attending") or {}).get("post_url") or "",
                        "linkedin_url": c.get("linkedin_url") or p.get("linkedin_url") or "",
                        "email": c.get("email") or "", "email_source": c.get("email_source") or "",
                        "status": c.get("status") or "not checked", "hold_reason": c.get("hold_reason") or "",
                        "verification": "; ".join(f"{a}={b}" for a, b in (c.get("verification") or {}).items()),
                        "esp": c.get("esp") or "", "website": r.get("url") or "",
                        "what_they_sell": f.get("what_they_sell", ""), "fit_reason": f.get("fit_reason", "")})
        exs.append({**e, **{c: f.get(c, "") for c in ("what_they_sell", "who_they_sell_to", "category",
                                                      "relevant_to_event", "fit", "exclusion", "fit_reason",
                                                      "evidence", "confidence")},
                    "website": r.get("url") or e.get("website") or "", "url_confidence": r.get("confidence", ""),
                    "people": len(people), "sendable": send,
                    "exhibiting": "no" if e.get("attending_only") else "yes"})
    exs.sort(key=lambda x: (ORDER.get(x["fit"] or "low", 3), -x["sendable"], x["company"].lower()))
    return exs, cts


def _write(path, cols, data) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(data)


def run(ctx, opts) -> None:
    slug, cfg = ctx["slug"], ctx["cfg"]
    exs, cts = rows(ctx)
    if opts.get("min_fit"):
        exs = [e for e in exs if meets(e["fit"], opts["min_fit"])]
    out = ROOT / "exports"
    out.mkdir(exist_ok=True)
    send = [{**c, "company_name": c["company"], "event": cfg["event"]["name"]} for c in cts if c["status"] == "send"]
    _write(out / f"{slug}_exhibitors.csv", EX_COLS, exs)
    _write(out / f"{slug}_contacts.csv", CT_COLS, cts)
    _write(out / f"{slug}_sequencer.csv", SQ_COLS, send)
    seen = load(slug, "attendance")
    if seen:
        _write(out / f"{slug}_attendance.csv", AT_COLS, seen["people"] + seen["review"])
    say(f"90 export: {len(exs)} exhibitors, {len(cts)} contacts, {len(send)} sendable -> exports/{slug}_*.csv")
