"""Apple App Store RSS collector for Urban Company (India storefront).

One-time capture exception: the RSS endpoint is robots-disallowed, but the owner
approved a single capture, recorded in sources_manifest.md. As of 2026-11-26 the
India feed exposes only one page of 50 entries for this app (`mostrecent` returns
an empty feed, `mosthelpful` returns 50), so the practical cap is 50, not 500.
Pages are fetched slowly (3s) and only once; this is not a request-path scraper.
"""

from __future__ import annotations

import random
import time
from datetime import datetime, timezone
from typing import Any

import requests

from discovery_engine.ingest.privacy import author_hash
from discovery_engine.ingest.records import SourceRecord

APP_ID = 1032480595
APP_URL = f"https://apps.apple.com/in/app/urban-company-home-services/id{APP_ID}"
SOURCE_NAME = "App Store (UC)"
SOURCE_TYPE = "app_store"
RSS = (
    "https://itunes.apple.com/in/rss/customerreviews/"
    f"page={{page}}/id={APP_ID}/sortby=mosthelpful/json"
)


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _label(entry: dict[str, Any], key: str) -> Any:
    value = entry.get(key)
    if isinstance(value, dict):
        return value.get("label")
    return value


def collect(
    *,
    limit: int = 500,
    pages: int = 10,
    delay_s: tuple[float, float] = (2.5, 4.0),
) -> list[SourceRecord]:
    collected: list[SourceRecord] = []
    session = requests.Session()
    session.headers.update({"User-Agent": "uc-discovery/0.1 (public review research)"})
    for page in range(1, pages + 1):
        if len(collected) >= limit:
            break
        response = session.get(RSS.format(page=page), timeout=30)
        if response.status_code == 404:
            break
        response.raise_for_status()
        entries = response.json().get("feed", {}).get("entry", [])
        if isinstance(entries, dict):
            entries = [entries]
        if not entries:
            break
        now = _iso_now()
        added = 0
        for entry in entries:
            if not isinstance(entry, dict) or "im:rating" not in entry:
                continue
            text = (_label(entry, "content") or "").strip()
            review_id = _label(entry, "id")
            if len(text) < 5 or not review_id:
                continue
            author_block = entry.get("author") or {}
            author_name = (
                (author_block.get("name") or {}).get("label")
                if isinstance(author_block, dict)
                else None
            )
            collected.append(
                SourceRecord(
                    source_type=SOURCE_TYPE,
                    source_name=SOURCE_NAME,
                    url=APP_URL,
                    review_id=str(review_id),
                    author=author_hash(author_name, SOURCE_NAME),
                    date=str(_label(entry, "updated") or "")[:10] or None,
                    rating=float(_label(entry, "im:rating")),
                    title=_label(entry, "title"),
                    text=text,
                    country="IN",
                    language="en",
                    service_category=None,
                    city=None,
                    scraped_at=now,
                    collected_at=now,
                    access_method="itunes-rss",
                    fixture=False,
                )
            )
            added += 1
        print(f"[app_store] page={page} entries={added} total={len(collected)}")
        if added == 0:
            break
        if page < pages and len(collected) < limit:
            time.sleep(random.uniform(*delay_s))
    print(f"[app_store] collected={min(len(collected), limit)} target={limit}")
    return collected[:limit]
