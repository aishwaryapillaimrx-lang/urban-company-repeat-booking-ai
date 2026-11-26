"""Load the committed seed snapshot (JSONL or CSV), validate it, and dedupe."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from discovery_engine.config import (
    FIXTURE_SEED_DIR,
    REAL_SEED_DIR,
    SEED_DIR,
    SNAPSHOT_PATH,
)
from discovery_engine.io_utils import write_jsonl
from discovery_engine.ingest.records import SourceRecord
from discovery_engine.ingest.theme_pretag import merge_tags, pretag_themes


def _files_in(directory: Path) -> list[Path]:
    jsonl = sorted(
        path for path in directory.glob("*.jsonl") if path != SNAPSHOT_PATH
    )
    if jsonl:
        return jsonl
    return sorted(path for path in directory.glob("*.csv") if path != SNAPSHOT_PATH)


def _iter_seed_files(
    *, prefer_raw: bool = False, include_fixtures: bool = False
) -> tuple[list[Path], str]:
    if not prefer_raw and SNAPSHOT_PATH.exists():
        return [SNAPSHOT_PATH], "snapshot"
    if include_fixtures:
        return _files_in(FIXTURE_SEED_DIR) or _files_in(SEED_DIR), "fixtures"
    real_files = _files_in(REAL_SEED_DIR)
    if real_files:
        return real_files, "real"
    return _files_in(FIXTURE_SEED_DIR) or _files_in(SEED_DIR), "fixtures"


def _load_file(path: Path) -> list[dict]:
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    import json

    rows: list[dict] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSON ({exc})") from exc
    return rows


def dedupe_records(records: Iterable[SourceRecord]) -> list[SourceRecord]:
    seen_ids: set[str] = set()
    seen_hashes: set[str] = set()
    unique: list[SourceRecord] = []
    for record in records:
        if record.review_id:
            if record.review_id in seen_ids:
                continue
            seen_ids.add(record.review_id)
        from discovery_engine.ingest.records import _text_hash

        digest = _text_hash(record.url, record.text)
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        unique.append(record)
    return unique


def load_records(
    *,
    write_snapshot: bool = False,
    prefer_raw: bool = False,
    include_fixtures: bool = False,
) -> list[SourceRecord]:
    files, mode = _iter_seed_files(
        prefer_raw=prefer_raw or write_snapshot,
        include_fixtures=include_fixtures,
    )
    if not files:
        raise FileNotFoundError(
            f"no seed data found in {REAL_SEED_DIR} or {FIXTURE_SEED_DIR}; "
            "run the collect stage or add *.jsonl/*.csv"
        )
    records: list[SourceRecord] = []
    rejected: list[str] = []
    for path in files:
        for row in _load_file(path):
            clean = {k: v for k, v in row.items() if v not in ("", None)}
            clean.setdefault("collected_at", clean.get("scraped_at"))
            try:
                record = SourceRecord(**clean)
            except Exception as exc:  # keep going, report at the end
                rejected.append(f"{path.name}: {exc}")
                continue
            if not record.theme_tags:
                record.theme_tags = pretag_themes(record.title, record.text)
            else:
                record.theme_tags = merge_tags(record.theme_tags, pretag_themes(record.title, record.text))
            records.append(record)

    unique = dedupe_records(records)
    if write_snapshot:
        write_jsonl(SNAPSHOT_PATH, (record.to_dict() for record in unique))
    print(
        f"[seed] mode={mode} files={len(files)} parsed={len(records)} "
        f"unique={len(unique)} rejected={len(rejected)}"
    )
    for message in rejected:
        print(f"[seed] rejected: {message}")
    return unique
