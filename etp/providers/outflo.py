"""Outflo (https://outflo.io): add leads to an existing LinkedIn campaign. Optional.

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

    def tool(self, name: str, args: dict) -> tuple[bool, str]:
        """-> (failed, text)"""
        d = self._call("tools/call", {"name": name, "arguments": args}).json() or {}
        res = d.get("result") or {}
        try:
            text = res["content"][0]["text"]
        except (KeyError, IndexError, TypeError):
            return True, json.dumps(d)[:300]
        return bool(res.get("isError")), text


def slug(url: str | None) -> str:
    """'https://www.linkedin.com/in/Pat-Doe/?x=1' -> 'pat-doe'"""
    return (url or "").split("?")[0].rstrip("/").split("/in/")[-1].lower()


def add_leads(campaign_id: str, leads: list[dict], on_done=lambda lead: None) -> dict:
    """leads = [{linkedin_url, first_name, last_name, company, title, note, followup}]
    Calls on_done(lead) as each lead is in the campaign, so a crash never causes a second push.
    -> {added, skipped (already there), failed: [(url, error)]}"""
    c = _Client()
    err, text = c.tool("outflo_get_campaign_leads", {"campaignId": campaign_id})
    try:
        if err:
            raise ValueError(text)
        there = {slug(x.get("linkedinUrl")) for x in json.loads(text).get("items") or []}
    except (ValueError, AttributeError) as e:
        raise SystemExit(f"Couldn't read Outflo campaign {campaign_id}, so nothing was added. Check the id is the "
                         f"full UUID from the campaign's edit URL.\n{str(e)[:200]}")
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
