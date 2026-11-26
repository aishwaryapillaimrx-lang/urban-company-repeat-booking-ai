"""Load the owner-captured App Store reviews from the Excel workbooks.

The owner captured the newest 500 India App Store reviews from the iTunes feed
(2026-11-26) into `uc_app_store_india_all.xlsx` (raw) and a keyword-tagged copy.
This connector reads the raw sheet only. The Excel theme/sentiment columns are
keyword-matching and star-derived, so they are NOT imported as labels; the LLM
extraction layer produces the real schema. Authors are hashed on the way in.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from discovery_engine.config import REPO_ROOT
from discovery_engine.ingest.connectors.app_store import APP_URL, SOURCE_NAME, SOURCE_TYPE
from discovery_engine.ingest.privacy import author_hash
from discovery_engine.ingest.records import SourceRecord

DEFAULT_PATH = REPO_ROOT / "uc_app_store_india_all.xlsx"
ACCESS_METHOD = "itunes-feed-manual-excel"
# Feed timestamps carry a -07:00 offset; the workbook's IST date is one day later
# for late-evening reviews. Convert to IST so dates match the owner's tagged sheet.
IST_OFFSET_HOURS = 5.5


def _to_ist_date(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return text[:10]
    if parsed.tzinfo is None:
        return parsed.date().isoformat()
    ist = parsed.astimezone(timezone.utc).timestamp() + IST_OFFSET_HOURS * 3600
    return datetime.fromtimestamp(ist, tz=timezone.utc).date().isoformat()


def collect(*, path: Path | None = None, limit: int | None = None) -> list[SourceRecord]:
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("openpyxl is required (pip install -r requirements-prep.txt)") from exc

    workbook_path = path or DEFAULT_PATH
    if not workbook_path.exists():
        raise FileNotFoundError(f"App Store workbook not found: {workbook_path}")

    sheet = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True).active
    rows = sheet.iter_rows(values_only=True)
    header = [str(cell).strip() if cell is not None else "" for cell in next(rows)]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    records: list[SourceRecord] = []
    skipped = 0
    for values in rows:
        row = dict(zip(header, values))
        review_id = row.get("review_id")
        text = str(row.get("review") or "").strip()
        if review_id is None or len(text) < 5:
            skipped += 1
            continue
        rating = row.get("rating")
        records.append(
            SourceRecord(
                source_type=SOURCE_TYPE,
                source_name=SOURCE_NAME,
                url=APP_URL,
                review_id=str(review_id).strip(),
                author=author_hash(str(row.get("author") or ""), SOURCE_NAME),
                date=_to_ist_date(row.get("date")),
                rating=float(rating) if rating not in (None, "") else None,
                title=(str(row["title"]).strip() if row.get("title") else None),
                text=text,
                country="IN",
                language="en",
                scraped_at=now,
                collected_at=now,
                access_method=ACCESS_METHOD,
            )
        )
        if limit and len(records) >= limit:
            break
    print(f"[app_store_excel] loaded={len(records)} skipped_short_or_blank={skipped} from {workbook_path.name}")
    return records
