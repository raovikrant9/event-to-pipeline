"""Small helpers every stage uses: the spend gate, the spend ledger, a thread pool with checkpoints."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from .common import load, save, say


def spend_ok(opts: dict, estimate: str, stage: str) -> bool:
    """Print the cost estimate; True only if --spend was passed."""
    say(f"   cost: {estimate}")
    if opts.get("spend"):
        return True
    say(f"STOPPED before spending. Continue with: python run.py stage {stage} --spend"
        + ("" if opts.get("limit") else "  (add --limit 10 for a first test)"))
    return False


def record_spend(slug: str, stage: str, provider: str, units: float) -> None:
    if not units:
        return
    led = load(slug, "spend")
    led.setdefault(stage, {}).setdefault(provider, 0)
    led[stage][provider] += units
    save(slug, "spend", led)


def run_pool(items: list, fn, store: dict, slug: str, name: str, workers: int = 6, key=lambda i: i["key"]) -> dict:
    """Run fn over items in parallel, saving `store` to data/<slug>/<name>.json every 10 results,
    so a crash or Ctrl-C never loses finished work. Errors are stored, not raised."""
    done = 0
    with ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(fn, it): it for it in items}
        for fut in as_completed(futs):
            it = futs[fut]
            try:
                store[key(it)] = fut.result()
            except Exception as e:  # noqa: BLE001 - one bad company must not stop the run
                store[key(it)] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
            done += 1
            if done % 10 == 0 or done == len(items):
                save(slug, name, store)
                if len(items) > 20:
                    say(f"   {done}/{len(items)}")
    save(slug, name, store)
    return store
