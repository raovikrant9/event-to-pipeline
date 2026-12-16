"""Who said on LinkedIn that they're going to the event. Pure text rules, no API calls.

A post (the same shape from every source, see etp/providers/linkedin_posts.py):
  {url, date, text, author: {name, type: user|company, headline, linkedin_url}, mentions: [{name, linkedin_url}]}

1. keep(): is this post about going to THIS event? First failing rule is the reason it's dropped:
   too_old > not_this_event > past_event (a recap, or another year) > no_attendance_language.
2. people(): who in the post is going: the author, and anyone tagged in it.
3. place(): what they are to you: exhibitor staff, an attendee from another company, press or the
   organiser, or unplaced (no company we can be sure of: yours to look at, never contacted).
4. attach(): put them on the exhibitor list, so the normal stages judge, enrich and verify them.
"""
from __future__ import annotations

import datetime as dt
import re

from .common import company_key
from .people import same_person

BOOTH = re.compile(r"\b(?:booth|stand)\s*(?:#|no\.?|number)?\s*:?\s*#?\s*([A-Z]{0,2}-?\d{1,5}[A-Z]?)\b", re.I)
RECAP = re.compile(r"thank(?:s| you) (?:to everyone|for (?:visiting|stopping|coming))|what a (?:week|show)|wrapped up|"
                   r"that'?s a wrap|\brecap\b|highlights from|was a (?:great|huge) success", re.I)
FIRST_PERSON = re.compile(
    r"\b(?:i'?ll be|i will be|i'?m (?:heading|headed|going|attending|exhibiting|speaking)|we'?ll be|we will be|"
    r"we(?:'re| are) (?:heading|headed|going|attending|exhibiting|back|ready|excited|gearing)|"
    r"(?:our|the \w+) team (?:will|is)|heading to|headed to|here we come|will be (?:at|in|attending|exhibiting))\b", re.I)
CUE = re.compile(
    r"\b(?:see (?:you|us) (?:at|there|in|next week)|meet (?:us|me|our|with)|let'?s (?:meet|connect|catch up)|"
    r"stop by|swing by|drop by|visit (?:us|our)|find us|join us|come (?:by|see|visit|say)|attending|exhibiting|"
    r"days? to go|week to go|on ?site|(?:excited|ready|looking forward) (?:for|to)\b|seeing (?:everyone|you all))", re.I)
PRESS = re.compile(r"\b(?:magazine|media|news|journal|press|publications?|association|chamber of commerce|"
                   r"university|convention center)\b", re.I)


def _names(cfg: dict) -> re.Pattern:
    """The event's names without a year: 'Acme Expo 2027' also matches 'Acme Expo' and '#AcmeExpo'."""
    out = set()
    for k in cfg["attendance"]["keywords"]:
        words = re.sub(r"\b20\d\d\b", "", str(k)).strip(" #").split()
        if words:
            out.add(r"\W*".join(map(re.escape, words)))
    return re.compile("(?:" + "|".join(sorted(out, key=len, reverse=True)) + ")", re.I)


def event_year(cfg: dict) -> int | None:
    ev = cfg["event"]
    m = re.search(r"\b(20\d\d)\b", f"{ev.get('start') or ''} {ev.get('name') or ''}")
    return int(m.group(1)) if m else None


def _clean(text: str | None) -> str:
    return " ".join((text or "").replace("’", "'").replace("‘", "'").split())


def keep(post: dict, cfg: dict, today: dt.date) -> str | None:
    """-> why the post is dropped, or None to keep it."""
    text, names = _clean(post.get("text")), _names(cfg)
    try:
        posted = dt.date.fromisoformat((post.get("date") or "")[:10])
    except ValueError:
        return "no_date"
    if posted < today - dt.timedelta(days=int(cfg["attendance"].get("days") or 30)):
        return "too_old"
    if not names.search(text):
        return "not_this_event"
    year = event_year(cfg)
    years = {int(y) for y in re.findall(names.pattern + r"\W{0,3}(20\d\d)\b", text, re.I)}
    if year and years and year not in years:
        return "past_event"
    going = BOOTH.search(text) or FIRST_PERSON.search(text) or CUE.search(text)
    if not going:
        return "past_event" if RECAP.search(text) else "no_attendance_language"
    return None


def headline(text: str | None) -> tuple[str, str]:
    """'VP Sales at Acme Pumps | Dad of 3' -> ('VP Sales', 'Acme Pumps'). ('', '') without an 'at'."""
    for seg in re.split(r"\s*[|•·]\s*", text or ""):
        m = re.match(r"(.*?)(?:\s+at\s+|\s*@\s*)(.+)$", seg.strip(), re.I)
        if m:
            return m.group(1).strip(" ,-"), re.split(r"\s+[-–—]\s+|,\s+(?!inc|llc|ltd|corp)", m.group(2), flags=re.I)[0].strip(" .,")
    return "", ""


def match_exhibitor(name: str, exhibitors: dict) -> str | None:
    """Company name -> exhibitor key: same name, or one starts with the other. Ambiguous = no match."""
    k = company_key(name)
    if len(k) < 3:
        return None
    if k in exhibitors:
        return k
    near = [x for x in exhibitors if min(len(x), len(k)) >= 6 and (x.startswith(k) or k.startswith(x))]
    return near[0] if len(near) == 1 else None


def booth_owner(text: str, exhibitors: dict) -> tuple[str, str | None]:
    """-> (booth number in the text, the exhibitor there). Posts often drop the hall letter."""
    m = BOOTH.search(text)
    if not m:
        return "", None
    b = m.group(1).upper().replace("-", "")
    hits = {}
    for k, e in exhibitors.items():
        for x in re.split(r"[\s,|]+", (e.get("booth") or "").upper().replace("-", "")):
            if x and (x == b or x.lstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ") == b):
                hits[k] = x
    return b, next(iter(hits)) if len(hits) == 1 else None


def people(posts: list[dict], cfg: dict, exhibitors: dict) -> list[dict]:
    """Everyone going, one row per LinkedIn profile, placed."""
    press = [p.lower() for p in cfg["attendance"].get("press") or []]
    listed = {k: e for k, e in exhibitors.items() if not e.get("attending_only")}
    found: dict[str, dict] = {}

    def add(name, url, title, company, how, sure, post):
        slug = (url or "").split("?")[0].rstrip("/").lower()
        if not name or "/in/" not in slug:
            return
        booth, at_booth = booth_owner(_clean(post["text"]), listed)
        key = match_exhibitor(company, listed) if company else None
        if key:
            role = "exhibitor"
        elif company and (PRESS.search(company) or any(p in company.lower() for p in press)):
            role = "press_or_organiser"
        elif company and sure:
            role = "attendee"
        else:
            role = "unplaced"
        row = {"name": name, "title": title, "company": company, "linkedin_url": url, "role": role, "exhibitor": key,
               "how": how, "sure": sure, "booth_in_post": booth,
               "booth_owner": listed[at_booth]["company"] if at_booth else "", "posted_by": post["author"]["name"],
               "post_url": post.get("url") or "", "post_date": (post.get("date") or "")[:10],
               "post_text": _clean(post["text"])[:400]}
        old = found.get(slug)
        # Their own post says more about them than someone else tagging them.
        if old is None or (sure and not old["sure"]):
            found[slug] = row

    for post in posts:
        a = post["author"]
        title, company = headline(a.get("headline"))
        if a["type"] == "company":
            poster_company = a["name"]
        else:
            if not company:  # 'Acme Pumps | Regional Manager': only trust it if it's an exhibitor
                segs = re.split(r"\s*[|•·]\s*", a.get("headline") or "")
                company = next((s for s in segs if company_key(s) in listed), "")
                title = title or next((s for s in segs if s != company), "") if company else title
            add(a["name"], a.get("linkedin_url"), title, company, "posted", True, post)
            poster_company = ""  # a person tags friends and customers too, so it says nothing about them
        for m in post.get("mentions") or []:
            add(m.get("name"), m.get("linkedin_url"), "", poster_company, "tagged", False, post)
    return sorted(found.values(), key=lambda r: (r["role"], r["company"].lower(), r["name"]))


def names_without_tag(posts: list[dict], cfg: dict) -> list[dict]:
    """'Maya Ortiz and Ben Hale will be at booth 12' with no @-tag. Nobody to look up automatically,
    so these only go in the attendance CSV for you to read."""
    known = {w.lower() for t in (cfg["event"]["name"], cfg["event"]["industry"]) for w in re.findall(r"\w+", t)}
    full = r"[A-Z][a-z]+ [A-Z][a-z]+"
    rows = []
    for p in posts:
        tagged = {(m.get("name") or "").lower() for m in p.get("mentions") or []}
        for s in re.split(r"(?<=[.!?])\s+|\n+", (p.get("text") or "")):
            if not (FIRST_PERSON.search(s) or CUE.search(s) or re.search(r"\b(?:will be|team|booth)\b", s, re.I)):
                continue
            for lst in re.findall(rf"\b(?:{full}(?:, )?)*(?:{full})?,? ?(?:and|&) {full}\b", s):
                for n in re.findall(full, lst):
                    if n.lower() not in tagged and not any(w.lower() in known for w in n.split()):
                        rows.append({"name": n, "role": "named_without_tag", "how": "named in text",
                                     "posted_by": p["author"]["name"], "post_url": p.get("url") or "",
                                     "post_date": (p.get("date") or "")[:10], "post_text": _clean(s)[:400]})
    return rows


def attach(exhibitors: dict, attendance: dict) -> dict:
    """Add the people to their exhibitor, and other companies as `attending_only` records (no booth).
    Safe to repeat: stage 10 calls it again whenever the exhibitor list is reloaded."""
    for r in attendance.get("people") or []:
        if r["role"] == "exhibitor":
            e = exhibitors.get(r["exhibitor"])
        elif r["role"] == "attendee":
            key = company_key(r["company"])
            e = exhibitors.setdefault(key, {
                "key": key, "company": r["company"], "booth": "", "website": "", "email": "", "city": "", "state": "",
                "country": "", "categories": "", "source": "linkedin", "staff": [], "attending_only": True}) if key else None
        else:
            e = None
        if not e:
            continue
        seen = {k: r[k] for k in ("how", "sure", "posted_by", "post_url", "post_date", "post_text", "booth_in_post",
                                  "booth_owner")}
        person = {"first_name": r["name"].split()[0], "last_name": " ".join(r["name"].split()[1:]), "name": r["name"],
                  "title": r["title"], "email": "", "linkedin_url": r["linkedin_url"], "from_booth": False,
                  "attending": seen}
        twin = next((s for s in e["staff"] if same_person(s, person)), None)
        if twin:
            twin["attending"] = seen
            for k in ("title", "linkedin_url"):
                twin[k] = twin.get(k) or person[k]
        else:
            e["staff"].append(person)
    return exhibitors
