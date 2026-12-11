Historical plan for the discovery engine build. The decision log is the current record.

# Implementation Plan â€” Urban Company Repeat Booking (90 Days)

> **Status:** DRAFT v0.3 â€” Phases 0-4 implemented and run end to end on 1,343 real public reviews (Claude Haiku extraction, fastembed embeddings, clusters, quantify, bias). Phases 5-10 pending.
> **Source of truth:** `problem_statement.md`.
> **Scope for this version:** software only (Discovery Engine + MVP plumbing, data pipeline, deployment, evidence/eval code). PM artefacts (research, deck, problem definition) are stubbed and revisited after the software works.

---

## 1. Decisions locked

| Decision | Choice |
|---|---|
| Stack | Python 3.11 + Streamlit |
| LLM | **Anthropic Claude** by default (`LLM_PROVIDER=anthropic`). Extraction = `claude-haiku-5-5`; reasoning/labels/answers = `claude-sonnet-5-5`. Groq (`openai/gpt-oss-20b/120b`) remains a supported fallback |
| Embeddings | **Corpus (offline, current):** `intfloat/multilingual-e5-large` (1,024-dim, fastembed ONNX, 2.1 GB; see `docs/decision_log.md` D1). **Earlier choice:** `paraphrase-multilingual-MiniLM-L12-v2` (384-dim), picked so the Render runtime could embed queries in the same space. **OPEN:** e5-large does not fit the 512 MB free tier, so live query embedding needs a decision (pre-embed queries offline, revert runtime to MiniLM, or a bigger plan) |
| Data | Curated public seed snapshot **committed to repo** + optional public-source connectors |
| MVP form | Derive from discovery evidence (planning-companion is leading candidate, not locked) |
| Hosting | **Render free tier**, two separate web services (engine + MVP) |
| Scope now | Software only; research feedback loop planned (see Â§10) |

---

## 2. Why these choices (constraints they satisfy)

- **Claude (default) with Groq fallback**: reliable structured tool output for high-volume extraction; Claude avoids the free-tier daily token cap. A provider switch keeps the same schema, cache, and pipeline.
- **multilingual MiniLM embeddings (local)**: 50-language coverage (including Hindi/Hinglish), no extra API key, and cheap. Corpus embeddings are precomputed/committed with `sentence-transformers` offline; runtime query embedding uses `fastembed` (ONNX) with the same model, so Render never installs torch. The originally planned e5-small is not in fastembed's supported list, so using it would split corpus/runtime vector spaces.
- **Split requirements**: `requirements.txt` is runtime-only (Render); `requirements-prep.txt` adds heavy offline tooling (sentence-transformers, clustering, scrapers).
- **Committed seed snapshot**: Render free has an **ephemeral filesystem** and cold starts; mentors must get a working result on first load without live scraping. Connectors remain available but feed *into* a snapshot, not the live request path.
- **Two Streamlit services on Render**: satisfies "two separate public URLs". Same repo, different start commands.
- **No authenticated UC calls**: ingestion only touches the public whitelist in Â§4.

**Render free-tier implications to design around:** app sleeps after inactivity (~50s cold start), 512 MB RAM / 0.1 CPU, ephemeral disk, no persistent disk. Therefore: no runtime DB requirement, no on-the-fly model downloads, all derived artifacts (processed JSONL, embeddings, clusters, golden set) committed under `data/`.

---

## 3. Repo structure (software)

```
urban-company-repeat-booking-ai/
â”œâ”€â”€ README.md
â”œâ”€â”€ problem_statement.md
â”œâ”€â”€ docs/engine_build_plan.md
â”œâ”€â”€ render.yaml                     # two free web services
â”œâ”€â”€ requirements.txt                # runtime only (Render installs this)
â”œâ”€â”€ requirements-prep.txt           # offline prep: embeddings, clustering, scrapers
â”œâ”€â”€ .env.example                    # GROQ_API_KEY, SERPAPI_KEY, model names
â”œâ”€â”€ discovery_engine/
â”‚   â”œâ”€â”€ config.py                   # env, model, paths, prompt versions
â”‚   â”œâ”€â”€ llm/
â”‚   â”‚   â”œâ”€â”€ groq_client.py          # retries, rate-limit backoff, JSON mode
â”‚   â”‚   â””â”€â”€ cache.py                # hash-keyed response cache (gitignored)
â”‚   â”œâ”€â”€ ingest/
â”‚   â”‚   â”œâ”€â”€ records.py              # SourceRecord model (shared collector schema)
â”‚   â”‚   â”œâ”€â”€ snapshot_loader.py      # reads committed seed snapshot
â”‚   â”‚   â”œâ”€â”€ collect.py              # run enabled collectors -> merged CSV + JSON
â”‚   â”‚   â”œâ”€â”€ verify_sources.py       # URL/robots status report
â”‚   â”‚   â”œâ”€â”€ theme_pretag.py         # seed theme_tags (cancellations, refunds, ...)
â”‚   â”‚   â””â”€â”€ connectors/             # optional public-source pullers
â”‚   â”‚       â”œâ”€â”€ play_store.py
â”‚   â”‚       â”œâ”€â”€ app_store.py
â”‚   â”‚       â”œâ”€â”€ reddit.py
â”‚   â”‚       â”œâ”€â”€ youtube.py
â”‚   â”‚       â”œâ”€â”€ web_forums.py
â”‚   â”‚       â””â”€â”€ serp_discovery.py   # SerpApi: candidate URLs only (discovery)
â”‚   â”œâ”€â”€ extract/
â”‚   â”‚   â”œâ”€â”€ schema.py               # pydantic extraction schema
â”‚   â”‚   â””â”€â”€ extractor.py            # Groq batched extraction -> JSONL
â”‚   â”œâ”€â”€ cluster/
â”‚   â”‚   â”œâ”€â”€ embed.py                # multilingual MiniLM embeddings (corpus + queries)
â”‚   â”‚   â””â”€â”€ cluster.py              # KMeans + label candidates
â”‚   â”œâ”€â”€ quantify/
â”‚   â”‚   â””â”€â”€ counts.py               # code-based shares, cross-tabs, base rates
â”‚   â”œâ”€â”€ bias/
â”‚   â”‚   â””â”€â”€ sampling.py             # source weights, silent-leaver proxies
â”‚   â”œâ”€â”€ query/
â”‚   â”‚   â””â”€â”€ rag.py                  # retrieve over cached embeddings + Groq answer
â”‚   â”œâ”€â”€ eval/
â”‚   â”‚   â”œâ”€â”€ golden_set.jsonl        # ~20 hand-labelled items
â”‚   â”‚   â””â”€â”€ evaluate.py             # accuracy, macro-F1, Cohen's kappa, failures
â”‚   â”œâ”€â”€ app/
â”‚   â”‚   â””â”€â”€ engine_app.py           # Streamlit: insights, bias banner, Q&A
â”‚   â””â”€â”€ data/
â”‚       â”œâ”€â”€ sources_manifest.md     # per-source links, method, volume, date, permission note
â”‚       â”œâ”€â”€ discovery/              # SerpApi candidate URLs + raw responses (prep only)
â”‚       â”œâ”€â”€ seed/                   # raw curated public items (committed, each with url + collected_at)
â”‚       â”œâ”€â”€ processed/              # extracted JSONL (committed)
â”‚       â”œâ”€â”€ embeddings/             # .npy + id map (committed)
â”‚       â””â”€â”€ clusters/               # cluster labels + theme map (committed)
â”œâ”€â”€ mvp/
â”‚   â”œâ”€â”€ app/mvp_app.py              # Streamlit (form decided post-discovery)
â”‚   â”œâ”€â”€ logic/                      # recommendation/planning logic
â”‚   â””â”€â”€ tests/
â”œâ”€â”€ research/                       # stubs now: screener, guide, notes, synthesis
â”œâ”€â”€ evidence_log/AI_Evidence_Log.md # generated from eval + rejection log
â””â”€â”€ deck/outline.md                 # later
```

---

## 4. Sources and collector layer

### 4.1 Verified source status (checked 2026-11-25)

| Source | Status | Method | Target | Notes |
|---|---|---|---|---|
| Google Play (UC) | collected 1,293 unique | `google-play-scraper`, `lang="en"`, `country="in"` | 1,500 requested | Unofficial scraper; ToS risk; modest volume |
| App Store (UC) | collected 50 unique; RSS caps at one page | India RSS, `sortby=mosthelpful`; `mostrecent` empty | 50 | robots `Disallow: /*/rss/*`; one-time capture accepted by me and documented |
| Reddit | âš ï¸ web blocked; robots unusable | official API (PRAW + OAuth) | 300â€“500 | Needs client id/secret; India city subs |
| YouTube | âœ… via Data API v3 | `commentThreads.list` on selected videos | 300â€“800 | Needs API key/quota; search page is not the API |
| NSE filings | âœ… 4 PDFs verified `application/pdf` (0.5â€“24.9 MB) | PDF text extraction, keep page numbers | 4 docs | Public shareholder letters/transcripts |
| X / Twitter | âŒ robots `Disallow: /` + login wall | excluded | 0 | Do not collect |
| Trustpilot | âŒ 403 (AWS WAF) + ToS | skipped | 0 | Not automated |
| Complaint forums (MouthShut etc.) | âš ï¸ no verified links yet | manual only after robots/ToS check | 50â€“150 | Discover + capture by hand |
| Other public conversations | âš ï¸ to discover | manual only | TBD | Must pass robots/ToS check |

**Universal rules:** public pages/official APIs only; check robots + terms; 2â€“5 s between requests; India scope (`country=in`); dedupe across regional domains; never fabricate URL/quote/date; null when unknown.

**Documented exception:** the App Store RSS (`itunes.apple.com/in/rss/...`) is robots-disallowed; I accepted a one-time capture. On 2026-11-26 the India feed exposed only one page of 50 reviews (`mostrecent` returned an empty feed; `mosthelpful` returned 50), so the effective App Store volume is 50, not 500. This is recorded in `sources_manifest.md` so the decision is explicit, not hidden.

### 4.2 Raw collector output schema (pre-LLM)

`source_type, source_name, url, review_id, author, date, rating, title, text, country, language, service_category, city, scraped_at` plus provenance `collected_at, access_method`.

- Output format: CSV **and** JSON under `data/seed/`.
- `author` is stored for traceability but **withheld from any public evidence log**.
- One collector module per source; connectors run **offline during prep**, never in the live request path.

### 4.3 Collector build tasks

1. One module per source under `ingest/connectors/`, shared output schema + `SourceRecord` pydantic model.
2. URL/robots verification script with a source-status report (initial run already done â€” see Â§4.1).
3. Merge script: run enabled collectors â†’ one CSV + one JSON, with `--source` and `--limit`.
4. Dedup (review id first, then normalized URL+text hash), 2â€“5 s rate limit, retries, structured logging.
5. Theme pre-tagging step (`cancellations, refunds, professional_behaviour, support, pricing`) that seeds `theme_tags` for the LLM layer.
6. Optional SerpApi discovery run (capped) â†’ `data/discovery/candidates.jsonl` (URLs + snippets + query provenance only).

### 4.4 Data flow

`collectors / manual capture â†’ data/seed/*.jsonl|csv â†’ LLM extraction (fixed schema) â†’ data/processed/extractions.jsonl â†’ clustering/quantify/bias â†’ app`

No authenticated UC endpoints, no app scraping, no runtime crawling.

### 4.5 SerpApi discovery (optional, offline only)

- **Purpose:** find candidate *public* conversations that direct source search misses â€” city-specific Reddit/forum threads, YouTube video IDs, blog/news discussions. Not a bulk review extractor.
- **Engines:** `google` / `bing` for discovery; `youtube` only to get video IDs (comments fetched later via the YouTube Data API); optionally `google_play` but direct Play access already covers us.
- **Parameter quirk (verified 2026-11-25):** `google` uses `q=...`; `youtube` uses `search_query=...` (passing `q` returns HTTP 400). YouTube results are under `video_results` (use `link` to extract video IDs).
- **Smoke test:** `google` â†’ 9 organic results (Reddit threads); `youtube` â†’ 8 video results. ~2 successful searches used.
- **Filtering:** Google discovery returned non-India subreddits (e.g. r/askSingapore); restrict queries/result filtering to India city subs and India-relevant sources.
- **Budget:** free tier 250 searches/mo, 50/hr. Every request = 1 search; pagination costs extra; identical queries within the cache window are free.
- **Allocation (of 250):** spend ~60â€“80 on initial discovery, keep **â‰¥150 in reserve** for reruns/expansion:
  - City discovery (6 cities Ã— ~3): ~18
  - Behaviour/topic queries (rebook, switch-to-local, refund, pricing, support, reminders): ~20
  - YouTube video-ID discovery: ~10
  - Complaint-forum discovery: ~8
  - Category-specific (AC, deep clean, plumber, salon): ~8
- **Never** spend searches on Play/App Store/NSE (direct access already) or on X/Trustpilot (blocked).
- **Stored per candidate:** `query, engine, url, title, snippet, retrieved_at, serpapi_search_id`.
- **Then** fetch/capture from the original public page per its robots/ToS; never treat a SERP snippet as the review text.
- **Never** used to reach X/Trustpilot or any robots-disallowed source, and **never** called at runtime.
- **Key:** `SERPAPI_KEY` in local `.env` only (offline prep); not needed on Render.

---

## 5. Discovery engine â€” pipeline

### 5.1 Stage flow
`seed snapshot -> extract (Claude/Groq) -> embed+cluster (offline) -> quantify (code) -> bias labels -> Streamlit UI / RAG`

### 5.2 Extraction schema (`pydantic`)

Fields: `source, url, date, city, category, tenure, journey_stage, stated_reason, behaviour, unmet_need, intent_to_rebook, emotion, verbatim, confidence, theme_tags`.

- The provider-neutral client uses **tool-forced structured output**: Claude `claude-haiku-5-5` for bulk extraction and `claude-sonnet-5-5` for labels/answers; Groq `openai/gpt-oss-20b/120b` is a fallback with JSON schema mode.
- Batching + concurrency capped for provider rate limits (RPM/TPM); exponential backoff on 429.
- **Cache** keyed by `sha256(verbatim + prompt_version + model)` so reruns are free and reproducible.
- Every record stores `prompt_version` and `model` for auditability.

### 5.3 Clustering (offline)
- Embed verbatims with multilingual MiniLM â†’ `data/embeddings/`.
- KMeans clusters; generate candidate theme names via the reasoning model (one call per cluster, cached).
- Human merges/splits; final `theme_map.json` committed.

### 5.4 Quantification (code, not LLM)
- Theme shares, per-category/city/tenure cross-tabs, base rates by source.
- Outputs computed **at build time** and committed as JSON so the live app is deterministic and fast.

### 5.5 Bias handling (visible in app)
- **Source-mix banner** with negative-source overrepresentation flag.
- **Silent-leaver proxy**: switching-to-local-provider / "found someone local" mentions, treated as labelled proxies with explicit uncertainty.
- Each insight card shows: evidence count, confidence, source mix, proxy flag.

### 5.6 Query layer (RAG)
- Embed user question with `fastembed` (ONNX) using the same multilingual MiniLM model â†’ cosine top-k over cached embeddings â†’ Groq synthesises answer **with citations (url + verbatim)** and a confidence note.
- Guardrail: if retrieval is weak, say "insufficient evidence" instead of inventing.

### 5.7 Golden set & evaluation
- ~20 hand-labelled items (same schema) across sources/categories.
- Report: per-field accuracy, macro-F1 (`stated_reason`, `behaviour`), Cohen's Îº (themes), and a **failure list** with reason codes.
- `eval/evaluate.py` regenerates `evidence_log/AI_Evidence_Log.md` sections automatically.

---

## 6. Deploy on Render (free)

`render.yaml` defines two services from this repo:

1. **engine** â€” `streamlit run discovery_engine/app/engine_app.py --server.port $PORT --server.address 0.0.0.0`
2. **mvp** â€” `streamlit run mvp/app/mvp_app.py --server.port $PORT --server.address 0.0.0.0`

- `GROQ_API_KEY` set as a Render env var (never committed).
- Corpus embeddings/processed data are committed; `fastembed` (ONNX, no torch) lazy-loads multilingual MiniLM (~220 MB quantized) on first query, not at boot.
- Cold-start note added to README so mentors wait/refresh.
- If 512 MB is still tight, fall back to keyword/BM25 query retrieval (embeddings remain offline-only for clustering); documented as a switch, not a rebuild.

**Acceptance:** both URLs load unauthenticated, engine shows insights without a live crawl, no write/booking/messaging calls exist.

---

## 7. MVP (deferred form, build after discovery)

- Form locked **after** evidence + (later) research; leading candidate: AI home-care **planning companion** (need recognition + "what to do next"), advice-only.
- Hard rules baked into code: no booking, no messaging, no account action, no UC scraping; inputs only from user + public info; visible disclaimer.
- Architecture: Streamlit UI â†’ planning logic â†’ Groq with fixed output contract â†’ citations.
- Deployed as the second Render URL; a stranger can finish a real task unaided.

---

## 8. Part 7â€“8 (software hooks now, content later)

- **Telemetry hooks**: log suggestion shown/accepted/ignored (anonymised) to compute over-nudge rate and tool-choice accuracy.
- **Tool-choice accuracy**: define the intended tool/step per scenario; compare agent selection in test logs.
- **Anti-over-nudge guardrail**: flag suggestions when need is unconfirmed; measure user-reported relevance.
- Risk register stubbed in `evidence_log` for later expansion.

---

## 9. Milestones

| Phase | Output |
|---|---|
| 0 | Repo scaffold, `config.py`, provider client + cache, `.env.example`, `render.yaml` |
| 1 | Curated seed snapshot + pydantic schema |
| 2 | LLM extraction -> committed `processed/` JSONL |
| 3 | Offline embeddings + clusters + theme map |
| 4 | Quantify + bias modules (build-time JSON) |
| 5 | Streamlit engine app (insights, banner, Q&A) |
| 6 | Golden set + `evaluate.py` + evidence_log generator |
| 7 | Deploy engine to Render |
| 8 | Derive MVP form from evidence â†’ build â†’ deploy |
| 9 | Testing hooks + (later) research feedback loop |
| 10 | Expand `docs/engine_build_plan.md` to cover research/deck/metrics |

---

## 10. Should research feed back into the build? (recommendation)

**Yes â€” plan for it now, even though it runs later.** Recommended loop:

1. Interviews are coded with the **same extraction schema** and stored as a distinct source `primary_research` (anonymised, no personal docs).
2. Re-run theme comparison: engine themes vs interview themes â†’ mark **validated / challenged / new**.
3. Feed results back into: (a) cluster/theme map, (b) MVP logic and copy, (c) success metrics and guardrail thresholds.
4. Record every change in the evidence log ("what research changed and why").

This keeps primary research as a *test* of the engine (as the brief requires) rather than a separate narrative, and gives mentors a visible loop. I'll wire the `primary_research` source path and stub the comparison view in this build so it's ready when interview data exists.

---

## 11. Remaining open items

1. Provide the **Anthropic API key** (`CLAUDE_API_KEY`) via Render env var / local `.env`; extraction uses `claude-haiku-5-5`, labels/answers `claude-sonnet-5-5`. Groq remains a fallback.
2. Add **`SERPAPI_KEY`** to local `.env` (discovery only) and confirm the discovery search budget (~50â€“100 searches).
3. Seed data: Phases 0-4 now use `data/seed/real/collected.jsonl` (1,343 real public reviews, `fixture_share=0.0`). The 24 synthetic fixtures are archived under `data/seed/fixtures/` for tests only.
4. Confirm multilingual MiniLM runtime footprint on Render (fastembed ONNX, ~220 MB quantized); keep BM25 fallback if tight.
5. GitHub repo access for Render auto-deploy.

---

## 12. Definition of done (software milestone)

- [ ] Engine and MVP both deploy on Render free, publicly reachable, two URLs
- [ ] Engine runs from committed snapshot with no live crawl required
- [ ] Golden-set report generated with agreement + failure list
- [ ] Bias banner + per-insight confidence/proxy flags visible
- [ ] No booking/messaging/account/scrape calls in code
- [ ] Evidence log auto-generated sections populated
