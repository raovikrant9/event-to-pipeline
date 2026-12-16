"""LinkedIn posts that mention the event. The source is the user's choice: `attendance.source`.

- rapidapi: keyword search through a third-party scraper on RapidAPI (`search-posts`). Keyword search
  finds posts that name the event without a hashtag. One call per page of 10 posts.
- csv: posts you collected another way. Columns: author_name, author_type (user or company),
  author_headline, author_url, post_url, posted_date (YYYY-MM-DD), text.

Scrapers break when LinkedIn changes, and collecting posts this way may be against LinkedIn's terms:
that's your call to make. Use what you find to contact people about the event, nothing else.
"""
from __future__ import annotations

import csv
from pathlib import Path

from ..common import ROOT, env, need
from ._http import body, call

PER_PAGE = 10
HOST = "professional-network-data.p.rapidapi.com"


def normalise(p: dict) -> dict:
    """One RapidAPI item -> the shape etp/attendance.py reads."""
    a, rs = p.get("author") or {}, p.get("resharedPost") or {}
    mentions = [{"name": f"{m.get('firstName') or ''} {m.get('lastName') or ''}".strip(),
                 "linkedin_url": f"https://www.linkedin.com/in/{m['publicIdentifier']}"}
                for m in p.get("mentions") or [] if m.get("publicIdentifier")]
    return {"url": p.get("url") or "", "date": (p.get("postedDate") or "")[:10],
            "text": "\n".join(t for t in (p.get("text"), rs.get("text")) if t),
            "author": {"name": a.get("fullName") or "", "type": "company" if a.get("type") == "company" else "user",
                       "headline": a.get("headline") or "", "linkedin_url": a.get("url") or ""},
            "mentions": mentions}


def search(keyword: str, page: int) -> tuple[list[dict], int]:
    """-> (posts, total posts for the keyword). Newest first."""
    need("RAPIDAPI_KEY")
    host = env("RAPIDAPI_LINKEDIN_HOST", HOST)
    label = "linkedin post search"
    for attempt in range(3):  # this endpoint sometimes answers with an empty page that isn't
        d = body(label, call(label, "POST", f"https://{host}/search-posts", headers={
            "Content-Type": "application/json", "x-rapidapi-host": host, "x-rapidapi-key": env("RAPIDAPI_KEY")},
            json={"keyword": keyword, "sortBy": "date_posted", "datePosted": "", "page": page, "contentType": "",
                  "fromMember": [], "fromCompany": [], "mentionsMember": [], "mentionsOrganization": [],
                  "authorIndustry": [], "authorCompany": [], "authorTitle": ""})).get("data") or {}
        if d.get("items"):
            return [normalise(p) for p in d["items"]], int(d.get("total") or 0)
    return [], 0


def from_csv(path: str) -> list[dict]:
    p = Path(path) if Path(path).is_absolute() else ROOT / path
    if not p.exists():
        raise SystemExit(f"attendance.file not found: {p}")
    with p.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    missing = {"author_name", "author_headline", "author_url", "posted_date", "text"} - set(rows[0] if rows else [])
    if missing:
        raise SystemExit(f"{p.name} is missing columns: {', '.join(sorted(missing))}")
    return [{"url": r.get("post_url") or "", "date": r["posted_date"][:10], "text": r["text"], "mentions": [],
             "author": {"name": r["author_name"], "type": r.get("author_type") or "user",
                        "headline": r["author_headline"], "linkedin_url": r["author_url"]}} for r in rows]
