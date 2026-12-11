"""Google Play collector for Urban Company (India, English) via unofficial `google-play-scraper`.
I accepted the ToS risk and the volume limits below; Play has no per-review permalinks."""
# Play does not expose per-review permalinks, so `url` is the canonical app listing and `review_id`
# is the traceability key.

from __future__ import annotations

import importlib.metadata
import random
import time
from datetime import datetime, timezone

from discovery_engine.ingest.privacy import author_hash
from discovery_engine.ingest.records import SourceRecord

APP_ID = "com.urbanclap.urbanclap"
APP_URL = f"https://play.google.com/store/apps/details?id={APP_ID}"
SOURCE_NAME = "Google Play (UC)"
SOURCE_TYPE = "play_store"


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _date(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value[:10]
    try:
        return value.date().isoformat()
    except AttributeError:
        return str(value)[:10]


def _version() -> str:
    try:
        return importlib.metadata.version("google-play-scraper")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def collect(
    *,
    limit: int = 1500,
    lang: str = "en",
    country: str = "in",
    batch_size: int = 200,
    delay_s: tuple[float, float] = (2.5, 4.5),
) -> list[SourceRecord]:
    from google_play_scraper import Sort, reviews

    if limit <= 0:
        return []
    collected: list[SourceRecord] = []
    continuation_token = None
    access_method = f"google-play-scraper {_version()}"
    while len(collected) < limit:
        count = min(batch_size, limit - len(collected))
        batch, continuation_token = reviews(
            APP_ID,
            lang=lang,
            country=country,
            sort=Sort.NEWEST,
            count=count,
            continuation_token=continuation_token,
        )
        if not batch:
            break
        now = _iso_now()
        for row in batch:
            if len(collected) >= limit:
                break
            text = (row.get("content") or "").strip()
            if len(text) < 5:
                continue
            review_id = row.get("reviewId")
            if not review_id:
                continue
            collected.append(
                SourceRecord(
                    source_type=SOURCE_TYPE,
                    source_name=SOURCE_NAME,
                    url=APP_URL,
                    review_id=review_id,
                    author=author_hash(row.get("userName"), SOURCE_NAME),
                    date=_date(row.get("at")),
                    rating=row.get("score"),
                    text=text,
                    country="IN",
                    language=lang,
                    service_category=None,
                    city=None,
                    scraped_at=now,
                    collected_at=now,
                    access_method=access_method,
                    fixture=False,
                )
            )
        if not continuation_token or len(collected) >= limit:
            break
        time.sleep(random.uniform(*delay_s))
    print(f"[play_store] collected={len(collected)} target={limit}")
    return collected
