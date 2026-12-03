"""Serper (https://serper.dev): Google web search, used to find each exhibitor's website.

~$1 per 1,000 searches. Responses are cached in data/cache/serper/ so re-runs are free.
"""
from __future__ import annotations

import hashlib
import json
import time

import requests

from ..common import ROOT, env, need

CACHE = ROOT / "data" / "cache" / "serper"


def search(q: str, num: int = 8) -> list[dict]:
    """-> [{title, link, snippet}] organic results."""
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (hashlib.md5(f"{q}|{num}".encode()).hexdigest() + ".json")
    if f.exists():
        return json.loads(f.read_text())
    need("SERPER_API_KEY")
    last = None
    for a in range(3):
        try:
            r = requests.post("https://google.serper.dev/search", timeout=25, json={"q": q, "num": num},
                              headers={"X-API-KEY": env("SERPER_API_KEY"), "Content-Type": "application/json"})
            if r.status_code == 200:
                out = [{"title": o.get("title", ""), "link": o.get("link", ""), "snippet": o.get("snippet", "")}
                       for o in r.json().get("organic") or []]
                f.write_text(json.dumps(out))
                return out
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = str(e)
        time.sleep(1.5 * (a + 1))
    raise RuntimeError(f"serper search failed: {last}")
