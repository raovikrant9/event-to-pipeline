"""Outflo (https://outflo.io): add leads to an existing LinkedIn campaign, and read the answers. Optional.

Uses Outflo's MCP endpoint. Each lead carries two custom variables. The campaign's steps must use
them as {connectionRequestMessage} and {followUpMessage} (single braces) or messages go out blank.
Nothing here launches a campaign.
"""
from __future__ import annotations

import json

import requests

from ..common import env, need

URL = "https://mcp.outflo.io/mcp"


class _Client:
    def __init__(self):
        need("OUTFLO_API_KEY")
        self.sid = None
        r = self._call("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                      "clientInfo": {"name": "event-to-pipeline", "version": "1"}})
        self.sid = r.headers.get("mcp-session-id")
        self._call("notifications/initialized", {})

    def _call(self, method: str, params: dict):
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "Authorization": f"Bearer {env('OUTFLO_API_KEY')}"}
        if self.sid:
            h["mcp-session-id"] = self.sid
        r = requests.post(URL, headers=h, timeout=40,
                          json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        r.raise_for_status()
        return r

    def _json(self, r) -> dict:
        data = [ln[5:] for ln in r.text.splitlines() if ln.startswith("data:")]  # it may answer as an event stream
        return json.loads(data[-1]) if data else r.json()

    def tool(self, name: str, args: dict) -> tuple[bool, str]:
        """-> (failed, text)"""
        d = self._json(self._call("tools/call", {"name": name, "arguments": args})) or {}
        res = d.get("result") or {}
        try:
            text = res["content"][0]["text"]
        except (KeyError, IndexError, TypeError):
            return True, json.dumps(d)[:300]
        return bool(res.get("isError")), text


def slug(url: str | None) -> str:
    """'https://www.linkedin.com/in/Pat-Doe/?x=1' -> 'pat-doe'"""
    return (url or "").split("?")[0].rstrip("/").split("/in/")[-1].lower()


def _campaign_leads(c: _Client, campaign_id: str) -> list[dict]:
    """Every lead in the campaign. They come in pages of 50, so follow the cursor to the end."""
    out, cursor = [], None
    while True:
        err, text = c.tool("outflo_get_campaign_leads", {"campaignId": campaign_id, "limit": 50,
                                                         **({"cursor": cursor} if cursor else {})})
        try:
            if err:
                raise ValueError(text)
            d = json.loads(text)
            out += d.get("items") or []
        except (ValueError, AttributeError) as e:
            raise SystemExit(f"Couldn't read Outflo campaign {campaign_id}. Check the id is the full UUID from the "
                             f"campaign's edit URL.\n{str(e)[:200]}")
        if not d.get("nextCursor") or d["nextCursor"] == cursor:
            return out
        cursor = d["nextCursor"]


def add_leads(campaign_id: str, leads: list[dict], on_done=lambda lead: None) -> dict:
    """leads = [{linkedin_url, first_name, last_name, company, title, note, followup}]
    Calls on_done(lead) as each lead is in the campaign, so a crash never causes a second push.
    -> {added, skipped (already there), failed: [(url, error)]}"""
    c = _Client()
    there = {slug(x.get("linkedinUrl")) for x in _campaign_leads(c, campaign_id)}
    out = {"added": 0, "skipped": 0, "failed": []}
    for x in leads:
        if slug(x["linkedin_url"]) in there:
            out["skipped"] += 1
            on_done(x)
            continue
        try:
            err, text = c.tool("outflo_add_lead_to_campaign", {"campaignId": campaign_id, "lead": {
                "linkedinUrl": x["linkedin_url"], "firstName": x["first_name"], "lastName": x.get("last_name") or ".",
                "company": x["company"], "title": x.get("title") or ".",
                "connectionRequestMessage": x["note"], "followUpMessage": x.get("followup") or ""}})
        except (requests.RequestException, ValueError) as e:
            err, text = True, str(e)
        if err:
            out["failed"].append((x["linkedin_url"], text[:150]))
        else:
            out["added"] += 1
            on_done(x)
    return out


def _find(d, key: str) -> list[dict]:
    """The first list of objects having `key`, wherever the answer nests it."""
    if isinstance(d, list):
        if d and isinstance(d[0], dict) and key in d[0]:
            return d
        kids = d
    else:
        kids = list(d.values()) if isinstance(d, dict) else []
    return next((r for k in kids if (r := _find(k, key))), [])


def replies(campaign_id: str, profiles: list[str]) -> dict[str, dict]:
    """-> {profile slug: {status: replied | accepted | sent, text, at}}. Leads not sent yet are left out."""
    c = _Client()
    out, names = {}, {}
    for x in _campaign_leads(c, campaign_id):
        s = slug(x.get("linkedinUrl"))
        status = ("replied" if x.get("Reply Status") == "Replied" else
                  {"Connected": "accepted", "Request Sent": "sent"}.get(x.get("Connection Status")))
        if s in profiles and status:
            out[s] = {"status": status, "text": "", "at": (x.get("Last Action At") or "")[:10]}
            if status == "replied":
                names.setdefault(f"{x.get('firstName')} {x.get('lastName')}".lower(), []).append(s)
    if not names:
        return out
    # Conversations don't carry the profile URL we pushed, so match on name, unless two repliers share one.
    page = 1
    while True:
        err, text = c.tool("outflo_list_conversations", {"campaignIds": [campaign_id], "showResponses": True,
                                                         "page": page, "pageSize": 100})
        try:
            convos = [] if err else _find(json.loads(text), "attendee")
        except ValueError:
            convos = []
        for v in convos:
            a = v.get("attendee") or {}
            who = names.get(f"{a.get('firstName')} {a.get('lastName')}".lower()) or []
            if len(who) != 1:
                continue
            msg = v.get("lastMessage") or {}
            if msg.get("senderUrn") != a.get("urn"):  # we wrote last: look further back for theirs
                err, text = c.tool("outflo_get_conversation_messages", {"outfloConversationId": v.get("id")})
                try:
                    theirs = [m for m in _find(json.loads(text), "senderUrn") if m.get("senderUrn") == a.get("urn")]
                except ValueError:
                    theirs = []
                msg = max(theirs, key=lambda m: m.get("sentAt") or "", default={})
            if msg.get("text"):
                out[who[0]].update(text=msg["text"].strip(), at=(msg.get("sentAt") or "")[:10])
        if len(convos) < 100:
            return out
        page += 1
