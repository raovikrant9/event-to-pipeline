# event-to-pipeline: notes for Claude Code

Exhibitor list → website → ICP fit → people → verified, sendable contacts. Read README.md first.
`python run.py demo` runs the whole pipeline offline on an invented event: use it to show someone the flow.

## How to operate

- Everything goes through `python run.py ...` (`python run.py -h`). Don't edit `data/` by hand.
- New event: `python run.py detect <event url>` first, then `init --from config/examples/...`, then fill in
  `source:`, `event:` and `icp:` with the user. The ICP brief is theirs to approve.
- **Ask which contact database the user has access to** (`python run.py database` lists the choices) and set
  it with `python run.py database <name>`. Don't assume one or pick by which key happens to be in `.env`.
  If theirs isn't listed, use `csv` with an export from it.
- **Spending:** stages 20, 40, 45, 50 and 60 stop and print the cost unless `--spend` is passed. Ask the
  user before adding `--spend`. Always run 20 → 30 → 40 on `--limit 10` first and show the verdicts
  (`export`, then `fit` + `fit_reason`) before spending on the whole floor.
- If fit verdicts are wrong, change `icp:` and re-run `s40_fit --spend --force`; don't hand-edit verdicts.
- **Never** run `push --confirm` or `linkedin --confirm` without the user's explicit go for that campaign. Never treat a
  `hold_*` contact as sendable by email. Show the `linkedin` dry run (messages and who was left out) first.
- Portal extraction (MapYourShow snippet) only on portals the user is legitimately logged into.

## Conventions

- Keys only from `.env` (see `.env.example`); never print or commit them.
- One stage = one file in `stages/`, `run(ctx, opts)`, documented at the top; state in `data/<slug>/<stage>.json`.
- Stages call vendors only through `etp/providers/__init__.py`; `demo.py` implements the same interface.
- `data/`, `exports/` and `config/*.yaml` (outside examples/) hold real data and are git-ignored.
- Tests: `python -m unittest discover tests`.
