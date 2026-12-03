"""Email checks: MX lookup (free) and independent verifiers (Kitt, MillionVerifier).

Each verifier returns {"status": <raw answer>, "pass": bool}. To add another (ZeroBounce,
NeverBounce...), write a function with that shape and add it to VERIFIERS.
"""
from __future__ import annotations

import time

import requests

from ..common import env, need

_MX: dict = {}


def mx_hosts(domain: str) -> list[str]:
    domain = (domain or "").lower()
    if domain in _MX:
        return _MX[domain]
    for a in range(3):
        try:
            r = requests.get("https://dns.google/resolve", params={"name": domain, "type": "MX"}, timeout=15)
            if r.status_code == 200:
                hosts = [x["data"].split()[-1].rstrip(".").lower()
                         for x in r.json().get("Answer") or [] if x.get("type") == 15]
                _MX[domain] = hosts
                return hosts
        except requests.RequestException:
            pass
        time.sleep(0.8 * (a + 1))
    return []


def classify_esp(hosts: list[str]) -> str:
    m = " ".join(hosts or []).lower()
    if not m.strip():
        return "none"
    for esp, words in (("google", ("google", "aspmx")), ("microsoft", ("outlook", "office365")),
                       ("proofpoint", ("pphosted", "proofpoint")), ("mimecast", ("mimecast",))):
        if any(w in m for w in words):
            return esp
    return "other"


def kitt(email: str) -> dict:
    """https://trykitt.ai. Passes on validity 'valid'."""
    need("KITT_API_KEY")
    d = requests.post("https://api.trykitt.ai/job/verify_email", timeout=90, json={"email": email, "realtime": True},
                      headers={"x-api-key": env("KITT_API_KEY"), "Content-Type": "application/json"}).json()
    status = d.get("validity") or "error"
    return {"status": status, "pass": status == "valid"}


def millionverifier(email: str) -> dict:
    """https://millionverifier.com. Passes on result 'ok' (catch_all and unknown fail)."""
    need("MILLIONVERIFIER_API_KEY")
    d = requests.get("https://api.millionverifier.com/api/v3/", timeout=40,
                     params={"api": env("MILLIONVERIFIER_API_KEY"), "email": email}).json()
    status = d.get("result") or "error"
    return {"status": status, "pass": status == "ok"}


VERIFIERS = {"kitt": kitt, "millionverifier": millionverifier}
KEYS = {"kitt": "KITT_API_KEY", "millionverifier": "MILLIONVERIFIER_API_KEY"}


def verify(email: str, name: str) -> dict:
    return VERIFIERS[name](email)
