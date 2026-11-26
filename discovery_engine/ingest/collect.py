"""Offline collection runner: enabled connectors -> raw captures -> curated seed.

Raw captures live under `data/raw/` (gitignored, hashed authors). The deduped
curated rows are written to `data/seed/real/collected.jsonl` + `.csv` and become
the pipeline's default seed. Never run this in the live request path.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from discovery_engine.config import DATA_DIR, REAL_SEED_DIR, ensure_dirs
from discovery_engine.ingest.connectors import app_store, app_store_excel, play_store, reddit_manual, youtube
from discovery_engine.ingest.records import SourceRecord
from discovery_engine.ingest.snapshot_loader import _load_file, dedupe_records
from discovery_engine.io_utils import write_jsonl

RAW_DIR = DATA_DIR / "raw"
CSV_FIELDS = [
    "source_type",
    "source_name",
    "url",
    "review_id",
    "author",
    "date",
    "rating",
    "title",
    "text",
    "country",
    "language",
    "service_category",
    "city",
    "scraped_at",
    "collected_at",
    "access_method",
    "theme_tags",
    "fixture",
]


def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _write_raw(source: str, records: list[SourceRecord], stamp: str) -> Path:
    path = RAW_DIR / source / f"{stamp}.jsonl"
    write_jsonl(path, (record.to_dict() for record in records))
    return path


def _write_csv(path: Path, records: list[SourceRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for record in records:
            row = record.to_dict()
            row["theme_tags"] = "|".join(row.get("theme_tags") or [])
            writer.writerow({field: row.get(field) for field in CSV_FIELDS})
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect public Urban Company review data")
    parser.add_argument(
        "--source",
        nargs="+",
        choices=["play_store", "app_store", "app_store_excel", "youtube", "reddit_manual"],
        default=["play_store", "app_store"],
    )
    parser.add_argument("--play-limit", type=int, default=1500)
    parser.add_argument("--app-limit", type=int, default=50, help="RSS currently caps at 50 for this app")
    parser.add_argument("--youtube-limit", type=int, default=600)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="overwrite the curated file with only this run (default merges with existing rows)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=REAL_SEED_DIR / "collected.jsonl",
    )
    args = parser.parse_args(argv)

    ensure_dirs()
    stamp = _stamp()
    collected: list[SourceRecord] = []

    for source in args.source:
        try:
            if source == "play_store":
                rows = play_store.collect(limit=args.play_limit)
            elif source == "app_store":
                rows = app_store.collect(limit=args.app_limit)
            elif source == "app_store_excel":
                rows = app_store_excel.collect()
            elif source == "reddit_manual":
                rows = reddit_manual.collect()
            else:
                rows = youtube.collect(limit=args.youtube_limit)
        except Exception as exc:  # keep other sources even if one fails
            print(f"[collect] {source} failed: {exc}")
            continue
        if not rows:
            print(f"[collect] {source} returned no rows")
            continue
        raw_path = _write_raw(source, rows, stamp)
        print(f"[collect] {source} raw={len(rows)} -> {raw_path}")
        collected.extend(rows)

    if not args.replace and args.out.exists():
        existing = [SourceRecord(**row) for row in _load_file(args.out)]
        print(f"[collect] merging {len(collected)} new rows into {len(existing)} existing")
        # existing rows first so earlier captures win on duplicate review_id
        collected = existing + collected
    unique = dedupe_records(collected)
    order = sorted(unique, key=lambda row: (row.date or "", row.review_id or ""), reverse=True)
    write_jsonl(args.out, (record.to_dict() for record in order))
    csv_path = args.out.with_suffix(".csv")
    _write_csv(csv_path, order)
    counts = Counter(record.source_name for record in order)
    print(f"[collect] curated={len(order)} -> {args.out}")
    print(f"[collect] csv -> {csv_path}")
    print(f"[collect] by_source={json.dumps(dict(sorted(counts.items())), ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
