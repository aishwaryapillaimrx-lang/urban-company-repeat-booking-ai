# urban-company-repeat-booking-ai

AI discovery engine and MVP that finds why Urban Company customers don't book again within
90 days, using public reviews, forums and social conversations.

Plan: `implementation.md`. Source of truth: `problem_statement.md`.

## Current status (Phases 0-4)

- Phase 0: repo scaffold, `config.py`, provider-aware LLM client + cache, `.env.example`, `render.yaml`
- Phase 1: shared `SourceRecord` schema, seed snapshot loader, theme pre-tagging
- Phase 2: fixed extraction schema + LLM structured-output extractor -> `data/processed/extractions.jsonl`
- Phase 3: multilingual embeddings + clustering -> `data/embeddings/`, `data/clusters/theme_map.json`
- Phase 4: code-based quantification + bias labels -> `data/processed/insights.json`, `bias_report.json`

The committed seed is now **real public data**: 1,343 unique reviews (1,293 Google Play +
50 App Store), all extracted with Claude Haiku 5.5. `fixture_share` is 0.0. Read
`discovery_engine/data/sources_manifest.md` for source permissions and the App Store
50-review cap. Phases 5-10 (MVP screens, RAG answers, golden set, deployment polish) remain.

## Quickstart (Python 3.11)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-prep.txt   # local prep; Render only needs requirements.txt
Copy-Item .env.example .env            # then set CLAUDE_API_KEY / SERPAPI_KEY
python -m discovery_engine.pipeline all --offline
```

Run with the configured LLM provider (defaults to Claude when `LLM_PROVIDER=anthropic`):

```powershell
python -m discovery_engine.pipeline all
```

Useful flags: `--embed-backend sentence-transformers|fastembed|hash`, `--no-llm-labels`
(LLM cluster naming is on by default). Set `LLM_PROVIDER=groq` to use the Groq fallback.
Individual stages: `seed`, `extract`, `embed`, `cluster`, `quantify`, `bias`.

## Layout

```
discovery_engine/
  config.py            paths, models, limits
  llm/                 provider clients (Claude/Groq) + hash-keyed cache
  ingest/              SourceRecord, snapshot loader, theme pre-tags, connector stubs
  extract/             pydantic schema + extractor (LLM, heuristic fallback)
  cluster/             embeddings (sentence-transformers/fastembed/hash) + clustering
  quantify/            code-based shares, cross-tabs, base rates
  bias/                source mix, loud-complainer skew, silent-leaver proxies
  app/                 Streamlit engine shell
  data/                committed seed, processed, embeddings, clusters, manifest
mvp/                   Streamlit MVP shell (form deferred until discovery)
```

## Notes for Render

- Two free web services are declared in `render.yaml`: `uc-discovery-engine` and
  `uc-repeat-booking-mvp`. Free instances sleep after inactivity (~50s cold start).
- Runtime installs only `requirements.txt` (no torch/scrapers). `fastembed` lazy-loads the
  ONNX multilingual MiniLM model on first query; corpus artefacts are committed.
  (e5-small is not in fastembed's supported list, so the default is
  `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`.)
- `CLAUDE_API_KEY` (or `GROQ_API_KEY` when `LLM_PROVIDER=groq`) is a Render env var,
  never committed.
