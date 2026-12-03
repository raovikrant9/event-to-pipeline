"""60 · Contacts: a work email for each person, verified, then the quality gate.

For each person from stage 50, cheapest checks first, so money is only spent on people who
can still pass:

1. **Suppression** (free): domain or email in `contacts.suppress` / `contacts.suppress_file`
   -> `hold_suppressed`. Put customers, open deals, competitors and opt-outs there.
2. **Email**: the one the exhibitor listed on the portal if any (free); else Prospeo by
   person id (roster people) or by name + website (booth staff). 1 credit, only when found.
   None -> `hold_no_email`.
3. **Quality gate** (free, etp/gate.py): low-confidence website match, role mailbox (info@...),
   person name = company name -> `hold_gate` with the reason.
4. **MX** (free): no mail server -> `hold_no_mx`; the inbox provider is saved as `esp`.
5. **Verifiers** in `contacts.verifiers` (default: kitt), all must pass, stop at the first
   failure -> `hold_unverified`.

Survivors are `send`. Stops unless --spend.
"""
from __future__ import annotations

import csv
from pathlib import Path

from etp.common import ROOT, load, need, root_domain, say
from etp.gate import problem
from etp.providers import VERIFIER_KEYS, classify_esp, mx_hosts, reveal_by_id, reveal_by_name, verify
from etp.runner import record_spend, run_pool, spend_ok


def suppression(cfg: dict) -> set:
    c = cfg.get("contacts") or {}
    vals = [str(v) for v in c.get("suppress") or []]
    f = c.get("suppress_file")
    if f:
        p = Path(f) if Path(f).is_absolute() else ROOT / f
        with p.open(newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                vals += [v for k, v in row.items() if (k or "").lower() in ("email", "domain", "website") and v]
    out = set()
    for v in vals:
        v = v.strip().lower()
        out.add(v if "@" in v else (root_domain(v) or v))
    return out


def check(person: dict, domain: str, url_conf: str, blocked: set, verifiers: list[str]) -> dict:
    out = {"spend": {}}
    if domain in blocked:
        return {**out, "status": "hold_suppressed"}
    email, source = (person.get("email") or "").lower() or None, "portal"
    if not email:
        source = "prospeo"
        rv = reveal_by_id(person["provider_id"]) if person.get("provider_id") else \
            reveal_by_name(person.get("first_name") or "", person.get("last_name") or "", domain)
        email = rv.get("email")
        if email:
            out["spend"]["prospeo"] = 1
            if rv.get("linkedin_url") and not person.get("linkedin_url"):
                out["linkedin_url"] = rv["linkedin_url"]
    out.update(email=email, email_source=source if email else None)
    if not email:
        return {**out, "status": "hold_no_email"}
    if email in blocked or root_domain(email) in blocked:
        return {**out, "status": "hold_suppressed"}
    why = problem({**person, "email": email, "email_source": source}, url_conf)
    if why:
        return {**out, "status": "hold_gate", "hold_reason": why}
    mx = mx_hosts(email.split("@")[-1])
    out["esp"] = classify_esp(mx)
    if not mx:
        return {**out, "status": "hold_no_mx"}
    checks = {}
    for v in verifiers:
        r = verify(email, v)
        out["spend"][v] = out["spend"].get(v, 0) + 1
        checks[v] = r.get("status")
        if not r.get("pass"):
            return {**out, "verification": checks, "status": "hold_unverified"}
    out["verification"] = checks
    return {**out, "status": "send"}


def run(ctx, opts) -> None:
    cfg, slug = ctx["cfg"], ctx["slug"]
    ppl, res, done = load(slug, "people"), load(slug, "resolve"), load(slug, "contacts")
    if opts.get("force"):
        done = {}
    verifiers = (cfg.get("contacts") or {}).get("verifiers") or ["kitt"]
    todo = [{"key": p["id"], "ex": k, "p": p} for k, v in ppl.items() for p in v.get("people") or []
            if p["id"] not in done]
    if opts.get("limit"):
        todo = todo[: opts["limit"]]
    need_reveal = sum(1 for t in todo if not t["p"].get("email"))
    say(f"60 contacts: {len(todo)} people ({len(todo) - need_reveal} with an email from the portal)")
    if not todo:
        say("60 done. Next: python run.py export")
        return
    if not spend_ok(opts, f"up to {need_reveal} Prospeo credits (only when an email is found) + up to "
                          f"{len(todo)} checks each with {' and '.join(verifiers)}", "s60_contacts"):
        return
    need("PROSPEO_API_KEY", *[VERIFIER_KEYS[v] for v in verifiers])
    blocked = suppression(cfg)
    done = run_pool(todo, lambda t: check(t["p"], res[t["ex"]]["domain"], res[t["ex"]].get("confidence"),
                                          blocked, verifiers), done, slug, "contacts", workers=4)
    totals, status = {}, {}
    for t in todo:
        r = done.get(t["key"]) or {}
        for prov, n in (r.get("spend") or {}).items():
            totals[prov] = totals.get(prov, 0) + n
        s = r.get("status", "error")
        status[s] = status.get(s, 0) + 1
    for prov, n in totals.items():
        record_spend(slug, "s60_contacts", prov, n)
    order = ["send", "hold_unverified", "hold_no_email", "hold_no_mx", "hold_gate", "hold_suppressed", "error"]
    say("60 done: " + ", ".join(f"{s} {status[s]}" for s in order if s in status) + ". Next: python run.py export")
