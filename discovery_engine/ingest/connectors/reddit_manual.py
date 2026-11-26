"""Parse Reddit thread JSON files that the owner saved by hand from their browser.

Nothing here touches the network. Reddit exposes `<thread url>/.json` to a person
reading in a browser; the owner opens each shortlisted thread that way and saves the
page into `data/raw/reddit_manual/` (gitignored: it contains raw usernames). This
loader turns those files into SourceRecords: the post body plus each comment, with
authors hashed, deleted/removed items dropped, and the permalink kept for traceability.

Automated fetching of Reddit pages is deliberately NOT done: robots.txt disallows it
and the terms restrict scripted access outside the official API.
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from discovery_engine.config import RAW_DIR
from discovery_engine.ingest.privacy import author_hash
from discovery_engine.ingest.records import SourceRecord

SOURCE_NAME = "Reddit (manual capture)"
SOURCE_TYPE = "reddit"
ACCESS_METHOD = "reddit-json-saved-by-owner-from-browser"
DROP_DIR = RAW_DIR / "reddit_manual"
MIN_CHARS = 30
SKIP_BODIES = {"[deleted]", "[removed]", ""}
SKIP_AUTHORS = {"[deleted]", "automoderator"}

CITY_BY_SUB = {
    "bangalore": "Bengaluru", "bengaluru": "Bengaluru", "mumbai": "Mumbai", "thane": "Mumbai",
    "pune": "Pune", "puneclassifieds": "Pune", "delhi": "Delhi", "newdelhi": "Delhi",
    "gurgaon": "Gurugram", "gurugram": "Gurugram", "noida": "Noida", "hyderabad": "Hyderabad",
    "chennai": "Chennai", "chennaicity": "Chennai", "kolkata": "Kolkata", "ahmedabad": "Ahmedabad",
    "mangalore": "Mangalore", "chandigarh": "Chandigarh",
}


def _iso(ts: Any) -> str | None:
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError):
        return None


def _walk(children: list, out: list[dict]) -> None:
    for child in children or []:
        if not isinstance(child, dict) or child.get("kind") != "t1":
            continue  # skip "more" stubs and anything else
        data = child.get("data") or {}
        out.append(data)
        replies = data.get("replies")
        if isinstance(replies, dict):
            _walk((replies.get("data") or {}).get("children"), out)


def _records_from_thread(payload: Any, now: str) -> list[SourceRecord]:
    if not (isinstance(payload, list) and len(payload) >= 2):
        raise ValueError("not a Reddit thread JSON (expected a two-listing array)")
    posts = (payload[0].get("data") or {}).get("children") or []
    if not posts:
        raise ValueError("no post found in listing")
    post = posts[0].get("data") or {}
    sub = str(post.get("subreddit") or "").lower()
    title = html.unescape(str(post.get("title") or "")).strip()
    permalink = "https://www.reddit.com" + str(post.get("permalink") or "")
    city = CITY_BY_SUB.get(sub)

    def make(item_id: str, kind: str, body: str, author: Any, created: Any, url: str) -> SourceRecord | None:
        body = html.unescape(body).strip()  # Reddit JSON HTML-escapes text (&gt; &amp; ...)
        if body in SKIP_BODIES or len(body) < MIN_CHARS:
            return None
        if str(author or "").lower() in SKIP_AUTHORS:
            return None
        return SourceRecord(
            source_type=SOURCE_TYPE,
            source_name=SOURCE_NAME,
            url=url,
            review_id=f"reddit:{kind}:{item_id}",
            author=author_hash(str(author or ""), SOURCE_NAME),
            date=_iso(created),
            title=f"r/{sub}: {title}"[:200],
            text=body,
            country="IN",
            city=city,
            scraped_at=now,
            collected_at=now,
            access_method=ACCESS_METHOD,
        )

    records: list[SourceRecord] = []
    post_body = (title + "\n\n" + str(post.get("selftext") or "")).strip()
    rec = make(str(post.get("id")), "post", post_body, post.get("author"), post.get("created_utc"), permalink)
    if rec:
        records.append(rec)

    comments: list[dict] = []
    _walk((payload[1].get("data") or {}).get("children"), comments)
    for comment in comments:
        cid = str(comment.get("id"))
        url = "https://www.reddit.com" + str(comment.get("permalink") or "") if comment.get("permalink") else permalink
        rec = make(cid, "comment", str(comment.get("body") or ""), comment.get("author"), comment.get("created_utc"), url)
        if rec:
            records.append(rec)
    return records


def collect(*, directory: Path | None = None, limit: int | None = None) -> list[SourceRecord]:
    folder = directory or DROP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    files = sorted(folder.glob("*.json"))
    if not files:
        print(f"[reddit_manual] no .json files in {folder}; save thread JSON there first")
        return []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    records: list[SourceRecord] = []
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            rows = _records_from_thread(payload, now)
        except (ValueError, json.JSONDecodeError, KeyError) as exc:
            print(f"[reddit_manual] skip {path.name}: {exc}")
            continue
        print(f"[reddit_manual] {path.name[:50]}: kept={len(rows)}")
        records.extend(rows)
        if limit and len(records) >= limit:
            break
    print(f"[reddit_manual] files={len(files)} records={len(records)}")
    return records[:limit] if limit else records
