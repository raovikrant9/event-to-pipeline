"""MapYourShow: booth staff (name, title, email, LinkedIn) from an exhibitor portal you can log into.

Many shows run their exhibitor/attendee planner on MapYourShow (`<show>.mapyourshow.com`).
When you're logged in, each exhibitor's detail page carries its listed booth contacts. They
are NOT fetched by a separate API call: the page HTML embeds them as a JavaScript data island,

    this.onlinecontactsdata = [ {"fullname": ..., "fname": ..., "lname": ..., "title": ...,
                                 "email": ..., "linkedin": ...}, ... ];

so the rendered page (where buttons get wired up later) is lossy, and the raw HTML is not.

**Getting the data (two ways, both need your own login):**

1. Browser snippet (fastest): open the show's exhibitor list in your logged-in browser, open
   the developer console, paste `extractors/mapyourshow_snippet.js` and press Enter. It
   fetches each exhibitor's detail page from that same tab (so it uses your session), pulls
   the contacts out and downloads `mapyourshow_booth_staff.json`. Point `source.path` at it.
2. Saved pages: save exhibitor detail pages as HTML into a folder and point `source.path` at
   the folder. `parse_html()` reads each one.

Use this only on portals you have legitimate access to (as an exhibitor or attendee), within
the event's terms, and for contacting people about the event. Coverage varies a lot: many
exhibitors list nobody, and the LinkedIn link is often the company page, not the person.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


def _array_after(html: str, marker: str) -> list | None:
    """Bracket-match the JSON array that follows `marker` (strings and escapes respected)."""
    i = html.find(marker)
    if i < 0:
        return None
    start = html.find("[", i)
    if start < 0:
        return None
    depth, in_str, esc, quote = 0, False, False, ""
    for j in range(start, len(html)):
        ch = html[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                in_str = False
        elif ch in "\"'":
            in_str, quote = True, ch
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[start:j + 1])
                except ValueError:
                    return None
    return None


def _staff(c: dict) -> dict:
    first, last = (c.get("fname") or "").strip(), (c.get("lname") or "").strip()
    li = (c.get("linkedin") or "").strip()
    return {"first_name": first, "last_name": last,
            "name": (c.get("fullname") or f"{first} {last}").strip(), "title": (c.get("title") or "").strip(),
            "email": (c.get("email") or "").strip().lower(),
            # portal LinkedIn links are often the company page; keep only personal /in/ profiles
            "linkedin_url": li if "/in/" in li else ""}


def parse_html(html: str) -> dict | None:
    """One saved exhibitor detail page -> {company, staff} or None."""
    contacts = _array_after(html, "onlinecontactsdata")
    m = re.search(r"exhname\s*[:=]\s*['\"](.+?)['\"]", html)
    name = m.group(1) if m else None
    if not name:
        t = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
        name = t.group(1).split("|")[0].strip() if t else None
    if not name:
        return None
    return {"company": name, "staff": [_staff(c) for c in contacts or [] if c.get("fname") or c.get("fullname")]}


def load(path: str) -> list[dict]:
    """The snippet's JSON download, or a folder of saved detail pages -> exhibitors with staff."""
    p = Path(path)
    if not p.exists():
        raise SystemExit(f"MapYourShow data not found: {p}")
    items = []
    if p.is_dir():
        for f in sorted(p.glob("*.htm*")):
            rec = parse_html(f.read_text(errors="replace"))
            if rec:
                items.append(rec)
    else:
        for r in json.loads(p.read_text()):
            items.append({"company": r.get("exhname") or r.get("company") or "", "booth": r.get("booth") or "",
                          "staff": [_staff(c) for c in r.get("contacts") or []]})
    return [{"company": i["company"], "booth": i.get("booth", ""), "website": "", "email": "", "city": "",
             "state": "", "country": "", "categories": "", "source": "mapyourshow", "staff": i["staff"]}
            for i in items if i["company"]]
