"""Load and check the event config (config/event.yaml by default, or $EVENT_CONFIG).

One file per event: where the exhibitor list comes from, who you sell to (the ICP the fit
judge uses), which people to look for, and how strict email verification is. Every field is
documented in docs/CONFIG.md; two worked examples live in config/examples/.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from .common import ROOT, env
from .providers.databases import DATABASES

DEFAULT = ROOT / "config" / "event.yaml"
FIT_LEVELS = ["high", "medium", "low"]
SOURCES = ("csv", "expocad", "mapyourshow")
VERIFIERS = ("kitt", "millionverifier")
POST_SOURCES = ("rapidapi", "csv")
LINKEDIN_FIELDS = ("first_name", "company", "title", "booth", "what_they_sell", "event")


def path_for(arg: str | None = None) -> Path:
    p = Path(arg or env("EVENT_CONFIG") or DEFAULT)
    return p if p.is_absolute() else ROOT / p


def load(arg: str | None = None) -> dict:
    p = path_for(arg)
    if not p.exists():
        raise SystemExit(f"No config at {p}.\nStart from an example: python run.py init "
                         "--from config/examples/industrial-equipment-show.yaml")
    cfg = yaml.safe_load(p.read_text()) or {}
    errors = check(cfg)
    if errors:
        raise SystemExit(f"{p} has problems:\n  - " + "\n  - ".join(errors))
    cfg["_path"] = str(p)
    return cfg


def check(cfg: dict) -> list[str]:
    errs = []
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", str(cfg.get("slug") or "")):
        errs.append("`slug` is required: lower-case letters, digits and dashes (it names data/<slug>/)")
    ev = cfg.get("event") or {}
    if not ev.get("name") or not ev.get("industry"):
        errs.append("`event` needs `name` and `industry` (what the event is about, in words)")
    src = cfg.get("source") or {}
    if src.get("type") not in SOURCES:
        errs.append(f"`source.type` must be one of {', '.join(SOURCES)}")
    elif src["type"] in ("csv", "mapyourshow") and not src.get("path"):
        errs.append(f"`source.path` is required for source.type {src['type']}")
    elif src["type"] == "expocad" and not src.get("url"):
        errs.append("`source.url` (the ExpoCAD floorplan URL) is required for source.type expocad")
    icp = cfg.get("icp") or {}
    if not icp.get("product"):
        errs.append("`icp.product` is required: one paragraph on what you sell and to whom")
    if (icp.get("min_fit") or "medium") not in FIT_LEVELS:
        errs.append(f"`icp.min_fit` must be one of {', '.join(FIT_LEVELS)}")
    people = cfg.get("people") or {}
    personas = people.get("personas") or []
    if not personas:
        errs.append("`people.personas` needs at least one persona (name + match patterns)")
    for i, p in enumerate(personas):
        if not isinstance(p, dict) or not p.get("name") or not p.get("match"):
            errs.append(f"people.personas[{i}] needs `name` and `match`")
            continue
        for pat in (p.get("match") or []) + (p.get("exclude") or []):
            try:
                re.compile(pat)
            except re.error as e:
                errs.append(f"people.personas.{p['name']}: bad pattern {pat!r} ({e})")
    for pat in people.get("exclude") or []:
        try:
            re.compile(pat)
        except re.error as e:
            errs.append(f"people.exclude: bad pattern {pat!r} ({e})")
    bad = [v for v in (cfg.get("contacts") or {}).get("verifiers") or [] if v not in VERIFIERS]
    if bad:
        errs.append(f"contacts.verifiers: unknown {bad} (known: {', '.join(VERIFIERS)})")
    enr = cfg.get("enrichment") or {}
    if enr.get("database") and enr["database"] not in DATABASES:
        errs.append(f"enrichment.database: unknown {enr['database']!r} (known: {', '.join(DATABASES)})")
    if enr.get("database") == "csv" and not enr.get("file"):
        errs.append("`enrichment.file` (your people export) is required for enrichment.database csv")
    li = cfg.get("linkedin")
    if li:
        if not li.get("note"):
            errs.append("`linkedin.note` (the connection request text) is required when `linkedin` is set")
        for k in ("note", "followup", "note_attending", "followup_attending"):
            bad = [f for f in re.findall(r"\{([^}]*)\}", li.get(k) or "") if f not in LINKEDIN_FIELDS]
            if bad:
                errs.append(f"linkedin.{k}: unknown fields {bad} (known: {', '.join(LINKEDIN_FIELDS)})")
    at = cfg.get("attendance")
    if at:
        if at.get("source") not in POST_SOURCES:
            errs.append(f"`attendance.source` must be one of {', '.join(POST_SOURCES)}")
        elif at["source"] == "csv" and not at.get("file"):
            errs.append("`attendance.file` (your posts) is required for attendance.source csv")
        kws = at.get("keywords")
        if not isinstance(kws, list) or not any(re.sub(r"\b20\d\d\b|\W", "", str(k)) for k in kws):
            errs.append("`attendance.keywords` needs a list with at least one name people use for the event")
    dk = cfg.get("docket") or {}
    for i, z in enumerate(dk.get("zones") or []):
        if not isinstance(z, dict) or not z.get("name"):
            errs.append(f"docket.zones[{i}] needs a `name` (and `from`/`to` booth numbers or a `prefix`)")
    for i, x in enumerate(dk.get("events") or []):
        if not isinstance(x, dict) or not x.get("title"):
            errs.append(f"docket.events[{i}] needs a `title`")
    return errs
