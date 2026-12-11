"""Run one note N times and report how often each need gets the same decision.
Usage: python -m mvp.tools.consistency "Sofa cleaned in September, guests on 22 Dec" -n 10"""
# Each run is a real AI call (needs the API key in the environment) and costs a little. The runs use
# their own counter in a temporary folder, so they do not touch the app's daily cap or request log.
# The note text is printed only to your own terminal, never stored.

from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

from mvp.logic import advisor


def summarise(runs: list[dict]) -> list[dict]:
    """runs: one {need name: decision} per run. For each need: its most common decision and how
    steady it is."""
    names = sorted({n.lower(): n for run in runs for n in run}.values(), key=str.lower)
    rows = []
    for name in names:
        seen = [d for run in runs for n, d in run.items() if n.lower() == name.lower()]
        top, count = Counter(seen).most_common(1)[0]
        rows.append({
            "need": name,
            "seen": len(seen),
            "of_runs": len(runs),
            "top": top,
            "same_pct": round(100 * count / len(seen)),
            "all": dict(Counter(seen)),
        })
    return rows


def run_many(note: str, n: int, today: date | None = None, caller=None) -> tuple[list[dict], list[str]]:
    """Make the plan n times. Returns ({need: decision} per successful run, the failure
    statuses)."""
    runs, failures = [], []
    with tempfile.TemporaryDirectory() as tmp:
        limiter = advisor.DailyLimit(Path(tmp) / "count.json", n + 1)
        for _ in range(n):
            result = advisor.make_plan(note, today=today, caller=caller, limiter=limiter, log_dir=Path(tmp))
            if result.status == "ok":
                runs.append({need.need: need.decision for need in result.needs})
            else:
                failures.append(result.status)
    return runs, failures


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("note", help="the note to run")
    parser.add_argument("-n", type=int, default=10, help="how many times (default 10)")
    args = parser.parse_args()
    runs, failures = run_many(args.note, max(1, args.n))
    print(f"{len(runs)} of {args.n} runs worked" + (f"; failures: {Counter(failures)}" if failures else ""))
    if not runs:
        return
    print(f"{'need':40} {'seen':>6} {'same decision':>14}  decisions")
    for row in summarise(runs):
        print(f"{row['need'][:40]:40} {row['seen']:>3}/{row['of_runs']:<3} {row['same_pct']:>12}%  {row['all']}")
    sizes = Counter(len(r) for r in runs)
    print(f"Number of needs found per run: {dict(sizes)}")


if __name__ == "__main__":
    main()
