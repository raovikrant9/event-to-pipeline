"""SmartLead (https://smartlead.ai): add leads to an existing campaign, and read the answers. Optional."""
from __future__ import annotations

import re

import requests

from ..common import env, need
from ._http import body, call
from .web import visible_text

BASE = "https://server.smartlead.ai/api/v1"


def add_leads(campaign_id: str, leads: list[dict]) -> int:
    """Upload leads (100 per request). Leads already in the campaign or blocked are skipped by
    SmartLead. Returns how many it reports as added. The campaign only sends once you start it."""
    need("SMARTLEAD_API_KEY")
    added = 0
    for i in range(0, len(leads), 100):
        r = requests.post(f"{BASE}/campaigns/{campaign_id}/leads", params={"api_key": env("SMARTLEAD_API_KEY")},
                          json={"lead_list": leads[i:i + 100],
                                "settings": {"ignore_global_block_list": False, "ignore_unsubscribe_list": False,
                                             "ignore_duplicate_leads_in_other_campaign": False}}, timeout=60)
        r.raise_for_status()
        added += int((r.json() or {}).get("upload_count") or 0)
    return added


POSITIVE = {"Interested", "Meeting Request", "Information Request"}
NEGATIVE = {"Not Interested", "Wrong Person"}
AUTOMATIC = {"Out Of Office"}


def _get(path: str, **params):
    need("SMARTLEAD_API_KEY")
    label = f"smartlead {path}"
    return body(label, call(label, "GET", f"{BASE}{path}", params={"api_key": env("SMARTLEAD_API_KEY"), **params}, wait=3))


def status(stats: list[dict]) -> str:
    """One lead's statistics rows (one per email sent) -> a single status."""
    cat = next((s["lead_category"] for s in stats if s.get("lead_category")), None)
    if any(s.get("is_unsubscribed") for s in stats) or cat == "Do Not Contact":
        return "unsubscribed"
    if any(s.get("is_bounced") for s in stats) or cat == "Sender Originated Bounce":
        return "bounced"
    if cat in POSITIVE:
        return "positive"
    if cat in NEGATIVE:
        return "negative"
    return "replied" if cat not in AUTOMATIC and any(s.get("reply_time") for s in stats) else "sent"


def _reply_text(campaign_id: str, email: str) -> str:
    """Their last reply without the quoted thread. '' if it can't be read: the status still counts."""
    try:
        lead = _get("/leads/", email=email)
        history = _get(f"/campaigns/{campaign_id}/leads/{lead['id']}/message-history").get("history") or []
    except (RuntimeError, KeyError, TypeError, ValueError):
        return ""
    theirs = [m for m in history if (m.get("type") or "").upper() == "REPLY"]
    text = visible_text(theirs[-1].get("email_body") or "") if theirs else ""
    return re.split(r"\bOn .{5,120}? wrote:|-{2,} ?Original Message|\bFrom: ", text)[0].strip()[:600]


def replies(campaign_id: str, emails: list[str]) -> dict[str, dict]:
    """-> {email: {status, text, at}} for the people asked about."""
    by: dict[str, list[dict]] = {}
    offset = 0
    while True:
        rows = _get(f"/campaigns/{campaign_id}/statistics", offset=offset, limit=500).get("data") or []
        for s in rows:
            by.setdefault((s.get("lead_email") or "").lower(), []).append(s)
        if len(rows) < 500:
            break
        offset += 500
    out = {}
    for e in set(emails) & set(by):
        st = status(by[e])
        at = max((s.get("reply_time") or "" for s in by[e]), default="")[:10]
        out[e] = {"status": st, "at": at, "text": _reply_text(campaign_id, e) if st in ("positive", "replied", "negative") else ""}
    return out
