# Seed snapshot

- `real/collected.jsonl` is the curated real seed produced by
  `python -m discovery_engine.ingest.collect`. `snapshot.jsonl` is generated from it by
  `python -m discovery_engine.pipeline seed` (deduped, validated, theme pre-tagged).
- **Current contents are real public data**: 1,343 unique reviews (1,293 Google Play +
  50 App Store), collected 2026-11-26. `fixture_share` is 0.0.
- `fixtures/reviews.jsonl` keeps the original 24 synthetic fixture rows. They are marked
  `fixture: true`, use `fixture://` URLs and are only for offline tests; never cite them
  as evidence. Use `--fixtures` to run the pipeline against them.
- Real items carry a real public `url`, `date`, `collected_at`, and `access_method`. Do not
  fabricate URLs, quotes, dates or ratings. `author` is hashed for internal traceability
  and must stay withheld from public evidence logs.
- Required shape: see `discovery_engine/ingest/records.py` (section 4.2 of
  `docs/engine_build_plan.md`).
