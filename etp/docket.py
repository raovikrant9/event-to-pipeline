"""Turn the event's results into the docket's data: one card per company, people on it, answers first.

Who gets a card: exhibitors at `icp.min_fit` or better with no exclusion, companies that aren't
exhibiting but have someone going (no booth), and anyone who answered, whatever their fit.
"""
from __future__ import annotations

import re

from .common import company_key
from .fit import ORDER, meets

# Strongest first. This order sorts cards, and picks one status when someone was reached on both channels.
STATUS = ["positive", "replied", "accepted", "negative", "unsubscribed", "bounced", "sent", "queued"]
LABEL = {"positive": "Interested", "replied": "Replied", "accepted": "Accepted", "negative": "Not interested",
         "unsubscribed": "Opted out", "bounced": "Bounced", "sent": "Contacted", "queued": "In campaign"}
ANSWERED = ("positive", "replied", "accepted", "negative", "unsubscribed")
STOP = ("negative", "unsubscribed")


def link(url: str | None) -> str:
    """Only web links: posts and lists are other people's text."""
    return url if re.match(r"https?://", url or "", re.I) else ""


def booth_list(text: str | None) -> list[str]:
    return [b for b in re.split(r"[\s,|]+", text or "") if b]


def _parts(booth: str) -> tuple[str, int]:
    m = re.search(r"\d+", booth)
    return re.sub(r"[^A-Za-z]", "", booth.split(m.group())[0] if m else booth).upper(), int(m.group()) if m else 0


def zone(booth: str, zones: list[dict]) -> str:
    """The tab a booth belongs to: your `docket.zones`, else its letter and thousand ('W 2000s')."""
    if not booth:
        return ""
    prefix, n = _parts(booth)
    for z in zones or []:
        if str(z.get("prefix") or "").upper() not in ("", prefix):
            continue
        if int(z.get("from") or 0) <= n <= int(z.get("to") or 10 ** 9):
            return str(z["name"])
    if zones:
        return "Other booths"
    return f"{prefix} {n // 1000 * 1000}s".strip() if n >= 1000 else f"{prefix} 1–999".strip()


def next_step(person: dict, status: str, booth: str, notes: dict) -> str:
    own = notes.get(person["name"].lower())
    if own:
        return own
    first, at = person["name"].split()[0], f"booth {booth}" if booth else ""
    if status in ("positive", "replied"):
        return f"Answer {first} and agree a time" + (f", then go to {at}." if at else " to meet at the show.")
    if status == "accepted":
        return f"{first} connected but hasn't written. " + (f"Stop by {at}." if at else "Message to meet up at the show.")
    if status in STOP:
        return f"Don't follow up with {first}."
    return ""


def build(cfg: dict, exhibitors: dict, fit: dict, contacts: list[dict], replies: dict, today: str) -> dict:
    dk = cfg.get("docket") or {}
    notes = {str(k).lower(): str(v) for k, v in (dk.get("notes") or {}).items()}
    min_fit = cfg["icp"].get("min_fit") or "medium"
    answers = replies.get("people") or {}
    by_company: dict[str, list] = {}
    for c in contacts:
        by_company.setdefault(c["key"], []).append(c)

    cards = []
    for k, e in exhibitors.items():
        f = fit.get(k) or {}
        mine = by_company.get(k, [])
        good = meets(f.get("fit"), min_fit) and (f.get("exclusion") or "none") == "none"
        if not good and not any(c["id"] in answers for c in mine):
            continue
        booths = booth_list(e.get("booth"))
        booth = booths[0] if booths else ""
        picked = {c["name"].lower() for c in mine}
        # People seen at the event who aren't contacts (their title isn't one of your personas).
        extra = [s for s in e.get("staff") or [] if s["name"].lower() not in picked
                 and company_key(s["name"]) != company_key(e["company"])]
        team, said = [], []
        for p in mine + extra:
            chans = answers.get(p.get("id")) or {}
            best = min(chans.items(), key=lambda kv: STATUS.index(kv[1]["status"]), default=None)
            status = best[1]["status"] if best else ""
            seen = p.get("attending") or {}
            how = {"posted": "Posted about the event", "tagged": f"Tagged by {seen.get('posted_by')}"}.get(
                seen.get("how")) or ("Listed as booth staff" if p.get("from_booth") else "")
            team.append({"n": p["name"], "t": p.get("title") or "", "li": link(p.get("linkedin_url")), "how": how,
                         "st": status, "lab": LABEL.get(status, ""), "rank": STATUS.index(status) if status else 99,
                         "here": bool(seen or p.get("from_booth"))})
            if status in ANSWERED:
                channel, r = best
                said.append({"n": p["name"], "st": status, "lab": LABEL[status], "ch": channel, "txt": r.get("text") or "",
                             "at": r.get("at") or "", "next": next_step(p, status, booth, notes)})
        team.sort(key=lambda p: (p["rank"], not p["here"]))
        said.sort(key=lambda r: STATUS.index(r["st"]))
        post = next((s["attending"] for s in e.get("staff") or [] if s.get("attending")), None)
        other = next((s["attending"]["booth_owner"] for s in e.get("staff") or []
                      if e.get("attending_only") and (s.get("attending") or {}).get("booth_owner")), "")
        cards.append({
            "id": k, "co": e["company"], "booth": booth, "more": booths[1:], "zone": zone(booth, dk.get("zones")),
            "fit": f.get("fit") or "low", "does": f.get("what_they_sell") or "", "to": f.get("who_they_sell_to") or "",
            "why": f.get("fit_reason") or "", "team": team, "replies": said,
            "contacted": sum(1 for p in team if p["st"]),
            "note": notes.get(e["company"].lower()) or (f"Their post mentions the {other} booth." if other else ""),
            "post": {"by": post["posted_by"], "url": link(post["post_url"]), "txt": post["post_text"][:260]} if post else None})
    cards.sort(key=lambda c: (not c["booth"], _parts(c["booth"]) if c["booth"] else ("", 0), ORDER.get(c["fit"], 3),
                              c["co"].lower()))

    events = []
    for i, x in enumerate(dk.get("events") or []):
        events.append({"id": f"event-{company_key(x.get('title'))}-{x.get('day') or i}", **{n: str(x.get(n) or "") for n in (
            "day", "start", "end", "title", "host", "booth", "where", "access", "why")}, "url": link(str(x.get("url") or ""))})
    events.sort(key=lambda x: (x["day"] or "9", x["start"]))
    for c in cards:
        c["talks"] = [{n: x[n] for n in ("day", "start", "title", "where")} for x in events
                      if x["booth"] and x["booth"] in [c["booth"], *c["more"]]]

    plan = [str(p) for p in dk.get("plan") or []]
    hot = sorted(((r, c) for c in cards for r in c["replies"] if r["st"] not in STOP), key=lambda x: STATUS.index(x[0]["st"]))
    plan += [f"{r['next']} ({c['co']})" for r, c in hot[: max(0, 6 - len(plan))]]
    ev = cfg["event"]
    every = [r for p in answers.values() for r in p.values()]
    return {"slug": cfg["slug"], "event": ev["name"], "venue": str(ev.get("venue") or ""),
            "dates": [str(ev[n]) for n in ("start", "end") if ev.get(n)],
            "cards": cards, "events": events, "plan": plan, "built": today, "pulled": (replies.get("pulled") or "")[:10],
            "counts": {"contacted": len(answers), "answered": sum(1 for r in every if r["status"] in ANSWERED)}}
