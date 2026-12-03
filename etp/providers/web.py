"""Fetch a company website: homepage plus the few subpages that say how they sell (free)."""
from __future__ import annotations

import re
import urllib.parse

import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def fetch(url: str, timeout: int = 15) -> str | None:
    """HTML of a page, or None. TLS verification is off: plenty of small-company sites have
    broken certificates, and we only read public marketing pages."""
    try:
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"},
                         timeout=timeout, verify=False, allow_redirects=True)
        if r.status_code >= 400 or "html" not in r.headers.get("content-type", "").lower():
            return None
        return r.text[:900_000]
    except requests.RequestException:
        return None


def visible_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return re.sub(r"\s{2,}", " ", soup.get_text(" ", strip=True))


def links(base_url: str, html: str) -> list[tuple[str, str]]:
    """Same-site links as (absolute url, anchor text)."""
    soup = BeautifulSoup(html, "html.parser")
    host = urllib.parse.urlparse(base_url).netloc.lower().removeprefix("www.")
    out = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        full = urllib.parse.urljoin(base_url, href).split("#")[0]
        if urllib.parse.urlparse(full).netloc.lower().removeprefix("www.") == host:
            out.append((full, (a.get_text(" ", strip=True) or "")[:60]))
    return out
