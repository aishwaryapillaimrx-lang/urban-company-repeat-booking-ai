# urban-company-repeat-booking-ai

A discovery engine that looks into why Urban Company customers do or don't book another service within
90 days. It reads public comments and shows what the evidence supports, how strong it is, and what only
interviews can answer.

Source of truth: `problem_statement.md`. Every choice and its reason is in
[`docs/decision_log.md`](docs/decision_log.md).

## Current state

- **Evidence:** 3,413 public comments from 4 public sources (Google Play, App Store, Reddit and
  YouTube comments), plus company filings. Each comment was read by an AI model into a fixed set of fields;
  all counting is done in code, not by the AI.
- **The engine** (`discovery_engine/app/engine_app.py`) is a Streamlit app with five tabs: Summary,
  Opportunity areas, Compare services, Read the comments (ranked keyword search), and Can we trust this?
- **Checks so far:** bias checks on the source mix, 20 comments checked by hand against the AI's reading
  (a small sample that shows the kinds of mistakes, not an accuracy rate), and written interview
  answers coded in `research/`. See D13 and D14 in the decision log.
- **The MVP** (`mvp/app/mvp_app.py`) is a text-only need-timing advisor: you type what home services you've had, and it says whether a reminder would help and when. It only advises: it never books or contacts anyone. It needs an Anthropic key in the environment (`CLAUDE_API_KEY`); see `docs/mvp_plan.md` and D16 to D19.

## Run the engine locally (Python 3.11 or newer)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run discovery_engine/app/engine_app.py
python -m pytest -q tests
```

The app needs no API key and no embedding model. It reads only the committed files under
`discovery_engine/data/`. Rebuilding that data from scratch (the pipeline in `discovery_engine/`) needs
`requirements-prep.txt` and a private `.env` with API keys. That file is never committed; see
`.env.example` for the names.

## Layout

```
discovery_engine/
  app/        the Streamlit engine (data layer, shared UI helpers, tabs)
  ingest/ extract/ cluster/ quantify/ bias/   the pipeline that produced the data
  data/       committed data the app reads
docs/         decision log, problem definition, deck material
research/     screener, interview guide, coded interview answers
evidence_log/ hand-check workbook and source-access records
tests/        data and app tests
mvp/          the need-timing advisor (its own requirements: requirements-mvp.txt)
```

## Deploying to Render (free plan, 512 MB)

`render.yaml` creates two free web services from the same branch.

- **`uc-discovery-engine`** installs only `requirements-engine.txt` (streamlit, pandas, altair), sets only
  `PYTHON_VERSION`, and needs no secrets, because it uses plain keyword search rather than an LLM or embeddings.
- **`uc-repeat-booking-mvp`** installs `requirements-mvp.txt` and needs a secret `CLAUDE_API_KEY`, entered in the
  Render dashboard and never kept in the repo. `MVP_DAILY_LIMIT` (300) caps AI requests per day; the counter
  lives on Render's temporary disk, so a restart or redeploy resets it.

`MVP_MODEL` (optional) changes the model the MVP uses; unset, it is `claude-haiku-5-5`, so the deployed app is unchanged.
To try another model locally or in an eval run, set it in the same shell first. PowerShell:
`$env:MVP_MODEL = "claude-sonnet-5-5"` (and `Remove-Item Env:MVP_MODEL` to go back to the default).

Free services sleep after inactivity, so the first visit can take about a minute. See D15 and D20 in the
decision log.
