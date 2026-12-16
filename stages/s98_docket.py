"""98 · Docket: one page to work the floor from, on a phone.

    python run.py docket      # writes exports/<slug>_docket.html

A single HTML file with no server and no outside requests: answers first with the next step, then every
company by booth number, people seen going, side events, search, and buttons to log what happened
(saved in that phone's browser only). Build it before any outreach and it's a plain target list. Run
`replies` then `docket` again for a fresh one.

Optional `docket:` in the config adds hall names, side events, your own notes and a to-do list.
The file holds people's names and messages: send it to your team, don't publish it.
"""
from __future__ import annotations

import datetime as dt
import json

from etp.common import ROOT, load, say
from etp.docket import build
from stages.s90_export import rows

TEMPLATE = ROOT / "templates" / "docket.html"


def render(data: dict) -> str:
    # "<" is escaped so no post or reply can close the script tag and run as code.
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", " ").replace("\u2029", " ")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/{}", blob)


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    _, contacts = rows(ctx)
    data = build({**cfg, "slug": slug}, load(slug, "exhibitors"), load(slug, "fit"), contacts, load(slug, "replies"),
                 dt.date.today().isoformat())
    if not data["cards"]:
        say("98 docket: no companies at your minimum fit yet. Run stages 10-45 first.")
        return
    out = ROOT / "exports" / f"{slug}_docket.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(render(data), encoding="utf-8")
    say(f"98 docket: {len(data['cards'])} companies, {sum(len(c['team']) for c in data['cards'])} people, "
        f"{data['counts']['answered']} answers -> exports/{out.name}"
        + ("" if data["pulled"] else "  (no replies pulled yet: a target list)"))
