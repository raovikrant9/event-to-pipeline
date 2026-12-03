"""A free check on each contact, run before paying to verify the email.

A verified address can still be the wrong person entirely. Three cases this catches:

- **Low-confidence website match.** Stage 20 guesses a website from a company name. When it
  guesses wrong, everything after it (fit, people, emails) is about a different company, and
  the email would tell a stranger you saw them at the event. Wrong matches cluster in the
  low-confidence bucket, so the whole bucket is held for a human look.
- **Role mailboxes** (info@, sales@...): the greeting would read "Hi Sales,".
- **Person name = company name**: a shared inbox dressed up as a person.
"""
from __future__ import annotations

import difflib
import re

from .common import company_key

ROLE = re.compile(r"^(info|sales|contact|admin|office|hello|support|mail|team|service|inquiries|enquiries|"
                  r"marketing|help|orders|events|booth)@", re.I)


def problem(contact: dict, url_confidence: str | None) -> str | None:
    """-> the reason to hold this contact, or None if it may be sent."""
    if url_confidence == "low" and contact.get("email_source") != "portal":
        return "low-confidence website match"
    if ROLE.match(contact.get("email") or ""):
        return "role mailbox"
    if difflib.SequenceMatcher(None, company_key(contact.get("name")), company_key(contact.get("company"))).ratio() > 0.8:
        return "person name is the company name"
    if len((contact.get("first_name") or "").strip()) < 2:
        return "no usable first name"
    return None
