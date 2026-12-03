"""Shared helpers: settings (.env), paths, JSON state files, small text utilities.

Keys come from ONE place: `.env` in the repo root (copy `.env.example`). Real environment
variables win over `.env`, so cron / Docker / CI can inject them.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

if sys.version_info < (3, 9):
    raise SystemExit("Python 3.9+ required.")


def _load_dotenv() -> None:
    f = ROOT / ".env"
    if not f.exists():
        return
    for line in f.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


_load_dotenv()


def env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name, "").strip()
    return v or default


def demo_mode() -> bool:
    return (env("DEMO_MODE") or "").lower() in ("1", "true", "yes")


def need(*names: str) -> None:
    """Exit with a clear message if a required key is missing (never in demo mode)."""
    if demo_mode():
        return
    missing = [n for n in names if not env(n)]
    if missing:
        raise SystemExit(f"Missing keys: {', '.join(missing)}\n"
                         f"Add them to {ROOT / '.env'} (see .env.example and the README 'API keys').")


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def say(msg: str = "") -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ state files ----
# Each stage writes one JSON file per event: data/<slug>/<stage>.json, keyed by company key.
# Re-running a stage only processes keys that aren't there yet, so a crash never loses work.

def state_dir(slug: str) -> Path:
    d = ROOT / "data" / slug
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(slug: str, name: str, default=None):
    p = state_dir(slug) / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else ({} if default is None else default)


def save(slug: str, name: str, data) -> None:
    p = state_dir(slug) / f"{name}.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True))
    tmp.replace(p)


# ------------------------------------------------------------------ text ----
LEGAL = {"inc", "llc", "ltd", "co", "corp", "corporation", "company", "incorporated", "limited", "lp",
         "llp", "plc", "gmbh", "sa", "nv", "bv", "ag", "the"}


def company_key(name: str) -> str:
    """'The Acme Co., Inc.' -> 'acme'. Used to dedupe exhibitors and to match booth staff."""
    n = re.sub(r"\(.*?\)", " ", (name or "").lower())
    toks = [t for t in re.sub(r"[^a-z0-9]+", " ", n).split() if t not in LEGAL]
    return "".join(toks)


_SLD = {"co.uk", "org.uk", "ac.uk", "com.au", "net.au", "co.nz", "co.in", "co.jp", "com.br", "com.mx",
        "co.za", "com.sg", "co.kr"}
FREE_MAIL = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "aol.com", "icloud.com", "live.com",
             "msn.com", "comcast.net", "me.com", "protonmail.com"}


def root_domain(value: str | None) -> str | None:
    """'https://www.shop.acme.com/x' -> 'acme.com'; 'jane@sales.acme.com' -> 'acme.com'."""
    if not value:
        return None
    v = value.strip().lower().split("@")[-1]
    host = re.sub(r"^[a-z]+://", "", v).split("/")[0].split("?")[0].split(":")[0].strip(".")
    if "." not in host or " " in host:
        return None
    labels = host.split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in _SLD:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])
