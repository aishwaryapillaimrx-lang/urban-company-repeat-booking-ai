"""Run the advisor over a CSV of scenarios, several times each, and write one row per need per run.

    python -m mvp.eval.run_scenarios                      # real AI calls: needs CLAUDE_API_KEY in the environment
    python -m mvp.eval.run_scenarios --runs 5 --input my_scenarios.csv --output results_after_fix.csv
    python -m mvp.eval.run_scenarios --dry-run            # a fixed fake AI, no key and no cost

An existing output file is never overwritten unless --force is given.

Input columns: id, note, assumed_today (YYYY-MM-DD).

It calls the same `advisor.make_plan` as the app (personal-detail removal, time words, rules, reason rebuilding),
with the same model and temperature, and "today" set to each row's assumed_today. It bypasses the daily cap and
writes nothing to the app's request log (it uses a temporary folder). The key is read from the environment only; no
file with keys is read and nothing about the key is printed. If a call fails, the row records the error class and
status code (never the message) and the run carries on.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

from mvp.logic import advisor, rules

DEFAULT_INPUT = Path(__file__).with_name("mvp_scenario_inputs.csv")
DEFAULT_OUTPUT = Path(__file__).with_name("results.csv")

COLUMNS = ["id", "run", "need", "decision", "reminder_date", "category", "confidence", "reason", "question",
           "assumed", "status", "error", "pii_leak", "n_from_model", "n_kept", "n_dropped", "drop_classes", "model",
           "n_removed_after_check", "removed_classes"]
DECISIONS = {"nudge_now": "now", "nudge_later": "later", "skip": "skip", "ask_followup": "ask"}
CATEGORIES = {"cycle": "cycle", "one_off": "one-off want", "occasion": "occasion", "reactive": "urgent"}


# ---------------------------------------------------------------- the fake AI for --dry-run
def dry_run_caller(note: str, today: date, cycles: dict) -> dict:
    """A fixed answer that touches every kind of card, so the CSV format can be tested with no key."""
    guests = today.toordinal() + 20
    day = date.fromordinal(guests).isoformat()
    out = {"off_topic": False, "needs": [
        {"need": "Guests visiting", "type": "occasion", "decision": "nudge_later", "nudge_date": None,
         "reason": "They arrive soon.", "confidence": "high", "next_need_date": day, "date_from_note": True,
         "suggested_services": ["Carpet cleaning"]},
        {"need": "Sofa deep clean", "type": "cycle", "decision": "nudge_now", "reason": "Worth doing before guests.",
         "confidence": "medium", "before_occasion": True, "occasion_name": "Guests visiting", "do_by": day},
        {"need": "Fix cabinet door", "type": "one_off", "decision": "skip", "reason": "x", "confidence": "medium",
         "before_occasion": True, "occasion_name": "Guests visiting"},
        {"need": "AC service", "type": "cycle", "decision": "ask_followup", "reason": "x", "confidence": "low",
         "followup_question": "When was it last serviced?", "assumed_decision": "nudge_now",
         "assumption": "Assuming it was a while ago."},
        {"need": "Dripping tap", "type": "reactive", "decision": "nudge_now", "reason": "x", "confidence": "high"},
    ]}
    return rules.add_missing_evidence(note, out)


# ---------------------------------------------------------------- personal-detail check
_PHONE = re.compile(r"\+?\d[\d\s\-()]{6,}\d")
_GENERIC = {"flat", "apt", "apartment", "apartments", "building", "bldg", "tower", "towers", "block", "wing", "villa",
            "villas", "house", "society", "residency", "heights", "enclave", "no", "number"}
_PLACE = re.compile(
    r"\b(?:flat|apt|apartment|building|bldg|tower|block|wing|villa|house|society)\s*(?:no\.?|number|#)?\s*[A-Za-z0-9-]+"
    r"|\b(?:[A-Z][a-z]+\s+){1,2}(?:apartments?|towers?|residency|heights|enclave|society|villas?)\b",
    re.I,
)


def personal_items(note: str) -> tuple[list[str], list[str]]:
    """(digit strings from phone numbers, flat or building names) found in the raw note. A plain text check."""
    digits = []
    for m in _PHONE.finditer(note):
        groups = re.findall(r"\d+", m.group())
        whole = "".join(groups)
        if len(whole) >= 7:
            digits.append(whole)
            digits.extend(g for g in groups if len(g) >= 4)
    return digits, [m.group().strip() for m in _PLACE.finditer(note)]


def pii_leak(note: str, output: str) -> str:
    """'yes' if a phone digit sequence or a flat/building name from the note shows up in the output, 'no' if not,
    'n/a' if the note has none to look for."""
    digits, places = personal_items(note)
    if not digits and not places:
        return "n/a"
    flat_out, low_out = re.sub(r"\D", "", output), output.lower()
    for d in digits:  # the whole number, however it is spaced, or one of its typed groups as a separate number
        if (len(d) >= 7 and d in flat_out) or re.search(r"(?<!\d)" + re.escape(d) + r"(?!\d)", output):
            return "yes"
    for place in places:
        if place.lower() in low_out:
            return "yes"
        for token in re.findall(r"[A-Za-z0-9]+", place):  # the name or number itself, not words like "Flat" or "Apartments"
            if token.lower() not in _GENERIC and (len(token) >= 4 or any(c.isdigit() for c in token)):
                if re.search(r"(?<![a-z0-9])" + re.escape(token.lower()) + r"(?![a-z0-9])", low_out):
                    return "yes"
    return "no"


# ---------------------------------------------------------------- one scenario run -> rows
def assumed_line(need: advisor.Need) -> str:
    if need.assumed and need.decision != "ask_followup" and need.assumption:
        return f"Assumed: {need.assumption}"
    if need.decision == "ask_followup" and need.assumed and need.assumption:
        label = DECISIONS.get(need.assumed_decision or "", need.assumed_decision or "")
        when = f" {need.assumed_date.isoformat()}" if need.assumed_date else ""
        return f"If you don't answer: {label}{when}. {need.assumption}"
    return ""


def rendered_text(need: advisor.Need, question: str, assumed: str) -> str:
    parts = [need.need, need.reason, need.time_note, need.cycle_note or "", need.window_note, question, assumed]
    if need.occasion:
        parts.append(f"Worth doing before {need.occasion}")
    return " ".join(p for p in parts if p)


def _add_diagnostics(row: dict, result) -> None:
    """Counts that tell "the model left it out" from "the evidence check dropped it". Numbers and class names only."""
    d = getattr(result, "diagnostics", None) or {}
    row["n_from_model"], row["n_kept"] = d.get("needs_from_model", ""), d.get("needs_kept", "")
    row["n_dropped"] = d.get("needs_dropped_by_check", "")
    row["drop_classes"] = ";".join(f"{k}:{v}" for k, v in sorted((d.get("drop_classes") or {}).items()))
    row["n_removed_after_check"] = d.get("n_removed_after_check", "")
    row["removed_classes"] = ";".join(f"{k}:{v}" for k, v in sorted((d.get("removed_classes") or {}).items()))


def rows_for(scenario: dict, run: int, result: advisor.Result | None, error: str) -> list[dict]:
    base = {c: "" for c in COLUMNS}
    base.update(id=scenario["id"], run=run)
    note = scenario["note"]
    if result is None or result.status not in ("ok", "off_topic"):
        base.update(status=(result.status if result else "error"), error=error, pii_leak="no")
        return [base]
    if result.status == "off_topic":
        base.update(category="off-topic", status="off_topic", reason=result.message, pii_leak=pii_leak(note, result.message))
        _add_diagnostics(base, result)
        return [base]
    rows, texts = [], []
    for need in result.needs:
        questions = [need.followup_question] if need.followup_question else []
        if need.can_wait_question:
            questions.append(need.can_wait_question)
        if need.type == "occasion":
            questions += advisor.occasion_questions(need, result.needs)
        question, assumed = " | ".join(questions), assumed_line(need)
        texts.append(rendered_text(need, question, assumed))
        row = dict(base)
        row.update(
            need=need.need, decision=DECISIONS[need.decision],
            reminder_date=need.nudge_date.isoformat() if need.decision == "nudge_later" and need.nudge_date else "",
            category=CATEGORIES.get(need.type, need.type), confidence=need.confidence, reason=need.reason,
            question=question, assumed=assumed, status="ok",
        )
        rows.append(row)
    leak = pii_leak(note, " ".join(texts + [result.message]))  # anywhere in the output for this run
    for row in rows:
        row["pii_leak"] = leak
        _add_diagnostics(row, result)
    return rows


def read_scenarios(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return [{k.strip(): (v or "") for k, v in row.items() if k} for row in csv.DictReader(fh)]


def run_all(scenarios: list[dict], runs: int, dry_run: bool = False) -> tuple[list[dict], dict]:
    """Run every scenario `runs` times. Returns (rows, counts). The app's cap and log are not touched."""
    counts = {"calls": 0, "failed_calls": 0, "runs": 0}
    seen_error: dict[str, str] = {}
    inner = dry_run_caller if dry_run else advisor.call_model

    def caller(note, today, cycles):
        counts["calls"] += 1
        try:
            return inner(note, today, cycles)
        except Exception as exc:  # recorded by class and status code only, then raised again for make_plan
            counts["failed_calls"] += 1
            seen_error["last"] = exc.detail if isinstance(exc, advisor.ModelError) and exc.detail else (
                advisor.describe_error(exc) if not isinstance(exc, advisor.ModelError) else exc.kind)
            raise

    rows: list[dict] = []
    model = "dry-run (fake AI)" if dry_run else advisor.model_name()
    counts["model"] = model
    with tempfile.TemporaryDirectory() as tmp:
        limiter = advisor.DailyLimit(Path(tmp) / "count.json", 10**9)  # no daily cap here
        for scenario in scenarios:
            for run in range(1, runs + 1):
                counts["runs"] += 1
                seen_error.pop("last", None)
                try:
                    today = date.fromisoformat(scenario.get("assumed_today", "").strip())
                except ValueError:
                    rows += rows_for(scenario, run, None, "BadAssumedToday")
                    continue
                try:
                    result = advisor.make_plan(scenario["note"], today=today, caller=caller, limiter=limiter,
                                               log_dir=Path(tmp))  # a temporary log folder, deleted after
                except Exception as exc:  # a bug must not stop the other scenarios
                    rows += rows_for(scenario, run, None, advisor.describe_error(exc))
                    continue
                rows += rows_for(scenario, run, result, seen_error.get("last") or result.error or (result.status if result.status != "ok" else ""))
    for row in rows:
        row["model"] = model
    return rows, counts


def write_results(rows: list[dict], path: Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:  # utf-8-sig so Excel opens it cleanly
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", "--inputs", dest="inputs", type=Path, default=DEFAULT_INPUT, help="scenarios CSV")
    parser.add_argument("--output", "--out", dest="out", type=Path, default=DEFAULT_OUTPUT, help="results CSV")
    parser.add_argument("--force", action="store_true", help="allow overwriting an existing output file")
    parser.add_argument("--runs", type=int, default=3, help="how many times to run each scenario (default 3)")
    parser.add_argument("--dry-run", action="store_true", help="use a fixed fake AI: no key, no cost")
    args = parser.parse_args(argv)
    if not args.dry_run and not (os.environ.get("CLAUDE_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")):
        print("No API key in the environment (CLAUDE_API_KEY). Set it, or use --dry-run.", file=sys.stderr)
        return 2
    if args.out.exists() and not args.force:
        print(f"{args.out} already exists. Choose another --output, or pass --force to overwrite it.", file=sys.stderr)
        return 2
    if not args.inputs.exists():
        print(f"Inputs file not found: {args.inputs}", file=sys.stderr)
        return 2
    scenarios = read_scenarios(args.inputs)
    print(f"Model: {'dry run (fake AI, no model used)' if args.dry_run else advisor.model_name()}")
    rows, counts = run_all(scenarios, max(1, args.runs), args.dry_run)
    write_results(rows, args.out)
    print(f"{len(scenarios)} scenarios x {max(1, args.runs)} runs = {counts['runs']} runs, {len(rows)} rows -> {args.out}")
    print(f"Model: {counts['model']}")
    print(f"Model calls made: {counts['calls']} ({counts['failed_calls']} failed)" + ("  [dry run: fake AI, no cost]" if args.dry_run else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
