"""SmartLead (https://smartlead.ai): add leads to an existing campaign. Optional."""
from __future__ import annotations

import requests

from ..common import env, need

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
