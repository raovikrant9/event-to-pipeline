"""The provider interface every stage calls. One place to swap a vendor.

Stages import from here, never from a vendor module. To replace a vendor (Apollo instead of
Prospeo, Bing instead of Serper, another verifier), write a module with the same functions
and return shapes and point these names at it. `demo.py` implements the whole interface
offline and is used when DEMO_MODE=1.

  search(query, num)                  -> [{title, link, snippet}]                      (Serper)
  fetch(url)                          -> html | None                                   (plain HTTP)
  llm_json(system, user)              -> dict                                          (any OpenAI-compatible API)
  roster(domain, page)                -> ([{provider_id, first_name, last_name, name, title, linkedin_url}], pages)
  reveal_by_id(provider_id)           -> {email, status, linkedin_url}                 (Prospeo)
  reveal_by_name(first, last, domain) -> {email, status, linkedin_url}                 (Prospeo)
  mx_hosts(domain)                    -> [host]                                        (DNS)
  verify(email, verifier)             -> {status, pass}                                (Kitt / MillionVerifier)
  add_leads(campaign_id, leads)       -> int                                           (SmartLead)
"""
from __future__ import annotations

from ..common import demo_mode
from . import verify as _verify
from .web import links, visible_text  # noqa: F401  (pure helpers, same in demo)

classify_esp = _verify.classify_esp
VERIFIER_KEYS = _verify.KEYS

if demo_mode():
    from .demo import (add_leads, fetch, llm_json, mx_hosts, reveal_by_id, reveal_by_name,  # noqa: F401
                       roster, search, verify)
else:
    from .llm import llm_json  # noqa: F401
    from .prospeo import reveal_by_id, reveal_by_name, roster  # noqa: F401
    from .serper import search  # noqa: F401
    from .smartlead import add_leads  # noqa: F401
    from .verify import mx_hosts, verify  # noqa: F401
    from .web import fetch  # noqa: F401
