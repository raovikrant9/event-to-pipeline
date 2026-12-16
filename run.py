#!/usr/bin/env python3
"""event-to-pipeline: one command to drive the pipeline. `python run.py -h` for help.

  python run.py demo                                   # whole pipeline offline on an invented event, no keys
  python run.py detect https://<event site>            # can we get this event's exhibitor list? (free)
  python run.py init --from config/examples/<x>.yaml   # create config/event.yaml, asks which contact database you have
  python run.py database [<name> [<csv file>]]         # show the choices / change it
  python run.py stage s15_attendance --spend [--force] # people posting on LinkedIn that they're going (optional)
  python run.py all                                    # stages 10 -> 60, stops before anything paid
  python run.py all --spend                            # ... and runs the paid parts
  python run.py stage s40_fit --spend --limit 10       # one stage
  python run.py status                                 # where the event is, spend per stage
  python run.py export [--min-fit high]                # exhibitors, contacts and sequencer CSVs
  python run.py push --campaign <id> [--confirm]       # sendable contacts -> SmartLead (dry run first)
  python run.py linkedin --campaign <uuid> [--confirm] # people without a usable email -> Outflo (dry run first)
  python run.py replies                                # read answers back from SmartLead and Outflo
  python run.py docket                                 # one HTML page to work the floor from

Options that apply everywhere: --config <path> (default config/event.yaml, or $EVENT_CONFIG).
"""
from __future__ import annotations

import argparse
import importlib
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if len(sys.argv) > 1 and sys.argv[1] == "demo":  # must be set before providers are imported
    os.environ["DEMO_MODE"] = "1"

from etp import config as config_mod  # noqa: E402
from etp.common import demo_mode, load, say, state_dir  # noqa: E402
from etp.providers import databases  # noqa: E402

PIPELINE = ["s10_exhibitors", "s15_attendance", "s20_resolve", "s30_research", "s40_fit", "s45_recheck", "s50_people",
            "s60_contacts"]
STAGES = PIPELINE + ["s90_export", "s95_push", "s96_outflo_push", "s97_replies", "s98_docket"]
DEMO_CONFIG = ROOT / "config" / "examples" / "industrial-equipment-show.yaml"


def context(cfg_path: str | None) -> dict:
    cfg = config_mod.load(cfg_path)
    return {"cfg": cfg, "slug": ("demo-" if demo_mode() else "") + cfg["slug"]}


def stage(name: str, ctx: dict, opts: dict) -> None:
    importlib.import_module(f"stages.{name}").run(ctx, opts)


def cmd_status(ctx: dict) -> None:
    slug = ctx["slug"]
    ex, res, fit, ppl, ct = (load(slug, n) for n in ("exhibitors", "resolve", "fit", "people", "contacts"))
    say(f"event: {ctx['cfg']['event']['name']}   data: data/{slug}/")
    say(f"exhibitors {len(ex)} | websites {sum(1 for r in res.values() if r.get('url'))} | judged {len(fit)}")
    if fit:
        c: dict = {}
        for f in fit.values():
            c[f.get("fit", "error")] = c.get(f.get("fit", "error"), 0) + 1
        say("   fit: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    n_people = sum(len(v.get("people") or []) for v in ppl.values())
    if n_people:
        say(f"people picked: {n_people} at {sum(1 for v in ppl.values() if v.get('people'))} exhibitors")
    if ct:
        s: dict = {}
        for r in ct.values():
            s[r.get("status", "error")] = s.get(r.get("status", "error"), 0) + 1
        say("   emails: " + ", ".join(f"{k} {v}" for k, v in sorted(s.items(), key=lambda kv: -kv[1])))
    led = load(slug, "spend")
    say("spend so far:" if led else "spend so far: nothing")
    for st, provs in sorted(led.items()):
        say(f"   {st:14} " + ", ".join(f"{p} {n:g}" for p, n in provs.items()))


def cmd_database(cfg_path: str | None, args: list[str]) -> None:
    """Set the contact database: from the arguments, or by asking if someone is at the terminal."""
    path = config_mod.path_for(cfg_path)
    if not path.exists():
        raise SystemExit(f"No config at {path}. Run: python run.py init")
    if args:
        name, file = args[0], (args[1] if len(args) > 1 else None)
    elif sys.stdin.isatty():
        name, file = databases.ask()
    else:
        return say("Which contact database do you have access to?\n" + databases.menu()
                   + "\nSet it with: python run.py database <name>")
    if name not in databases.DATABASES:
        raise SystemExit(f"Unknown database {name!r}. Choices:\n" + databases.menu())
    if name == "csv" and not file:
        raise SystemExit("Give the file too: python run.py database csv <people.csv>")
    databases.write(path, name, file)
    key = None if name == "csv" else importlib.import_module(f"etp.providers.{name}").KEY
    say(f"contact database: {name}" + (f". Put {key} in .env" if key else f" ({file})"))


def cmd_demo() -> None:
    say("DEMO MODE: an invented event, invented companies on .test domains and invented people.\n"
        "No keys, no network, nothing spent.\n")
    ctx = context(str(DEMO_CONFIG))
    shutil.rmtree(state_dir(ctx["slug"]), ignore_errors=True)
    for s in PIPELINE:
        say("")
        stage(s, ctx, {"spend": True})
    say("")
    for s in ("s90_export", "s97_replies", "s98_docket"):
        stage(s, ctx, {})
    say("\nDEMO DONE. Open exports/demo-*_docket.html in a browser: that's what you take to the show.\nThen open exports/demo-*_exhibitors.csv (read fit + fit_reason) and *_contacts.csv\n"
        "(read status + hold_reason). Then: python run.py init --from config/examples/industrial-equipment-show.yaml")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["demo", "detect", "init", "all", "stage", "status", "export", "push", "linkedin",
                                        "replies", "docket", "database"])
    ap.add_argument("targets", nargs="*", help="stage name | event url | database name")
    ap.add_argument("--config", help="event config (default config/event.yaml or $EVENT_CONFIG)")
    ap.add_argument("--from", dest="src", help="init: example config to copy")
    ap.add_argument("--spend", action="store_true", help="run the paid parts (otherwise stop and show the cost)")
    ap.add_argument("--force", action="store_true", help="redo work that is already done")
    ap.add_argument("--limit", type=int, help="only process the first N items in a stage")
    ap.add_argument("--min-fit", dest="min_fit", choices=["high", "medium", "low"], help="export: lowest fit to include")
    ap.add_argument("--campaign", help="push: SmartLead campaign id, linkedin: Outflo campaign uuid")
    ap.add_argument("--confirm", action="store_true", help="push, linkedin: actually upload (otherwise a dry run)")
    ap.add_argument("--attendees", action="store_true", help="push: people going whose company isn't exhibiting")
    a = ap.parse_args()
    opts = {k: v for k, v in vars(a).items() if k not in ("command", "targets", "config", "src")}

    if a.command == "demo":
        return cmd_demo()
    if a.command == "detect":
        if len(a.targets) != 1:
            ap.error("usage: run.py detect <event url>")
        from etp.extractors.detect import report
        for line in report(a.targets[0]):
            say(line)
        return
    if a.command == "init":
        dest = config_mod.path_for(a.config)
        if dest.exists():
            return say(f"config exists: {dest.relative_to(ROOT)} (kept)")
        src = Path(a.src) if a.src else DEMO_CONFIG
        src = src if src.is_absolute() else ROOT / src
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dest)
        say(f"created {dest.relative_to(ROOT)} from {src.relative_to(ROOT)}. Edit `source:` and `icp:`, "
            "then: python run.py all\n")
        return cmd_database(a.config, [])
    if a.command == "database":
        return cmd_database(a.config, a.targets)
    ctx = context(a.config)
    if a.command == "all":
        for s in PIPELINE:
            say("")
            stage(s, ctx, opts)
    elif a.command == "stage":
        if len(a.targets) != 1 or a.targets[0] not in STAGES:
            ap.error(f"usage: run.py stage <name>. Stages: {', '.join(STAGES)}")
        stage(a.targets[0], ctx, opts)
    elif a.command == "status":
        cmd_status(ctx)
    elif a.command == "export":
        stage("s90_export", ctx, opts)
    elif a.command == "push":
        stage("s95_push", ctx, opts)
    elif a.command == "linkedin":
        stage("s96_outflo_push", ctx, opts)
    elif a.command == "replies":
        stage("s97_replies", ctx, opts)
    elif a.command == "docket":
        stage("s98_docket", ctx, opts)


if __name__ == "__main__":
    main()
