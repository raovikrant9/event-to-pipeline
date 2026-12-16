"""97 · Replies: read back who answered. Optional, free, read-only.

    python run.py replies

- Email: every SmartLead campaign stage 95 pushed to.
- LinkedIn: every Outflo campaign stage 96 pushed to.
- Another tool: a CSV, with `replies.file` in the config. Columns: email or linkedin_url, status, and
  optionally text and date. Statuses: replied, positive, negative, unsubscribed, bounced, accepted, sent.

Only people this event pushed are matched. Writes data/<slug>/replies.json; the docket (stage 98) puts
the answers first. Run it again whenever you want fresh answers: each run replaces the last.
"""
from __future__ import annotations

import csv
from pathlib import Path

from etp.common import ROOT, demo_mode, load, now, save, say
from etp.providers import email_replies, linkedin_replies
from etp.providers.outflo import slug as li_slug
from stages.s90_export import rows
from stages.s96_outflo_push import NO_EMAIL

STATUSES = ("positive", "replied", "negative", "unsubscribed", "accepted", "bounced", "sent")


def from_csv(path: str) -> list[dict]:
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    if not p.exists():
        raise SystemExit(f"replies.file not found: {p}")
    with p.open(newline="", encoding="utf-8-sig") as f:
        out = [{k.strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]
    bad = sorted({r.get("status", "").lower() for r in out} - set(STATUSES))
    if bad:
        raise SystemExit(f"{p.name}: unknown status {bad}. Use: {', '.join(STATUSES)}")
    return out


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    _, people = rows(ctx)
    by_email = {p["email"]: p["id"] for p in people if p.get("email")}
    by_li = {li_slug(p["linkedin_url"]): p["id"] for p in people if p.get("linkedin_url")}
    by_id = {p["id"]: p for p in people}
    if demo_mode():  # pushing is disabled in the demo, so pretend everyone who could be pushed was
        mail = {p["email"]: "demo" for p in people if p["status"] == "send"}
        li = {p["id"]: "demo" for p in people if p["status"] in NO_EMAIL and p.get("linkedin_url")}
    else:
        mail, li = load(slug, "pushed"), load(slug, "pushed_linkedin")
    out: dict = {}

    for cid in sorted(set(mail.values())):
        answers = email_replies(cid, [e for e, c in mail.items() if c == cid])
        for e, c in mail.items():
            if c == cid and e in by_email:
                out.setdefault(by_email[e], {})["email"] = answers.get(e) or {"status": "sent"}
    for cid in sorted(set(li.values())):
        theirs = {li_slug(by_id[i]["linkedin_url"]): i for i, c in li.items() if c == cid and i in by_id}
        answers = linkedin_replies(cid, list(theirs))
        for s, i in theirs.items():
            out.setdefault(i, {})["linkedin"] = answers.get(s) or {"status": "queued"}
    f = (cfg.get("replies") or {}).get("file")
    for r in from_csv(f) if f else []:
        channel = "email" if r.get("email") else "linkedin"
        i = by_email.get(r.get("email", "").lower()) or by_li.get(li_slug(r.get("linkedin_url")))
        if i:
            out.setdefault(i, {})[channel] = {"status": r["status"].lower(), "text": r.get("text", ""),
                                              "at": r.get("date", "")[:10]}
    save(slug, "replies", {"pulled": now(), "people": out})
    if not out:
        say("97 replies: nobody has been contacted yet (push with stage 95 or 96, or set `replies.file`).")
        return
    n: dict = {}
    for chans in out.values():
        for channel, r in chans.items():
            n[f"{channel} {r['status']}"] = n.get(f"{channel} {r['status']}", 0) + 1
    say(f"97 done: {len(out)} people contacted | " + ", ".join(f"{k} {v}" for k, v in sorted(n.items()))
        + ". Next: python run.py docket")
