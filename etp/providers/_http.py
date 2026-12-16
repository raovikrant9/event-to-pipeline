"""Shared by the contact databases: one request helper and one disk cache."""
from __future__ import annotations

import hashlib
import json
import time

import requests

from ..common import ROOT


class Throttled(RuntimeError):
    pass


def call(label: str, method: str, url: str, *, retry: tuple = (429,), tries: int = 5, wait: float = 1.0, **kw):
    """-> the response. Retries network errors, 5xx and the `retry` status codes, then raises:
    a throttled request must never look like "nobody works there"."""
    for a in range(tries):
        try:
            r = requests.request(method, url, timeout=60, **kw)
        except requests.RequestException:
            time.sleep(1.5 * (a + 1))
            continue
        if r.status_code in retry or r.status_code >= 500:
            time.sleep(wait * 2 ** a)
            continue
        return r
    raise Throttled(f"{label}: still failing or throttled after {tries} tries")


def body(label: str, r) -> dict:
    """-> the JSON of a 200, else an error naming the status (bad key, out of credits...)."""
    if r.status_code != 200:
        raise RuntimeError(f"{label}: HTTP {r.status_code} {r.text[:150]}")
    return r.json()


def _file(provider: str, *key):
    d = ROOT / "data" / "cache" / provider
    d.mkdir(parents=True, exist_ok=True)
    return d / (hashlib.md5("|".join(map(str, key)).encode()).hexdigest() + ".json")


def cached(provider: str, *key, days: int = 30):
    f = _file(provider, *key)
    if f.exists() and time.time() - f.stat().st_mtime < days * 86400:
        return json.loads(f.read_text())
    return None


def store(provider: str, data, *key) -> None:
    _file(provider, *key).write_text(json.dumps(data))
