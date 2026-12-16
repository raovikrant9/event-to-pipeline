"""96 · LinkedIn: add the people email can't reach to an Outflo campaign. Optional.

    python run.py linkedin                                      # dry run: who, and their exact messages
    python run.py linkedin --campaign <campaign uuid> --confirm # uploads

Who goes: people with a personal LinkedIn URL whose email ended as `hold_no_email`, `hold_no_mx` or
`hold_unverified`. People who are sendable by email are left to the email campaign.

Who never goes: anyone suppressed (the list is checked again here, in case it grew since stage 60),
and anyone who may work at the wrong company (a low-confidence website match, unless the exhibitor
listed them as booth staff) or was held by the quality gate. Those are counted for you to review.

The messages come from `linkedin:` in the config (docs/CONFIG.md). A message with an empty field or
over the length limit holds that person back instead of sending something broken. People from companies
that aren't exhibiting only get `note_attending` / `followup_attending`, never the exhibitor wording.

Pushed people are tracked in data/<slug>/pushed_linkedin.json. It never launches the campaign.
Setup in Outflo: docs/LINKEDIN.md.
"""
from __future__ import annotations

import re

from etp.common import demo_mode, env, load, root_domain, save, say
from etp.providers import linkedin_add_leads
from stages.s60_contacts import suppression
from stages.s90_export import rows

NO_EMAIL = ("hold_no_email", "hold_no_mx", "hold_unverified")


def render(template: str, fields: dict) -> str | None:
    """Fill {field}s. None if any of them is empty: better no message than 'Hi ,'."""
    names = re.findall(r"\{(\w+)\}", template)
    if any(not str(fields.get(n) or "").strip() for n in names):
        return None
    return re.sub(r"\{(\w+)\}", lambda m: str(fields[m.group(1)]).strip(), template).strip()


def choose(contacts: list[dict], resolved: dict, blocked: set, cfg: dict) -> tuple[list[dict], dict]:
    """-> (leads ready to push, {why someone was left out: count})"""
    li = cfg["linkedin"]
    leads, out, seen = [], {}, set()

    def skip(why):
        out[why] = out.get(why, 0) + 1

    for c in contacts:
        url, email = c.get("linkedin_url") or "", (c.get("email") or "").lower()
        if c["status"] == "hold_suppressed" or root_domain(c.get("website")) in blocked or \
                (email and (email in blocked or root_domain(email) in blocked)):
            skip("suppressed")
        elif c["status"] == "hold_gate":
            skip("review: " + (c.get("hold_reason") or "quality gate"))
        elif c["status"] not in NO_EMAIL:
            continue
        elif "/in/" not in url:
            skip("no LinkedIn profile")
        elif (resolved.get(c["key"]) or {}).get("confidence") == "low" and not (
                c.get("from_booth") or (c.get("attending") or {}).get("sure")):  # their own words name the company
            skip("review: low-confidence website match")
        elif url.lower() in seen:
            skip("duplicate")
        else:
            fields = {**{k: c.get(k) for k in ("first_name", "company", "title", "booth", "what_they_sell")},
                      "event": cfg["event"]["name"]}
            kind = "_attending" if c.get("exhibiting") == "no" else ""
            if not li.get("note" + kind):
                skip("not exhibiting, and no `linkedin.note_attending` set")
                continue
            note = render(li["note" + kind], fields)
            followup = render(li["followup" + kind], fields) if li.get("followup" + kind) else ""
            if note is None or followup is None:
                skip("a message field is empty")
            elif len(note) > int(li.get("note_limit") or 200):
                skip("note over the length limit")
            else:
                seen.add(url.lower())
                leads.append({**c, "note": note, "followup": followup})
    return leads, out


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    if not cfg.get("linkedin"):
        raise SystemExit("Add a `linkedin:` section with your messages to the config (see docs/CONFIG.md).")
    pushed = load(slug, "pushed_linkedin")
    _, contacts = rows(ctx)
    leads, left_out = choose(contacts, load(slug, "resolve"), suppression(cfg), cfg)
    todo = [x for x in leads if x["id"] not in pushed]
    say(f"96 linkedin: {len(todo)} people to add ({len(leads) - len(todo)} pushed before)")
    for why, n in sorted(left_out.items()):
        say(f"   left out, {why}: {n}")
    if not todo:
        return
    for x in todo[:3]:
        say(f"\n   {x['name']}, {x['title']} @ {x['company']}  ({x['status']})\n     note: {x['note']}")
        if x["followup"]:
            say(f"     follow-up: {x['followup']}")
    if not opts.get("confirm"):
        say("\nDRY RUN. Add --campaign <uuid> --confirm to upload. (Nothing sends until you launch it in Outflo.)")
        return
    if demo_mode():
        raise SystemExit("Pushing to a sequencer is disabled in demo mode.")
    cid = opts.get("campaign") or env("OUTFLO_CAMPAIGN_ID")
    if not cid:
        raise SystemExit("Give a campaign: --campaign <uuid> (or set OUTFLO_CAMPAIGN_ID).")

    def done(x):
        pushed[x["id"]] = str(cid)
        save(slug, "pushed_linkedin", pushed)

    r = linkedin_add_leads(str(cid), todo, done)
    for url, why in r["failed"][:5]:
        say(f"   ! {url}: {why}")
    say(f"96 done: {r['added']} added, {r['skipped']} already in the campaign, {len(r['failed'])} failed. "
        "Check a few leads in Outflo, then launch it there.")
