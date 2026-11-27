# Sources manifest

> Status checked 2026-11-26. Only public pages and official APIs; no logged-in Urban Company
> pages or app scraping. This file records permission decisions, including the one documented
> exception, so choices are explicit.

| Source | Status | Method | Target volume | Permission / notes |
|---|---|---|---|---|
| Google Play (UC) | collected 1,293 unique | `google-play-scraper`, `lang="en"`, `country="in"` | 1,500 requested; 1,293 after dedupe | Unofficial scraper; ToS risk accepted; modest volume |
| App Store (UC) | 513 unique = 50 RSS (`mosthelpful`) + 463 from owner-captured newest-500 feed (13 blank/too short, 24 duplicate text dropped) | India storefront RSS + owner Excel capture (`uc_app_store_india_all.xlsx`, 2026-11-26, loaded by `connectors/app_store_excel.py`) | 500 | robots `Disallow: /*/rss/*`; one-time capture exception approved by owner, recorded here |
| Reddit | no API credentials; robots.txt disallows crawling | Owner opens shortlisted thread URLs + `/.json` in their own browser and saves the file to `data/raw/reddit_manual/`; `connectors/reddit_manual.py` parses saved files offline (no automated fetching) | ~18 threads (shortlist) | Human capture of public pages; usernames hashed; raw files gitignored. Official API still preferred if credentials are obtained |
| YouTube | collected 584 comments from 15 on-topic videos (~920 quota units) | `search.list` + `commentThreads.list`, top-level comments, `connectors/youtube.py` | 300-800 | Noisy and Hinglish-heavy; ~6% state a rebook yes/no. 2 videos supply 200 comments; one set is about the water-purifier product, not services |
| NSE filings | 4 PDFs verified `application/pdf` (0.5-24.9 MB) | PDF text extraction, keep page numbers | 4 docs | Public shareholder letters/transcripts |
| X / Twitter | robots `Disallow: /` + login wall | excluded | 0 | Do not collect |
| Trustpilot | 403 (AWS WAF) + ToS | skipped | 0 | Not automated |
| Complaint forums (MouthShut etc.) | no verified links yet | manual only after robots/ToS check | 50-150 | Discover + capture by hand |
| Other public conversations | to discover | manual only | TBD | Must pass robots/ToS check |

## Universal rules

- Public pages/official APIs only; check robots + terms; 2-5s between requests.
- India scope (`country=in`); dedupe across regional domains.
- Never fabricate URL, quote, date or rating; use null when unknown.
- `author` is stored for traceability but withheld from public evidence logs.
- Connectors run offline during prep, never in the live request path.

## Current real-data state

`data/seed/real/collected.jsonl` contains **3,413 unique real items** (1,293 Google Play +
513 App Store + 584 YouTube comments + 1,023 Reddit posts/comments) collected 2026-11-26. Raw captures are kept under `data/raw/` and are
gitignored. Author names are hashed with the local `AUTHOR_HASH_SALT`; no usernames are
committed. `snapshot.jsonl` is the deduped, validated, pre-tagged view used by the pipeline.

All 3,413 items were extracted with Anthropic `claude-haiku-5-5`; `fixture_share` is 0.0 in
both `insights.json` and `bias_report.json`.

**Known deviations:** the App Store RSS exposed only one page (50 reviews) for this app on
2026-11-26, so the planned 500 App Store reviews were not available; `mostrecent` returned
an empty feed and `mosthelpful` returned the 50. The App Store RSS ratings are internally
inconsistent (many negative reviews carry 5 stars), so treat rating as metadata, not
sentiment. Play Store review permalinks are unavailable; `review_id` is the traceability key.

The original 24 synthetic fixtures are archived in `data/seed/fixtures/` and remain marked
`fixture: true`; they are only for offline tests and must never be cited as evidence.

**Excel tags not imported:** the owner's Excel theme/sentiment columns are keyword-matched and star-derived, so they are not used as labels. They are a candidate seed for the Phase 6 golden set.

**Scope (owner decision, 2026-11-27):** non-commercial academic project. All sources collected so far are kept, including the unofficial Google Play scraper and the one-time App Store RSS exception; the residual terms-of-service risk is accepted and disclosed. A commercial version would need licensed or first-party data and a legal review of each source (see `deck/deck.md` section 9).
