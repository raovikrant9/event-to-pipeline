"""Which contact database to use. The user picks: `enrichment.database` in the event config.

Every database offers the same four things, so stages 50 and 60 don't know which one they're using:

  roster(domain, page)                -> ([person], total_pages, credits_used)
       person = {provider_id, first_name, last_name, name, title, linkedin_url} and, when the
       database returns emails with the roster, {email, email_source}
  reveal_by_id(provider_id)           -> {email, status, linkedin_url?, first_name?, last_name?, credits?}
  reveal_by_name(first, last, domain) -> same. `credits` defaults to 1 when an email is found, else 0
  LABEL, KEY, PAGE_SIZE, ROSTER_COST, COST_NOTE

To add one, write a module with those names and add it to DATABASES.
"""
from __future__ import annotations

import importlib
import re
from pathlib import Path

from ..common import demo_mode

DATABASES = {  # name: what to tell the user when asking
    "prospeo": "Prospeo: 1 credit per 25 people, 1 per email found",
    "apollo": "Apollo: free people search, 1 credit per person enriched",
    "hunter": "Hunter: emails included with the roster, fewer people per company",
    "pdl": "People Data Labs: 1 credit per person, emails included",
    "csv": "Something else (ZoomInfo, Cognism, Clay, Lusha, a CRM...): use a CSV export from it",
}


def menu() -> str:
    return "\n".join(f"  {k:8} {v}" for k, v in DATABASES.items())


def get(cfg: dict):
    """The chosen database. Stops with the list of choices when none is set: never guess."""
    if demo_mode():
        from . import demo
        return demo
    e = cfg.get("enrichment") or {}
    name = e.get("database")
    if not name:
        raise SystemExit("Which contact database do you have access to?\n" + menu()
                         + "\nSet it with: python run.py database <name>")
    if name == "csv":
        from .people_csv import PeopleCSV
        return PeopleCSV(e["file"])
    return importlib.import_module(f".{name}", __package__)


def name_of(cfg: dict) -> str:
    return "demo" if demo_mode() else (cfg.get("enrichment") or {}).get("database") or ""


def ask() -> tuple[str, str | None]:
    """Ask in the terminal. -> (database, csv file or None)"""
    print("Which contact database do you have access to?\n" + menu())
    while True:
        name = input("database> ").strip().lower()
        if name in DATABASES:
            break
        print(f"Please type one of: {', '.join(DATABASES)}")
    return name, (input("path to the CSV> ").strip() or None) if name == "csv" else None


def write(path: Path, name: str, file: str | None = None) -> None:
    """Set `enrichment.database` (and `file`) in the YAML as text, so the comments survive."""
    lines = path.read_text().splitlines()
    start = next((i for i, ln in enumerate(lines) if re.match(r"enrichment:", ln)), None)
    if start is None:
        lines += ["", "enrichment:"]
        start = len(lines) - 1
    lines[start] = "enrichment:"
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"[A-Za-z_]", lines[i])), len(lines))
    block = [ln for ln in lines[start + 1:end] if not re.match(r"\s+(database|file):", ln)]
    new = [f"  database: {name}"]
    if file:
        new.append("  file: '" + file.replace("'", "''") + "'")
    path.write_text("\n".join(lines[: start + 1] + new + block + lines[end:]) + "\n")
