"""Re-runnable source-access check: fetch each site's robots.txt and test the exact
kind of URL we would need, then write a dated evidence file for the deck/Evidence Log.

    python -m discovery_engine.ingest.verify_sources

Only `robots.txt` files are fetched (that is what they are for). No content pages are
requested. Result: `evidence_log/source_access_log.md` + `.json`.

Scope of the proof: this records what robots.txt says about *crawler* access on the
date checked. It does not assert anything about a site's terms of service beyond what
is stated in the "other notes" column, which comes from earlier manual checks.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.robotparser import RobotFileParser

import requests

from discovery_engine.config import REPO_ROOT

UA = {"User-Agent": "uc-discovery/0.1 (research robots.txt check)"}
OUT_MD = REPO_ROOT / "evidence_log" / "source_access_log.md"
OUT_JSON = REPO_ROOT / "evidence_log" / "source_access_log.json"

# name, robots url, representative URL we would need, how we actually collected, other notes
SITES = [
    (
        "Reddit",
        "https://www.reddit.com/robots.txt",
        "https://www.reddit.com/r/hyderabad/comments/1qzw2dx/the_labor_situation_in_hyderabad_is_scary/.json",
        "No scraping. Thread URLs found via SerpApi (URLs only); owner saves each thread's public page from their own browser; files parsed offline.",
        "No Reddit API credentials were obtained.",
    ),
    (
        "X / Twitter",
        "https://x.com/robots.txt",
        "https://x.com/search?q=urban%20company",
        "Excluded. Nothing collected.",
        "Login wall noted in earlier manual check (2026-11-25).",
    ),
    (
        "Trustpilot",
        "https://www.trustpilot.com/robots.txt",
        "https://www.trustpilot.com/review/urbancompany.com",
        "Excluded. Nothing collected.",
        "HTTP 403 from its bot protection observed on 2026-11-25 (earlier check; not re-tested).",
    ),
    (
        "Apple App Store RSS",
        "https://itunes.apple.com/robots.txt",
        "https://itunes.apple.com/in/rss/customerreviews/page=1/id=1032480595/sortby=mosthelpful/json",
        "50 reviews fetched once (documented owner-approved exception, slow single pass). A further 463 reviews were captured by the owner into a spreadsheet by hand.",
        "Exception recorded in sources_manifest.md.",
    ),
    (
        "Google Play (app page)",
        "https://play.google.com/robots.txt",
        "https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&showAllReviews=true",
        "1,293 reviews collected with the unofficial `google-play-scraper` library, 2.5-4.5 s between requests. Google offers no official API for reading another app's reviews.",
        "Not an official route. robots.txt allows the app page but disallows a legacy /store/getreviews endpoint and is silent on the internal endpoint the library uses (as far as we know). Terms-of-service risk accepted by the owner and disclosed.",
    ),
    (
        "Quora",
        "https://www.quora.com/robots.txt",
        "https://www.quora.com/Is-Urban-Company-worth-it",
        "Not collected. Candidates only surfaced via SerpApi.",
        "robots.txt blocks everything except a short Allow list of paths; terms not reviewed, so manual-review-only.",
    ),
    (
        "Facebook",
        "https://www.facebook.com/robots.txt",
        "https://www.facebook.com/groups/example/posts/1",
        "Not collected.",
        "Login-walled content.",
    ),
    (
        "YouTube (website)",
        "https://www.youtube.com/robots.txt",
        "https://www.youtube.com/results?search_query=urban+company",
        "Website not crawled. Comments collected through the official YouTube Data API v3 with an API key.",
        "API use is governed by the API terms, not robots.txt.",
    ),
    (
        "MouthShut",
        "https://www.mouthshut.com/robots.txt",
        "https://www.mouthshut.com/product-reviews/Urban-Company-reviews-925965005",
        "Not collected. robots.txt permits, but terms are unread or grey.",
        "Terms unread: published terms page returned HTTP 403 to a script (see terms_review.md).",
    ),
    (
        "ConsumerComplaints.in",
        "https://www.consumercomplaints.in/robots.txt",
        "https://www.consumercomplaints.in/urban-company-b123456",
        "Not collected. robots.txt permits, but terms are unread or grey.",
        "Terms read 2026-11-27: no scraping clause, but \"personal use only\" and a user-information copying clause (see terms_review.md); treated as grey, not collected.",
    ),
]


def _root_rule(text: str) -> str | None:
    """The `Disallow: /` line under `User-agent: *`, if present (a blanket block)."""
    agent_star = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.lower().startswith("user-agent:"):
            agent_star = line.split(":", 1)[1].strip() == "*"
        elif agent_star and line.lower().replace(" ", "") == "disallow:/":
            return "User-agent: *  ->  Disallow: /"
    return None


def main() -> int:
    checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows = []
    for name, robots_url, test_url, method, notes in SITES:
        entry = {
            "site": name, "robots_url": robots_url, "tested_url": test_url,
            "how_we_collected": method, "other_notes": notes,
            "robots_http_status": None, "crawler_allowed": None, "blanket_block": None,
        }
        try:
            response = requests.get(robots_url, headers=UA, timeout=20)
            entry["robots_http_status"] = response.status_code
            if response.status_code == 200:
                parser = RobotFileParser()
                parser.parse(response.text.splitlines())
                entry["crawler_allowed"] = parser.can_fetch("*", test_url)
                entry["blanket_block"] = _root_rule(response.text)
        except requests.RequestException as exc:
            entry["robots_http_status"] = f"error: {type(exc).__name__}"
        rows.append(entry)
        print(f"[verify] {name:22} http={entry['robots_http_status']} allowed_for_crawlers={entry['crawler_allowed']}")

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps({"checked_at": checked_at, "sites": rows}, indent=2), encoding="utf-8")

    def verdict(row: dict) -> str:
        if row["crawler_allowed"] is True:
            return "Allowed"
        if row["crawler_allowed"] is False:
            return "**Disallowed**"
        return "Unknown"

    lines = [
        "# Source access log",
        "",
        f"Checked: **{checked_at}**. Reproduce: `python -m discovery_engine.ingest.verify_sources`.",
        "",
        "Only each site's `robots.txt` was fetched. The test URL is the kind of page we would have needed. "
        "\"Crawler access\" = what `robots.txt` says for `User-agent: *` (Python `urllib.robotparser`).",
        "",
        "| Site | robots.txt | Crawler access to the page we needed | Blanket rule | What we did instead | Other notes |",
        "|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['site']} | HTTP {row['robots_http_status']} | {verdict(row)} | "
            f"{('`' + row['blanket_block'] + '`') if row['blanket_block'] else '-'} | "
            f"{row['how_we_collected']} | {row['other_notes']} |"
        )
    lines += [
        "",
        "## Reading this",
        "",
        "- Where `robots.txt` disallows crawling, **no script requested those pages**. Evidence was captured by a person or through an official API.",
        "- The Reddit `.json` form of a thread is covered by the same `Disallow: /` rule, so it is also not fetched by code.",
        "- \"Allowed\" in robots.txt is not blanket permission: terms are reviewed separately before any capture.",
        "- Every row in the \"Other notes\" column that cites an earlier check was not re-tested on the date above.",
        "",
    ]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"[verify] wrote {OUT_MD} and {OUT_JSON.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
