"""The provider interface every stage calls. One place to swap a vendor.

Stages import from here, never from a vendor module. The contact database is the user's choice
(`enrichment.database` in the config, see databases.py). To replace another vendor (Bing instead
of Serper, another verifier), write a module with the same functions and return shapes and point
these names at it. `demo.py` implements the whole interface offline, used when DEMO_MODE=1.

  search(query, num)                  -> [{title, link, snippet}]                      (Serper)
  fetch(url)                          -> html | None                                   (plain HTTP)
  llm_json(system, user)              -> dict                                          (any OpenAI-compatible API)
  databases.get(cfg)                  -> the chosen database: roster, reveal_by_id, reveal_by_name
  mx_hosts(domain)                    -> [host]                                        (DNS)
  verify(email, verifier)             -> {status, pass}                                (Kitt / MillionVerifier)
  add_leads(campaign_id, leads)       -> int                                           (SmartLead)
  email_replies(campaign_id, emails)  -> {email: {status, text, at}}                   (SmartLead)
  linkedin_replies(id, profile slugs) -> {slug: {status, text, at}}                    (Outflo)
  search_posts(keyword, page)         -> ([post], total)                               (LinkedIn posts, RapidAPI)
  linkedin_add_leads(id, leads, done) -> {added, skipped, failed}                      (Outflo)
"""
from __future__ import annotations

from ..common import demo_mode
from . import databases  # noqa: F401
from . import verify as _verify
from .outflo import add_leads as linkedin_add_leads  # noqa: F401
from .web import links, visible_text  # noqa: F401  (pure helpers, same in demo)

classify_esp = _verify.classify_esp
VERIFIER_KEYS = _verify.KEYS

if demo_mode():
    from .demo import (add_leads, email_replies, fetch, linkedin_replies, llm_json, mx_hosts, search,  # noqa: F401
                       search_posts, verify)
else:
    from .linkedin_posts import search as search_posts  # noqa: F401
    from .llm import llm_json  # noqa: F401
    from .outflo import replies as linkedin_replies  # noqa: F401
    from .serper import search  # noqa: F401
    from .smartlead import add_leads, replies as email_replies  # noqa: F401
    from .verify import mx_hosts, verify  # noqa: F401
    from .web import fetch  # noqa: F401
