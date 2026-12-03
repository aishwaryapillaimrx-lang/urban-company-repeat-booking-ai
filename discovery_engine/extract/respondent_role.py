"""Tag who is speaking: a customer, an Urban Company worker, or someone else.

The main extraction has no customer-versus-worker flag, so worker and ex-employee comments can
be counted as customer evidence. This stage tags rows with a role and writes a separate file
(`data/processed/respondent_roles.jsonl`); `extractions.jsonl` is never modified.

    python -m discovery_engine.extract.respondent_role --themes T01 T02 T07
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from discovery_engine.config import CLUSTERS_DIR, EXTRACTIONS_PATH, PROCESSED_DIR, get_settings
from discovery_engine.io_utils import read_json, read_jsonl, write_jsonl
from discovery_engine.llm.cache import FileCache, cache_key
from discovery_engine.llm.client import build_llm_client

PROMPT_VERSION = "respondent-role-v2"
OUT_PATH = PROCESSED_DIR / "respondent_roles.jsonl"
ROLES = ["customer", "worker", "prospective_worker", "prospective_customer", "bystander", "unclear"]

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer"},
                    "role": {"type": "string", "enum": ROLES},
                    "evidence": {"type": "string"},
                },
                "required": ["n", "role", "evidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}

PROMPT = """You label WHO WROTE each public comment about Urban Company (India home services).
Comments may be English, Hindi, or Hinglish. For each numbered comment choose one role:
- customer: writes as someone who booked or used the service (or a household member who did).
- worker: writes as a current or former Urban Company service professional, partner or employee
  (about their own pay, commission, treatment, working conditions, or "I worked there").
- prospective_worker: asks how to JOIN or WORK for Urban Company as a professional (job, training,
  onboarding, salary as a worker). Not someone who wants to buy or book a service.
- prospective_customer: has not (yet) used the service and asks about booking, prices, charges,
  availability, buying a product, or how the app works, as a would-be customer.
- bystander: no own use and no worker link (e.g. commenting on a video, general opinion, a
  journalist, advice to someone else, spam).
- unclear: not enough information.
Rules: call it worker ONLY if the text itself shows the writer works or worked for Urban Company.
Do not infer worker from anger at the company. When a comment gives its own booking experience,
choose customer. Quote the few words that justify the role in `evidence` (max 12 words).
Return JSON {"items": [{"n": <number>, "role": "...", "evidence": "..."}]} with one item per comment."""


def _batches(rows: list[dict], size: int):
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


def run(themes: list[str], batch_size: int = 8) -> list[dict]:
    settings = get_settings()
    assignments = read_json(CLUSTERS_DIR / "assignments.json")
    rows = [r for r in read_jsonl(EXTRACTIONS_PATH) if assignments.get(r["record_id"]) in set(themes)]
    client = build_llm_client(settings)
    cache = FileCache()
    out: list[dict] = []
    calls = hits = 0
    for batch in _batches(rows, batch_size):
        payload = json.dumps(
            [
                {"n": i + 1, "source": r.get("source"), "text": (r.get("verbatim") or "")[:600]}
                for i, r in enumerate(batch)
            ],
            ensure_ascii=False,
        )
        key = cache_key(PROMPT_VERSION, settings.extraction_model, payload)
        parsed = cache.get(key)
        if parsed is None:
            calls += 1
            parsed = client.json_completion(
                system=PROMPT,
                user=payload,
                schema=SCHEMA,
                schema_name="respondent_roles",
                model=settings.extraction_model,
                temperature=0.0,
                max_tokens=1500,
            )
            if sorted(int(x["n"]) for x in parsed["items"]) != list(range(1, len(batch) + 1)):
                raise RuntimeError(f"role batch shape mismatch: {len(parsed['items'])} for {len(batch)}")
            cache.set(key, parsed)
        else:
            hits += 1
        by_n = {int(x["n"]): x for x in parsed["items"]}
        for i, r in enumerate(batch):
            item = by_n[i + 1]
            out.append(
                {
                    "record_id": r["record_id"],
                    "theme_id": assignments.get(r["record_id"]),
                    "role": item["role"],
                    "evidence": item["evidence"],
                    "model": settings.extraction_model,
                    "prompt_version": PROMPT_VERSION,
                    "tagged_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
            )
    print(f"[roles] rows={len(rows)} llm_calls={calls} cache_hits={hits}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--themes", nargs="+", required=True)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()
    results = run(args.themes, args.batch_size)
    # Merge with earlier runs (new tags win) so tagging more themes never drops existing tags.
    merged = {r["record_id"]: r for r in (read_jsonl(OUT_PATH) if OUT_PATH.exists() else [])}
    merged.update({r["record_id"]: r for r in results})
    write_jsonl(OUT_PATH, list(merged.values()))
    print(f"[roles] tagged {len(results)} rows; {OUT_PATH} now has {len(merged)} rows")


if __name__ == "__main__":
    main()
