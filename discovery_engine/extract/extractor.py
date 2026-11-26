"""Turn SourceRecords into fixed-schema extraction rows.

LLM mode uses the configured provider's structured outputs (Groq or Claude)
with a per-item cache. Heuristic mode exists for offline fixture runs and as a
per-batch fallback if the provider is unavailable; the mode is recorded on
every row so degraded runs are never mistaken for LLM output.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Iterable

from discovery_engine.config import Settings, get_settings
from discovery_engine.extract.schema import (
    Emotion,
    ExtractionMode,
    ExtractionRecord,
    Intent,
    JourneyStage,
    LLMItem,
    Tenure,
    Theme,
    strict_json_schema,
)
from discovery_engine.ingest.records import SourceRecord
from discovery_engine.ingest.theme_pretag import pretag_themes
from discovery_engine.llm.cache import FileCache, cache_key
from discovery_engine.llm.client import build_llm_client
from discovery_engine.llm.errors import LLMError

class BatchShapeError(LLMError):
    """The model returned the wrong number/shape of items for a batch."""


SYSTEM_PROMPT = """You extract structured evidence from public reviews of Indian home services.
Rules:
- Use ONLY what the text says. Never invent facts, quotes, locations or dates.
- If a field is not stated, use null / "" / "unknown" / "unclear".
- City and category: copy the supplied metadata when present; only infer if the text names it.
- stated_reason: short paraphrase of why the customer did/did not rebook (or "").
- behaviour: concrete action the customer took or plans (rebooked, switched, asked a neighbour, uninstalled, etc.).
- unmet_need: the need implied by the complaint or decision (e.g. "reminder before service is due").
- intent_to_rebook:
  * "no" when the text rejects future use: never again, will not use/book/recommend,
    stopped using, uninstalled, switched, or "not recommend".
  * "yes" when the text signals future use: will book again, will continue, regular
    customer, highly recommend, or asks about the next service.
  * "unclear" only when there is no signal either way. A bad experience alone is
    not a "no"; the text must say what it blocked or that they left.
- theme_tags: pick all that apply from the taxonomy only.
- seed_theme_tags are rule-based hints from upstream. Confirm, expand or correct them
  using the text; never keep a theme the text does not support.
- confidence: 0-1, lower when evidence is thin or ambiguous.
- Return EXACTLY one object per input item, in the same order. Never merge or skip items.
Taxonomy: cancellations, refunds, professional_behaviour, support, pricing, reminders,
quality, convenience, expectations, switching_local, trust, other.

Examples:
- "worst app ever, never recommend" -> intent_to_rebook=no
- "great service, will book again" -> intent_to_rebook=yes
- "service was okay" -> intent_to_rebook=unclear
"""

_STOP = {
    "the", "and", "for", "was", "were", "this", "that", "with", "they", "have", "has",
    "but", "not", "you", "our", "their", "from", "very", "just", "also", "been", "into",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


def _pick_reason(text: str) -> str:
    for sentence in _sentences(text):
        if _has(sentence.lower(), r"\bbecause\b", r"\bsince\b", r"\bdue to\b", r"\bas\b .* (so|but)"):
            return sentence[:240]
    return ""


def _pick_behaviour(text: str) -> str:
    lower = text.lower()
    if _has(lower, r"\bswitched\b", r"\bfound (a )?local\b", r"\bnow (use|call) (a )?local"):
        return "switched to a local/private provider"
    if _has(lower, r"\basked (my )?(neighbou?r|friend|family)\b"):
        return "asked neighbour/friend/family for a provider"
    if _has(lower, r"\bbooked again\b", r"\brebook", r"\bbook (again|next time)\b"):
        return "booked/will book again on Urban Company"
    if _has(lower, r"\buninstall", r"\bdeleted the app\b"):
        return "stopped using the app"
    if _has(lower, r"\bcalled (customer care|support)\b", r"\braised a complaint\b"):
        return "contacted support"
    return ""


def _pick_unmet_need(text: str) -> str:
    lower = text.lower()
    if _has(lower, r"\bremind", r"\bservice due\b", r"\bfollow[- ]?up\b"):
        return "timely reminder before the next service is due"
    if _has(lower, r"\bprice", r"\bquote\b", r"\bextra charge", r"\bbill\b"):
        return "transparent, predictable pricing before the visit"
    if _has(lower, r"\brepeat\b", r"\bredo\b", r"\brework\b", r"\bwarranty\b"):
        return "reliable quality guarantee instead of a redo"
    if _has(lower, r"\bsame (person|technician|cleaner)\b", r"\bknown (person|technician)\b"):
        return "continuity of the same trusted professional"
    if _has(lower, r"\bslot\b", r"\btime\b", r"\breschedul", r"\bsame[- ]day\b"):
        return "predictable, flexible scheduling"
    if _has(lower, r"\bexplain\b", r"\bexpect", r"\bpromis\b", r"\bcomplete\b"):
        return "clear scope and expectations before the job"
    return ""


def _pick_intent(text: str) -> Intent:
    lower = text.lower()
    negative = _has(
        lower,
        r"\bnever (again|use|book|recommend)\b",
        r"\bnot (again|rebook|book again|recommend)\b",
        r"\bwould not recommend\b",
        r"\bwill not (recommend|book|use)\b",
        r"\bwon'?t (book|use|call|recommend)\b",
        r"\bstopp?(ed|ing)? using\b",
        r"\bno longer (use|book)\b",
        r"\bswitched to\b",
        r"\buninstalled?\b",
        r"\bfound (a )?local\b",
        r"\bno response\b",
    )
    positive = _has(
        lower,
        r"\bbook(ed)? again\b",
        r"\brebook",
        r"\bnext time\b",
        r"\bwill (use|call) (them )?again\b",
        r"\bcontinue (to )?use\b",
        r"\bregular customer\b",
        r"\bamc\b",
        r"\bsame (person|technician|cleaner)\b",
        r"\bhighly recommend\b",
        r"\bwould recommend\b",
        r"\brecommend (this|uc|urban|them)\b",
    )
    if negative:
        return Intent.no
    if positive:
        return Intent.yes
    return Intent.unclear


def _pick_emotion(text: str, rating: float | None) -> Emotion:
    lower = text.lower()
    positive = _has(lower, r"\bgood\b", r"\bgreat\b", r"\bexcellent\b", r"\bhappy\b", r"\bsatisfied\b", r"\bsmooth\b")
    negative = _has(lower, r"\bbad\b", r"\bworst\b", r"\brude\b", r"\bterrible\b", r"\bfrustrat", r"\bwaste\b", r"\bpoor\b")
    if positive and negative:
        return Emotion.mixed
    if negative:
        return Emotion.negative
    if positive:
        return Emotion.positive
    if rating is not None:
        if rating <= 2:
            return Emotion.negative
        if rating >= 4:
            return Emotion.positive
    return Emotion.neutral


def _pick_tenure(text: str) -> Tenure:
    lower = text.lower()
    if _has(lower, r"\bfirst (time|booking|service)\b", r"\bnew (user|customer)\b"):
        return Tenure.first_time
    if _has(lower, r"\b(years?|since 20\d\d)\b", r"\blong[- ]time customer\b"):
        return Tenure.gt_12m
    if _has(lower, r"\b(month|months) ago\b"):
        return Tenure.m3_12
    return Tenure.unknown


def _pick_stage(text: str) -> JourneyStage:
    lower = text.lower()
    if _has(lower, r"\bbook(ed)? again\b", r"\brebook", r"\bnext time\b", r"\bwill (use|call) again\b"):
        return JourneyStage.rebooking_decision
    if _has(lower, r"\bcancel", r"\breschedul", r"\bbooking\b", r"\bslot\b"):
        return JourneyStage.booking
    if _has(lower, r"\barriv", r"\bduring (the )?(service|visit)\b", r"\btechnician (came|started)\b"):
        return JourneyStage.in_service
    if _has(lower, r"\bafter\b", r"\bjob (was )?done\b", r"\bcompleted\b"):
        return JourneyStage.post_service
    return JourneyStage.post_service


def heuristic_item(record: SourceRecord) -> LLMItem:
    text = " ".join(t for t in (record.title, record.text) if t)
    themes = pretag_themes(record.title, record.text)
    return LLMItem(
        city=record.city,
        category=record.service_category,
        tenure=_pick_tenure(text),
        journey_stage=_pick_stage(text),
        stated_reason=_pick_reason(record.text),
        behaviour=_pick_behaviour(text),
        unmet_need=_pick_unmet_need(text),
        intent_to_rebook=_pick_intent(text),
        emotion=_pick_emotion(text, record.rating),
        theme_tags=[Theme(tag) for tag in themes],
        confidence=0.45,
    )


def _record_from_item(
    record: SourceRecord,
    item: LLMItem,
    settings: Settings,
    mode: ExtractionMode,
    model: str,
) -> ExtractionRecord:
    return ExtractionRecord(
        record_id=record.record_id,
        source=record.source_name,
        source_type=record.source_type,
        url=record.url,
        date=record.date,
        city=item.city or record.city,
        category=item.category or record.service_category,
        tenure=item.tenure,
        journey_stage=item.journey_stage,
        stated_reason=item.stated_reason,
        behaviour=item.behaviour,
        unmet_need=item.unmet_need,
        intent_to_rebook=(
            item.intent_to_rebook
            if item.intent_to_rebook != Intent.unclear
            else _pick_intent(" ".join(t for t in (record.title, record.text) if t))
        ),
        emotion=item.emotion,
        verbatim=record.text,
        confidence=item.confidence,
        theme_tags=item.theme_tags,
        rating=record.rating,
        fixture=record.fixture,
        prompt_version=settings.prompt_version,
        model=model,
        extracted_at=_now(),
        extraction_mode=mode,
    )


def _item_cache_key(record: SourceRecord, settings: Settings, model: str) -> str:
    return cache_key(
        record.text,
        str(record.city),
        str(record.service_category),
        settings.prompt_version,
        model,
    )


def _build_payload(records: list[SourceRecord]) -> str:
    items = []
    for index, record in enumerate(records):
        items.append(
            {
                "index": index,
                "source": record.source_name,
                "rating": record.rating,
                "date": record.date,
                "city": record.city,
                "category": record.service_category,
                "seed_theme_tags": record.theme_tags,
                "text": record.text,
            }
        )
    return json.dumps({"expected_items": len(items), "items": items}, ensure_ascii=False)


def _call_batch(
    client: Any,
    records: list[SourceRecord],
    settings: Settings,
) -> list[LLMItem]:
    payload = _build_payload(records)
    parsed = client.json_completion(
        system=SYSTEM_PROMPT,
        user=payload,
        schema=strict_json_schema(),
        schema_name="extraction_batch",
        model=settings.extraction_model,
        temperature=0.0,
        max_tokens=min(6000, 500 + 320 * len(records)),
    )
    raw_items = parsed.get("items")
    if not isinstance(raw_items, list) or len(raw_items) != len(records):
        raise BatchShapeError(
            f"expected {len(records)} items, got {len(raw_items) if isinstance(raw_items, list) else 'none'}"
        )
    allowed = set(LLMItem.model_fields)
    valid_themes = {theme.value for theme in Theme}
    cleaned = []
    for item in raw_items:
        if not isinstance(item, dict):
            cleaned.append(item)
            continue
        row = {key: value for key, value in item.items() if key in allowed}
        tags = row.get("theme_tags")
        if isinstance(tags, list):
            kept = [tag for tag in tags if tag in valid_themes]
            row["theme_tags"] = kept or ["other"]
        cleaned.append(row)
    try:
        return [LLMItem.model_validate(item) for item in cleaned]
    except Exception as exc:
        raise BatchShapeError(f"invalid item shape: {exc}") from exc


def _extract_with_llm(
    records: list[SourceRecord],
    settings: Settings,
    *,
    client: Any,
    cache: FileCache,
) -> list[ExtractionRecord]:
    model = settings.extraction_model
    results: dict[str, ExtractionRecord] = {}
    pending: list[SourceRecord] = []

    short_heuristic = 0
    for record in records:
        cached = cache.get(_item_cache_key(record, settings, model))
        if cached is not None:
            try:
                item = LLMItem.model_validate(cached)
            except Exception:
                pending.append(record)
                continue
            results[record.record_id] = _record_from_item(record, item, settings, ExtractionMode.llm, model)
            continue
        if len((record.text or "").strip()) < settings.llm_min_chars:
            results[record.record_id] = _record_from_item(
                record, heuristic_item(record), settings, ExtractionMode.heuristic, "heuristic-rules-v1"
            )
            short_heuristic += 1
            continue
        pending.append(record)

    print(
        f"[extract] cache hits={len(results) - short_heuristic} misses={len(pending)} "
        f"short_heuristic={short_heuristic}"
    )

    def run_batch(batch: list[SourceRecord]) -> tuple[list[tuple[SourceRecord, LLMItem]], list[SourceRecord]]:
        try:
            items = _call_batch(client, batch, settings)
            return list(zip(batch, items)), []
        except BatchShapeError as exc:
            if len(batch) == 1:
                print(f"[extract] item shape failed ({exc}); heuristic fallback")
                return [], batch
            middle = len(batch) // 2
            print(f"[extract] batch shape mismatch ({exc}); splitting {len(batch)} items")
            left_pairs, left_failed = run_batch(batch[:middle])
            right_pairs, right_failed = run_batch(batch[middle:])
            return left_pairs + right_pairs, left_failed + right_failed
        except Exception as exc:
            print(f"[extract] batch failed ({len(batch)} items): {exc}; using heuristic fallback")
            return [], batch

    batches = [
        pending[i : i + settings.extract_batch_size]
        for i in range(0, len(pending), settings.extract_batch_size)
    ]
    fallback_records: list[SourceRecord] = []
    completed = 0
    if batches:
        with ThreadPoolExecutor(max_workers=max(1, settings.extract_max_workers)) as pool:
            futures = {pool.submit(run_batch, batch): batch for batch in batches}
            for future in as_completed(futures):
                try:
                    pairs, failed = future.result()
                except Exception as exc:
                    failed = futures[future]
                    pairs = []
                    print(f"[extract] batch crashed: {exc}; using heuristic fallback")
                fallback_records.extend(failed)
                for record, item in pairs:
                    cache.set(_item_cache_key(record, settings, model), item.model_dump(mode="json"))
                    results[record.record_id] = _record_from_item(
                        record, item, settings, ExtractionMode.llm, model
                    )
                completed += len(pairs) + len(failed)
                print(f"[extract] progress {completed}/{len(pending)}", flush=True)

    for record in fallback_records:
        item = heuristic_item(record)
        results[record.record_id] = _record_from_item(
            record, item, settings, ExtractionMode.heuristic, "heuristic-rules-v1"
        )

    ordered = [results[record.record_id] for record in records if record.record_id in results]
    print(
        f"[extract] llm={sum(1 for r in ordered if r.extraction_mode == ExtractionMode.llm)} "
        f"heuristic_fallback={sum(1 for r in ordered if r.extraction_mode == ExtractionMode.heuristic)}"
    )
    return ordered


def extract_records(
    records: Iterable[SourceRecord],
    *,
    use_llm: bool = True,
    settings: Settings | None = None,
    client: Any | None = None,
    cache: FileCache | None = None,
) -> list[ExtractionRecord]:
    settings = settings or get_settings()
    items = list(records)
    if use_llm and settings.has_llm:
        try:
            client = client or build_llm_client(settings)
        except LLMError as exc:
            print(f"[extract] LLM unavailable ({exc}); using heuristic extraction")
            use_llm = False
    if use_llm and settings.has_llm:
        return _extract_with_llm(items, settings, client=client, cache=cache or FileCache())

    print(f"[extract] heuristic mode for {len(items)} items")
    return [
        _record_from_item(
            record,
            heuristic_item(record),
            settings,
            ExtractionMode.heuristic,
            "heuristic-rules-v1",
        )
        for record in items
    ]
