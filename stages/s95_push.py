"""95 · Push: add the sendable contacts to a SmartLead campaign. Optional.

    python run.py push --campaign 123456             # dry run: shows what would be sent
    python run.py push --campaign 123456 --confirm   # uploads

Exhibitors and people from companies that aren't exhibiting need different copy, so they go to different
campaigns: this pushes exhibitors, and `--attendees` pushes the others.

Uploads only `send` contacts not pushed before (tracked in data/<slug>/pushed.json), with the
event fields as custom variables for your copy ({{booth}}, {{what_they_sell}}...). It never
starts the campaign: you review it and press start in SmartLead. Disabled in demo mode.
Using another sequencer? Import exports/<slug>_sequencer.csv, or add a function to
etp/providers/ with the same shape as smartlead.add_leads.
"""
from __future__ import annotations

from etp.common import demo_mode, env, load, save, say
from etp.providers import add_leads
from stages.s90_export import rows


def run(ctx, opts) -> None:
    slug = ctx["slug"]
    if demo_mode():
        say("95 push: disabled in demo mode.")
        return
    cid = opts.get("campaign") or env("SMARTLEAD_CAMPAIGN_ID")
    if not cid:
        raise SystemExit("Give a campaign: python run.py push --campaign <id> (or set SMARTLEAD_CAMPAIGN_ID).")
    pushed = load(slug, "pushed")
    _, cts = rows(ctx)
    want = "no" if opts.get("attendees") else "yes"
    new = [c for c in cts if c["status"] == "send" and c["email"] not in pushed]
    todo = [c for c in new if c["exhibiting"] == want]
    if len(new) > len(todo):
        say(f"   {len(new) - len(todo)} " + ("exhibitor contacts left for a run without --attendees" if want == "no" else
            "people who aren't exhibiting left out: push them to their own campaign with --attendees"))
    say(f"95 push: {len(todo)} new sendable contacts for SmartLead campaign {cid}")
    if not todo:
        return
    for c in todo[:5]:
        say(f"   {c['email']:38} {c['title'][:30]:30} {c['company']}")
    if not opts.get("confirm"):
        say("DRY RUN. Add --confirm to upload. (The campaign still won't send until you start it in SmartLead.)")
        return
    leads = [{"email": c["email"], "first_name": c.get("first_name") or "", "last_name": c.get("last_name") or "",
              "company_name": c["company"], "website": c.get("website") or "", "linkedin_profile": c["linkedin_url"],
              "custom_fields": {"title": c.get("title") or "", "booth": c["booth"] or "", "persona": c["persona"],
                                "what_they_sell": c.get("what_they_sell") or "", "event": ctx["cfg"]["event"]["name"]}}
             for c in todo]
    n = add_leads(str(cid), leads)
    for c in todo:
        pushed[c["email"]] = str(cid)
    save(slug, "pushed", pushed)
    say(f"95 done: SmartLead reports {n} added (duplicates and blocked addresses are skipped by SmartLead).")
