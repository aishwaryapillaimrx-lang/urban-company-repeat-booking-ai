"""Rank uncaptured Reddit candidates into a hand-capture shortlist (offline, no network).
Run: python -m discovery_engine.ingest.shortlist --top 12 --out shortlist_2.csv"""
# Candidates come from data/discovery/candidates.jsonl. Threads already captured (present in the
# curated seed) are excluded. Scoring favours India city subs, Urban Company named in the
# title/snippet, decision/comparison language, and categories/cities that are thin in the captured
# data; it penalises rant-style titles to limit complaint skew.

from __future__ import annotations

import argparse
import csv
import json
import re

from discovery_engine.config import DISCOVERY_DIR, REAL_SEED_DIR

UC = re.compile(r"urban ?company|urbanclap|urban clap", re.I)
DECISION = re.compile(
    r"worth|anyone (use|hired|tried)|recommend|\bvs\b|alternativ|switch|again|regular|"
    r"every (year|month)|reliable|better than|compared|monthly|plan|subscription|amc|reminder", re.I)
RANT = re.compile(r"stole|fraud|scam|rant|incompetence|worst|cheat|loot|fuck|scum", re.I)
THIN = re.compile(r"salon|spa\b|facial|beauty|beautician|pest|cockroach|termite|plumb|electric|carpent|amc|subscription|membership|reminder|wax|massage", re.I)
NEW_CITY = re.compile(r"pune|kolkata|ahmedabad|surat|jaipur|lucknow|chandigarh|kochi|indore", re.I)
MAID = re.compile(r"maid|insta ?help|pronto|snabbit|house ?help|cook\b", re.I)  # InstaHelp: excluded from core metric


def _thread_id(url: str) -> str | None:
    m = re.search(r"/comments/([a-z0-9]+)/", url)
    return m.group(1) if m else None


def captured_ids() -> set[str]:
    ids: set[str] = set()
    with (REAL_SEED_DIR / "collected.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("source_type") == "reddit":
                tid = _thread_id(row.get("url", ""))
                if tid:
                    ids.add(tid)
    return ids


def score(c: dict) -> int:
    title, snippet = c.get("title") or "", c.get("snippet") or ""
    text = f"{title} {snippet}"
    s = 0
    s += 2 if c.get("india_sub") else 0
    s += 2 if UC.search(text) else 0
    s += min(3, len(DECISION.findall(text)))
    s += 3 if THIN.search(text) else 0
    s += 2 if NEW_CITY.search(f"{text} {c.get('subreddit') or ''}") else 0
    s -= 2 if RANT.search(title) else 0
    s -= 2 if MAID.search(text) else 0  # keep core-category evidence
    return s


def _write_links(ranked: list[dict], path, prefix: str) -> None:
    """Click-friendly sheet: one URL per line with blank lines around it (CSV rows run
    fields together with commas, which breaks click-through in editors)."""
    lines = [
        "# Reddit threads to save",
        "",
        "For each thread: open the link, then save the page (Ctrl+S) into",
        "`discovery_engine/data/raw/reddit_manual/` using the suggested file name.",
        "",
    ]
    for i, c in enumerate(ranked, start=1):
        base = c["url"].split("?")[0].rstrip("/")
        lines += [
            f"## {i}. {c.get('title')}  (r/{c.get('subreddit')})",
            "",
            f"Save as: `{prefix}_{i}.json`",
            "",
            f"Open this link: {base}/.json",
            "",
            "---",
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")


def build(top: int, out_name: str) -> list[dict]:
    done = captured_ids()
    seen: set[str] = set()
    pool = []
    with (DISCOVERY_DIR / "candidates.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            c = json.loads(line)
            tid = _thread_id(c["url"]) if c["domain"].endswith("reddit.com") else None
            if not tid or tid in done or tid in seen or not c.get("india_sub"):
                continue
            if not UC.search(f"{c.get('title') or ''} {c.get('snippet') or ''}"):
                continue
            seen.add(tid)
            pool.append(c)
    ranked = sorted(pool, key=score, reverse=True)[:top]
    path = DISCOVERY_DIR / out_name
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["priority", "score", "subreddit", "title", "url", "json_url", "purpose", "why"])
        for i, c in enumerate(ranked, start=1):
            text = f"{c.get('title') or ''} {c.get('snippet') or ''}"
            why = ",".join(
                label for label, rx in (("thin-category", THIN), ("new-city", NEW_CITY), ("decision", DECISION)) if rx.search(text)
            )
            base = c["url"].split("?")[0].rstrip("/")
            writer.writerow([i, score(c), c.get("subreddit"), c.get("title"), c["url"], base + "/.json", c.get("purpose"), why])
    _write_links(ranked, path.with_name(path.stem + "_links.md"), prefix=path.stem.replace("shortlist_", "shortlist"))
    print(f"[shortlist] pool={len(pool)} (uncaptured, India subs, UC named) -> top {len(ranked)} -> {path}")
    return ranked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Shortlist uncaptured Reddit candidates")
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--out", default="shortlist_2.csv")
    args = parser.parse_args(argv)
    build(args.top, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
