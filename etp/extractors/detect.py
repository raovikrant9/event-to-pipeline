"""`python run.py detect <event url>`: can we get this event's exhibitor list, and how?

Runs before anything is spent. Some events simply don't publish a machine-readable list, and
it's better to know in two minutes than after an hour of setup. Reports: the exhibitor
platform (ExpoCAD, MapYourShow, ...), the best candidate list pages, whether the list looks
virtualised (a copy-paste would be partial) or behind a login, and the exhibitor count the
site advertises (so you can check your list is complete).
"""
from __future__ import annotations

import re
import urllib.parse

from ..providers.web import fetch

PLATFORMS = [
    ("expocad", "ExpoCAD", r"expocad\.com", "public directory + floorplan: use source.type expocad with the floorplan URL"),
    ("mapyourshow", "MapYourShow", r"mapyourshow\.com", "exhibitor list public; booth staff need a planner login: "
                                                        "use extractors/mapyourshow_snippet.js"),
    ("a2z", "a2z / Personify", r"a2zinc\.net|/ehome/", "paginated HTML table: save it as CSV"),
    ("swapcard", "Swapcard", r"swapcard\.com", "single-page app behind a login: export from the app or copy the list"),
    ("cvent", "Cvent", r"cvent\.com", "varies by event; often an app login: export or copy the list"),
    ("expofp", "ExpoFP", r"expofp\.com", "JSON floorplan with names per booth: save as CSV"),
]
LIST_HINTS = ("exhibitor", "floorplan", "floor-plan", "expo-hall", "vendors", "sponsors", "directory")
SELLER_TRAP = ("why-exhibit", "book-a-booth", "prospectus", "become-an-exhibitor", "sponsorship", "rates")
VIRTUAL = ("slick-cell", "slick-viewport", "ag-virtual", "react-window", "virtual-scroll", "ReactVirtualized")


def candidate_links(html: str, base: str) -> list[tuple[int, str]]:
    out = {}
    for m in re.finditer(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.S | re.I):
        href, text = m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))
        blob = (href + " " + text).lower()
        score = sum(3 if h in href.lower() else 1 for h in LIST_HINTS if h in blob)
        if any(re.search(p, href, re.I) for _, _, p, _ in PLATFORMS):
            score += 20  # a link to a directory platform beats any keyword
        if any(t in href.lower() for t in SELLER_TRAP):
            score -= 8   # pages selling booths, not listing exhibitors
        if score > 0:
            full = urllib.parse.urljoin(base, href)
            if full.startswith("http"):
                out[full] = max(out.get(full, 0), score)
    return sorted(((s, u) for u, s in out.items()), reverse=True)[:8]


def advertised_count(html: str) -> int | None:
    nums = [int(m.group(1)) for m in re.finditer(r"(\d{2,4})\+?\s*(?:exhibitors|vendors|companies|booths)", html, re.I)]
    return max(nums) if nums else None


def report(url: str) -> list[str]:
    html = fetch(url)
    if html is None:
        return [f"could not fetch {url} (blocked, down, or not HTML). Get the list from the organiser as a CSV."]
    lines = []
    hay = (url + " " + html[:400_000]).lower()
    plats = [p for p in PLATFORMS if re.search(p[2], hay)]
    lines.append("platform: " + (", ".join(f"{p[1]} ({p[3]})" for p in plats) if plats else "none recognised"))
    v = [t for t in VIRTUAL if t in html]
    if v:
        lines.append(f"WARNING: virtualised grid ({', '.join(v)}): a copy-paste only gets the visible rows")
    if re.search(r"log ?in to view|sign in to (view|see)|members only|password[- ]protected", html, re.I):
        lines.append("looks gated behind a login: you'll need the exhibitor/attendee portal or an export")
    n = advertised_count(html)
    if n:
        lines.append(f"the site advertises about {n} exhibitors: check your list against that")
    links = candidate_links(html, url)
    if links:
        lines.append("candidate list pages:")
        lines += [f"   {u}" for _, u in links]
    return lines
