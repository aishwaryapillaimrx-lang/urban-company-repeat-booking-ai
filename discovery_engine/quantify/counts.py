"""Deterministic counts over the extraction snapshot.

Everything here is computed at build time and committed as JSON so the live app
is fast and reproducible. No LLM calls, no live data.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from discovery_engine.config import EXTRACTIONS_PATH, INSIGHTS_PATH, Settings, get_settings
from discovery_engine.io_utils import read_jsonl, write_json

GROUP_FIELDS = ("category", "city", "tenure", "source")

_BARRIER_PRIORITY = (
    "refunds",
    "cancellations",
    "support",
    "pricing",
    "professional_behaviour",
    "trust",
    "expectations",
    "quality",
    "convenience",
    "reminders",
    "switching_local",
    "other",
)

_REASON_LABELS = {
    "refunds": "Refund delays or failures",
    "cancellations": "Slots unavailable or cancelled",
    "support": "Unresponsive customer support",
    "pricing": "Price too high or unclear",
    "professional_behaviour": "Provider conduct or professionalism",
    "trust": "Trust, warranty or safety",
    "expectations": "Expectations not met",
    "quality": "Service quality",
    "convenience": "App or booking convenience",
    "reminders": "Reminders or scheduling",
    "switching_local": "Switched to local/offline provider",
    "other": "Other/unspecified",
}

_NEED_LABELS = {
    "refunds": "Refund processing",
    "cancellations": "Reliable slot availability",
    "support": "Responsive human support",
    "pricing": "Affordable, transparent pricing",
    "professional_behaviour": "Professional, trustworthy providers",
    "trust": "Warranty and safety assurance",
    "expectations": "Clear expectations",
    "quality": "Consistent service quality",
    "convenience": "Easier booking and rescheduling",
    "reminders": "Proactive reminders",
    "switching_local": "Confidence to stay with UC",
    "other": "Other/unspecified",
}


def _primary_bucket(row: dict, labels: dict[str, str]) -> str:
    tags = row.get("theme_tags") or []
    for theme in _BARRIER_PRIORITY:
        if theme in tags:
            return labels[theme]
    return labels["other"]


def _share(part: int, total: int) -> float:
    return round(part / total, 4) if total else 0.0


def _dist(counter: Counter, total: int, limit: int | None = None) -> dict:
    items = counter.most_common(limit) if limit else sorted(counter.items())
    return {
        str(key): {"count": count, "share": _share(count, total)}
        for key, count in items
    }


def _group_summary(rows: list[dict], key: str) -> dict:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        value = row.get(key) or "unknown"
        grouped.setdefault(str(value), []).append(row)
    summary = {}
    for value, items in sorted(grouped.items()):
        total = len(items)
        intents = Counter(str(item.get("intent_to_rebook", "unclear")) for item in items)
        themes: Counter = Counter()
        for item in items:
            themes.update(item.get("theme_tags") or [])
        emotions = Counter(str(item.get("emotion", "neutral")) for item in items)
        summary[value] = {
            "n": total,
            "intent": _dist(intents, total),
            "rebook_yes_share": _share(intents.get("yes", 0), total),
            "rebook_no_share": _share(intents.get("no", 0), total),
            "negative_emotion_share": _share(emotions.get("negative", 0), total),
            "top_themes": _dist(themes, total, limit=5),
            "sources": dict(sorted(Counter(str(i.get("source", "unknown")) for i in items).items())),
        }
    return summary


def _own_evidence(rows: list[dict]) -> list[dict]:
    """Rows whose category comes from their own words (or the LLM), not just thread context."""
    return [r for r in rows if r.get("category_basis") in (None, "text", "llm")]


def _counter(rows: list[dict], field: str) -> Counter:
    return Counter(str(row.get(field) or "unknown") for row in rows)


def compute_insights(
    *,
    settings: Settings | None = None,
    extractions_path: Path = EXTRACTIONS_PATH,
    output_path: Path = INSIGHTS_PATH,
) -> dict:
    settings = settings or get_settings()
    rows = list(read_jsonl(extractions_path))
    total = len(rows)
    if not total:
        raise ValueError(f"no extraction rows in {extractions_path}")

    intents = _counter(rows, "intent_to_rebook")
    emotions = _counter(rows, "emotion")
    themes: Counter = Counter()
    reasons: Counter = Counter()
    reason_buckets: Counter = Counter()
    behaviours: Counter = Counter()
    needs: Counter = Counter()
    need_buckets: Counter = Counter()
    themes_by_source: dict[str, Counter] = {}
    for row in rows:
        row_themes = row.get("theme_tags") or []
        themes.update(row_themes)
        source = str(row.get("source") or "unknown")
        themes_by_source.setdefault(source, Counter()).update(row_themes)
        if row.get("stated_reason"):
            reasons[row["stated_reason"].strip().lower()] += 1
        reason_buckets[_primary_bucket(row, _REASON_LABELS)] += 1
        if row.get("behaviour"):
            behaviours[row["behaviour"].strip().lower()] += 1
        if row.get("unmet_need"):
            needs[row["unmet_need"].strip().lower()] += 1
        need_buckets[_primary_bucket(row, _NEED_LABELS)] += 1

    confidences = [float(row.get("confidence", 0.5)) for row in rows]
    modes = _counter(rows, "extraction_mode")
    models = _counter(rows, "model")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_records": total,
        "fixture_share": _share(sum(1 for row in rows if row.get("fixture")), total),
        "extraction_modes": _dist(modes, total),
        "models": _dist(models, total),
        "intent_to_rebook": _dist(intents, total),
        "emotion": _dist(emotions, total),
        "themes": _dist(themes, total),
        "top_stated_reasons": _dist(reason_buckets, total, limit=10),
        "top_stated_reasons_raw": _dist(reasons, total, limit=10),
        "behaviours": _dist(behaviours, total, limit=10),
        "unmet_needs": _dist(need_buckets, total, limit=10),
        "unmet_needs_raw": _dist(needs, total, limit=10),
        "confidence": {
            "mean": round(sum(confidences) / total, 4),
            "low_confidence_share": _share(sum(1 for value in confidences if value < 0.5), total),
        },
        # Category shares use only rows whose own text (or the LLM) names the service.
        # Rows labelled from thread/video title alone are weaker evidence: shown separately.
        "by_category": _group_summary(_own_evidence(rows), "category"),
        "by_category_incl_context": _group_summary(rows, "category"),
        "category_coverage": _dist(Counter(str(r.get("category_basis") or "n/a") for r in rows), total),
        "by_city": _group_summary(rows, "city"),
        "by_tenure": _group_summary(rows, "tenure"),
        "by_source": _group_summary(rows, "source"),
        "themes_by_source": {
            source: _dist(counter, sum(counter.values()) or 1)
            for source, counter in sorted(themes_by_source.items())
        },
        "prompt_versions": sorted({str(row.get("prompt_version")) for row in rows}),
        "group_fields": list(GROUP_FIELDS),
    }
    write_json(output_path, payload)
    print(
        f"[quantify] records={total} themes={len(themes)} "
        f"intent_yes={intents.get('yes', 0)} intent_no={intents.get('no', 0)}"
    )
    return payload
