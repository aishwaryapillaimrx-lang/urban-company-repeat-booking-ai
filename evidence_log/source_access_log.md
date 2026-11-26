# Source access log

Checked: **2026-11-26 20:32 UTC**. Reproduce: `python -m discovery_engine.ingest.verify_sources`.

Only each site's `robots.txt` was fetched. The test URL is the kind of page we would have needed. "Crawler access" = what `robots.txt` says for `User-agent: *` (Python `urllib.robotparser`).

| Site | robots.txt | Crawler access to the page we needed | Blanket rule | What we did instead | Other notes |
|---|---|---|---|---|---|
| Reddit | HTTP 200 | **Disallowed** | `User-agent: *  ->  Disallow: /` | No scraping. Thread URLs found via SerpApi (URLs only); owner saves each thread's public page from their own browser; files parsed offline. | No Reddit API credentials were obtained. |
| X / Twitter | HTTP 200 | **Disallowed** | `User-agent: *  ->  Disallow: /` | Excluded. Nothing collected. | Login wall noted in earlier manual check (2026-11-25). |
| Trustpilot | HTTP 200 | **Disallowed** | `User-agent: *  ->  Disallow: /` | Excluded. Nothing collected. | HTTP 403 from its bot protection observed on 2026-11-25 (earlier check; not re-tested). |
| Apple App Store RSS | HTTP 200 | **Disallowed** | - | 50 reviews fetched once (documented owner-approved exception, slow single pass). A further 463 reviews were captured by the owner into a spreadsheet by hand. | Exception recorded in sources_manifest.md. |
| Google Play (app page) | HTTP 200 | Allowed | - | 1,293 reviews collected with the unofficial `google-play-scraper` library, 2.5-4.5 s between requests. Google offers no official API for reading another app's reviews. | Not an official route. robots.txt allows the app page but disallows a legacy /store/getreviews endpoint and is silent on the internal endpoint the library uses (as far as we know). Terms-of-service risk accepted by the owner and disclosed. |
| Quora | HTTP 200 | **Disallowed** | `User-agent: *  ->  Disallow: /` | Not collected. Candidates only surfaced via SerpApi. | robots.txt blocks everything except a short Allow list of paths; terms not reviewed, so manual-review-only. |
| Facebook | HTTP 200 | **Disallowed** | `User-agent: *  ->  Disallow: /` | Not collected. | Login-walled content. |
| YouTube (website) | HTTP 200 | **Disallowed** | - | Website not crawled. Comments collected through the official YouTube Data API v3 with an API key. | API use is governed by the API terms, not robots.txt. |
| MouthShut | HTTP 200 | Allowed | - | Not collected. robots.txt permits, but terms are unread or grey. | Terms unread: published terms page returned HTTP 403 to a script (see terms_review.md). |
| ConsumerComplaints.in | HTTP 200 | Allowed | - | Not collected. robots.txt permits, but terms are unread or grey. | Terms read 2026-11-27: no scraping clause, but "personal use only" and a user-information copying clause (see terms_review.md); treated as grey, not collected. |

## Reading this

- Where `robots.txt` disallows crawling, **no script requested those pages**. Evidence was captured by a person or through an official API.
- The Reddit `.json` form of a thread is covered by the same `Disallow: /` rule, so it is also not fetched by code.
- "Allowed" in robots.txt is not blanket permission: terms are reviewed separately before any capture.
- Every row in the "Other notes" column that cites an earlier check was not re-tested on the date above.
