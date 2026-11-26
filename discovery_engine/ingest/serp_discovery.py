"""SerpApi discovery: candidate *public* URLs only (offline prep, never at runtime).

This finds conversations the direct connectors miss (Reddit threads, complaint
forums, blogs, Quora). It returns URLs + snippets + query provenance. A SERP
snippet is NEVER treated as evidence text: each candidate still has to be captured
from the original page under its own robots/terms, by hand where needed.

    python -m discovery_engine.ingest.serp_discovery account
    python -m discovery_engine.ingest.serp_discovery run --max-searches 16

The key is read from `SERPAPI_KEY` and never printed (errors report the API body,
not the request URL). Every search costs 1 of the monthly quota; identical queries
within SerpApi's cache window are free.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests

from discovery_engine.config import DISCOVERY_DIR

SEARCH_URL = "https://serpapi.com/search.json"
ACCOUNT_URL = "https://serpapi.com/account.json"
CANDIDATES_PATH = DISCOVERY_DIR / "candidates.jsonl"

# Aimed at the evidence gaps: silent leavers, the rebook decision, local alternatives.
QUERIES: tuple[tuple[str, str], ...] = (
    ("silent_leaver", 'site:reddit.com "urban company" stopped using local plumber electrician india'),
    ("silent_leaver", 'site:reddit.com "urban company" switched to local'),
    ("silent_leaver", 'site:reddit.com "urban company" "never again" OR "not booking again"'),
    ("silent_leaver", 'site:reddit.com "urban company" vs snabbit OR pronto OR "local maid"'),
    ("rebook_decision", 'site:reddit.com "urban company" "booked again" OR "second time" OR "rebook"'),
    ("rebook_decision", 'site:reddit.com "urban company" AC service "every year" OR "next time"'),
    ("rebook_decision", 'site:reddit.com "urban company" deep cleaning worth it again'),
    ("local_alternatives", 'site:reddit.com how do you find reliable plumber electrician india local or urban company'),
    ("local_alternatives", 'site:reddit.com home services india whatsapp group neighbours recommend maid plumber'),
    ("city", 'site:reddit.com bangalore "urban company" experience'),
    ("city", 'site:reddit.com mumbai OR pune "urban company" experience'),
    ("city", 'site:reddit.com delhi OR gurgaon OR noida "urban company" experience'),
    ("complaint_forum", '"urban company" complaint review site:mouthshut.com OR site:consumercomplaints.in'),
    ("complaint_forum", '"urban company" "stopped using" OR "will not use again" forum india'),
    ("qa", 'site:quora.com "urban company" worth it or local service provider'),
    ("blog_news", '"urban company" repeat customers why customers do not return home services india'),
)

# Second pass: categories and cities that were thin in the captured Reddit data
# (salon/beauty, pest control, plumber/electrician repeat, subscriptions/AMC, new cities).
TARGETED: tuple[tuple[str, str], ...] = (
    ("cat_salon", 'site:reddit.com "urban company" salon at home experience worth it'),
    ("cat_salon", 'site:reddit.com "urban company" beautician facial at home booked again'),
    ("cat_pest", 'site:reddit.com "urban company" pest control cockroach OR termite experience'),
    ("cat_plumb_elec", 'site:reddit.com "urban company" plumber OR electrician visit charges experience'),
    ("cat_plumb_elec", 'site:reddit.com "urban company" plumber OR electrician "called again" OR "same technician" OR "second visit"'),
    ("cat_plan", 'site:reddit.com "urban company" AMC OR "annual plan" OR membership OR subscription worth it'),
    ("cat_reminder", 'site:reddit.com "urban company" service due again reminder every few months'),
    ("rebook_decision", 'site:reddit.com "urban company" "used them again" OR "booked them again" OR "went back to"'),
    ("city_new", 'site:reddit.com pune "urban company" experience'),
    ("city_new", 'site:reddit.com kolkata "urban company" experience'),
    ("city_new", 'site:reddit.com ahmedabad OR surat OR jaipur OR lucknow "urban company" experience'),
    ("silent_leaver", 'site:reddit.com "urban company" "stopped using" OR "no longer use" OR "went back to local"'),
)

QUERY_SETS = {"initial": QUERIES, "targeted": TARGETED}

INDIA_SUBS = {
    "india", "indianstreetbets", "bangalore", "bengaluru", "mumbai", "pune", "delhi",
    "gurgaon", "noida", "hyderabad", "chennai", "kolkata", "ahmedabad", "indiaspeaks",
    "askindia", "indianfood", "personalfinanceindia", "indiancivicissues", "kerala",
    "india_ask", "askindianwomen", "delhi_ncr", "gurugram", "mumbaiyaar", "chandigarh",
}


class SerpError(RuntimeError):
    pass


def _key() -> str:
    key = os.getenv("SERPAPI_KEY", "").strip()
    if not key:
        raise SerpError("SERPAPI_KEY is not set in .env")
    return key


def _get(url: str, params: dict) -> dict:
    try:
        response = requests.get(url, params={**params, "api_key": _key()}, timeout=60)
    except requests.RequestException as exc:
        raise SerpError(f"network error: {type(exc).__name__}") from None
    if response.status_code == 200:
        return response.json()
    try:
        message = str(response.json().get("error", ""))[:200]
    except ValueError:
        message = ""
    raise SerpError(f"HTTP {response.status_code} {message}")


def account() -> dict:
    info = _get(ACCOUNT_URL, {})
    left = info.get("total_searches_left")
    print(
        f"[serp] plan={info.get('plan_name')} used_this_month={info.get('this_month_usage')} "
        f"left={left} hourly_limit={info.get('account_rate_limit_per_hour')}"
    )
    return info


def _classify(url: str) -> tuple[str, str | None, str]:
    """-> (domain, subreddit, capture_route)."""
    host = (urlparse(url).netloc or "").lower().removeprefix("www.")
    sub = None
    match = re.search(r"reddit\.com/r/([^/]+)", url, re.I)
    if match:
        sub = match.group(1).lower()
    if "reddit.com" in host:
        route = "manual-paste (no Reddit API; web access blocked)"
    elif "quora.com" in host:
        route = "manual-review (check terms before quoting)"
    elif "youtube.com" in host or "youtu.be" in host:
        route = "youtube-api (get video id; comments via Data API)"
    elif any(token in host for token in ("mouthshut", "consumercomplaints", "complaintboard", "trustpilot")):
        route = "manual-after-robots-check (Trustpilot excluded)" if "trustpilot" in host else "manual-after-robots-check"
    else:
        route = "manual-after-robots-check"
    return host, sub, route


def run(*, max_searches: int, query_set: str = "initial", delay_s: float = 2.0) -> int:
    info = account()
    left = int(info.get("total_searches_left") or 0)
    queries = QUERY_SETS[query_set]
    budget = min(max_searches, left, len(queries))
    if budget <= 0:
        print("[serp] no search budget; nothing to do")
        return 0
    print(f"[serp] running {budget} searches from set={query_set} (cap {max_searches}, quota left {left})")

    DISCOVERY_DIR.mkdir(parents=True, exist_ok=True)
    existing: set[str] = set()
    if CANDIDATES_PATH.exists():
        with CANDIDATES_PATH.open("r", encoding="utf-8") as handle:
            existing = {json.loads(line)["url"] for line in handle if line.strip()}

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new_rows: list[dict] = []
    used = 0
    for purpose, query in queries[:budget]:
        try:
            data = _get(
                SEARCH_URL,
                {"engine": "google", "q": query, "gl": "in", "hl": "en", "num": 10},
            )
        except SerpError as exc:
            print(f"[serp] search failed ({purpose}): {exc}")
            break
        used += 1
        search_id = (data.get("search_metadata") or {}).get("id")
        results = data.get("organic_results") or []
        kept = 0
        for rank, item in enumerate(results, start=1):
            url = item.get("link")
            if not url or url in existing:
                continue
            host, sub, route = _classify(url)
            existing.add(url)
            kept += 1
            new_rows.append(
                {
                    "purpose": purpose,
                    "query": query,
                    "engine": "google",
                    "rank": rank,
                    "url": url,
                    "title": item.get("title"),
                    "snippet": item.get("snippet"),
                    "domain": host,
                    "subreddit": sub,
                    "india_sub": (sub in INDIA_SUBS) if sub else None,
                    "capture_route": route,
                    "retrieved_at": now,
                    "serpapi_search_id": search_id,
                    "status": "candidate",
                }
            )
        print(f"[serp] {purpose:18} results={len(results):2} new={kept:2}")
        time.sleep(delay_s)

    with CANDIDATES_PATH.open("a", encoding="utf-8") as handle:
        for row in new_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"[serp] searches_used={used} new_candidates={len(new_rows)} -> {CANDIDATES_PATH}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SerpApi candidate-URL discovery (offline)")
    parser.add_argument("stage", choices=["account", "run"])
    parser.add_argument("--max-searches", type=int, default=16)
    parser.add_argument("--set", dest="query_set", choices=sorted(QUERY_SETS), default="initial")
    args = parser.parse_args(argv)
    try:
        if args.stage == "account":
            account()
            return 0
        return run(max_searches=args.max_searches, query_set=args.query_set)
    except SerpError as exc:
        print(f"[serp] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
