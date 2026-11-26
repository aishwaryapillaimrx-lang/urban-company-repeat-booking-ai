"""YouTube comment collector (official Data API v3, offline prep only).

Flow: `search.list` (100 quota units each) finds videos about Urban Company in
India, a title/channel filter keeps only on-topic videos, then
`commentThreads.list` (1 unit per page) pulls top-level comments. Default daily
quota is 10,000 units, so the defaults here stay well under ~1,500.

The API key is read from `YOUTUBE_API_KEY` and never printed: errors are
reported from the API's JSON body, not from the request URL.
"""

from __future__ import annotations

import json
import os
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

import requests

from discovery_engine.config import DISCOVERY_DIR
from discovery_engine.ingest.privacy import author_hash
from discovery_engine.ingest.records import SourceRecord

SOURCE_NAME = "YouTube comments"
SOURCE_TYPE = "youtube"
ACCESS_METHOD = "youtube-data-api-v3"
API = "https://www.googleapis.com/youtube/v3"

DEFAULT_QUERIES = (
    "urban company honest review",
    "urban company service experience",
    "urban company booking cancelled",
    "urban company refund problem",
    "urban company vs local service provider",
    "urban company ac service review",
    "urban company deep cleaning review",
    "urban company salon at home review",
    "urban company review hindi",
)
ON_TOPIC = ("urban company", "urbanclap", "urban clap")
MIN_COMMENT_CHARS = 20
VIDEO_CACHE = DISCOVERY_DIR / "youtube_videos.json"


def _safe(text: str) -> str:
    """Console-safe text (Windows cp1252 consoles choke on emoji/Devanagari)."""
    return text.encode("ascii", "replace").decode("ascii")


class YouTubeError(RuntimeError):
    pass


@dataclass
class QuotaMeter:
    used: int = 0
    log: list[str] = field(default_factory=list)

    def spend(self, units: int, what: str) -> None:
        self.used += units
        self.log.append(f"{what}: +{units}")


def _api_key() -> str:
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not key:
        raise YouTubeError("YOUTUBE_API_KEY is not set in .env")
    return key


def _get(session: requests.Session, path: str, params: dict) -> dict:
    """GET without ever surfacing the key (it lives only in request params)."""
    try:
        response = session.get(f"{API}/{path}", params={**params, "key": _api_key()}, timeout=30)
    except requests.RequestException as exc:
        raise YouTubeError(f"network error calling {path}: {type(exc).__name__}") from None
    if response.status_code == 200:
        return response.json()
    try:
        error = response.json().get("error", {})
        reason = (error.get("errors") or [{}])[0].get("reason", "unknown")
        message = error.get("message", "")
    except ValueError:
        reason, message = "unparseable", ""
    raise YouTubeError(f"{path} HTTP {response.status_code} reason={reason} {message[:160]}")


def find_videos(
    session: requests.Session,
    queries: tuple[str, ...],
    *,
    per_query: int,
    meter: QuotaMeter,
) -> dict[str, dict]:
    if VIDEO_CACHE.exists():
        cached = json.loads(VIDEO_CACHE.read_text(encoding="utf-8"))
        print(f"[youtube] using cached video list ({len(cached)} videos); delete {VIDEO_CACHE.name} to re-search")
        return cached
    videos: dict[str, dict] = {}
    for query in queries:
        data = _get(
            session,
            "search",
            {
                "part": "snippet",
                "q": query,
                "type": "video",
                "maxResults": per_query,
                "regionCode": "IN",
                "relevanceLanguage": "en",
                "order": "relevance",
            },
        )
        meter.spend(100, f"search '{query}'")
        for item in data.get("items", []):
            video_id = (item.get("id") or {}).get("videoId")
            snippet = item.get("snippet") or {}
            if not video_id or video_id in videos:
                continue
            haystack = f"{snippet.get('title', '')} {snippet.get('channelTitle', '')}".lower()
            if not any(token in haystack for token in ON_TOPIC):
                continue
            videos[video_id] = {
                "title": snippet.get("title", ""),
                "channel": snippet.get("channelTitle", ""),
                "published": (snippet.get("publishedAt") or "")[:10],
                "query": query,
            }
        time.sleep(random.uniform(1.0, 2.0))
    VIDEO_CACHE.parent.mkdir(parents=True, exist_ok=True)
    VIDEO_CACHE.write_text(json.dumps(videos, ensure_ascii=False, indent=2), encoding="utf-8")
    return videos


def fetch_comments(
    session: requests.Session,
    video_id: str,
    meta: dict,
    *,
    max_comments: int,
    meter: QuotaMeter,
    now: str,
) -> list[SourceRecord]:
    records: list[SourceRecord] = []
    page_token: str | None = None
    while len(records) < max_comments:
        params = {
            "part": "snippet",
            "videoId": video_id,
            "maxResults": min(100, max_comments),
            "order": "relevance",
            "textFormat": "plainText",
        }
        if page_token:
            params["pageToken"] = page_token
        try:
            data = _get(session, "commentThreads", params)
        except YouTubeError as exc:
            if "commentsDisabled" in str(exc) or "videoNotFound" in str(exc):
                print(f"[youtube] skip {video_id}: comments unavailable")
                return records
            raise
        meter.spend(1, f"comments {video_id}")
        for item in data.get("items", []):
            top = (item.get("snippet") or {}).get("topLevelComment") or {}
            snippet = top.get("snippet") or {}
            comment_id = top.get("id")
            text = (snippet.get("textDisplay") or "").strip()
            if not comment_id or len(text) < MIN_COMMENT_CHARS:
                continue
            records.append(
                SourceRecord(
                    source_type=SOURCE_TYPE,
                    source_name=SOURCE_NAME,
                    url=f"https://www.youtube.com/watch?v={video_id}&lc={comment_id}",
                    review_id=f"yt:{comment_id}",
                    author=author_hash(snippet.get("authorDisplayName"), SOURCE_NAME),
                    date=(snippet.get("publishedAt") or "")[:10] or None,
                    rating=None,
                    title=meta["title"][:200],
                    text=text,
                    country="IN",
                    scraped_at=now,
                    collected_at=now,
                    access_method=ACCESS_METHOD,
                )
            )
            if len(records) >= max_comments:
                break
        page_token = data.get("nextPageToken")
        if not page_token:
            break
        time.sleep(random.uniform(0.5, 1.5))
    return records


def collect(
    *,
    limit: int = 600,
    queries: tuple[str, ...] = DEFAULT_QUERIES,
    videos_per_query: int = 10,
    max_videos: int = 15,
    comments_per_video: int = 100,
    quota_cap: int = 1500,
) -> list[SourceRecord]:
    session = requests.Session()
    session.headers.update({"User-Agent": "uc-discovery/0.1 (public research)"})
    meter = QuotaMeter()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    projected = len(queries) * 100 + max_videos * 3
    if projected > quota_cap:
        raise YouTubeError(f"projected quota {projected} exceeds cap {quota_cap}; reduce queries/videos")

    videos = find_videos(session, queries, per_query=videos_per_query, meter=meter)
    print(f"[youtube] on-topic videos found={len(videos)} (quota used={meter.used})")
    for video_id, meta in list(videos.items())[:max_videos]:
        print(f"[youtube]   {video_id} | {_safe(meta['channel'])} | {_safe(meta['title'][:70])}")

    collected: list[SourceRecord] = []
    for video_id, meta in list(videos.items())[:max_videos]:
        if len(collected) >= limit:
            break
        remaining = limit - len(collected)
        rows = fetch_comments(
            session,
            video_id,
            meta,
            max_comments=min(comments_per_video, remaining),
            meter=meter,
            now=now,
        )
        print(f"[youtube] {video_id}: comments kept={len(rows)}")
        collected.extend(rows)
    print(f"[youtube] collected={len(collected)} quota_used~{meter.used} of daily 10000")
    return collected
