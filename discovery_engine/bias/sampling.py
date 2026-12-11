"""Make collection bias explicit: public posts skew negative, and silent leavers leave no trace.
Both are shown as labels and caveats in the app, never as ground truth."""
# The two biases required by the brief:
# 1. Public posts over-represent people who had a bad experience.
# 2. Customers who simply never returned leave no trace ("silent leavers").

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from discovery_engine.config import BIAS_REPORT_PATH, EXTRACTIONS_PATH, Settings, get_settings
from discovery_engine.io_utils import read_jsonl, write_json

REVIEW_PLATFORM_SOURCES = {"play_store", "app_store", "complaint_forum"}

# Proxy for "left Urban Company": only leaving/switching signals, not a bare
# mention of a neighbour (a recommendation can be positive).
SILENT_LEAVER_PATTERN = re.compile(
    r"(\bswitch(ed|ing)? to\b|\bwill switch\b|\bstopped (booking|using)\b|"
    r"\bfound (a )?(local|someone)\b|\blocal (guy|technician|cleaner|provider)\b|"
    r"\bprivate (guy|person|provider)\b|\bmy neighbour gave\b|"
    r"\bnumber of a local\b|\basking the whatsapp group\b|"
    r"\b(maid|handyman|carpenter) .{0,30}(does|handle|fix))",
    re.IGNORECASE,
)


def _share(part: int, total: int) -> float:
    return round(part / total, 4) if total else 0.0


def compute_bias_report(
    *,
    settings: Settings | None = None,
    extractions_path: Path = EXTRACTIONS_PATH,
    output_path: Path = BIAS_REPORT_PATH,
) -> dict:
    settings = settings or get_settings()
    rows = list(read_jsonl(extractions_path))
    total = len(rows)
    if not total:
        raise ValueError(f"no extraction rows in {extractions_path}")

    by_source: dict[str, list[dict]] = {}
    for row in rows:
        by_source.setdefault(str(row.get("source") or "unknown"), []).append(row)

    source_mix = {}
    flagged_sources = []
    for source, items in sorted(by_source.items()):
        n = len(items)
        negative = sum(1 for item in items if item.get("emotion") == "negative")
        negative_share = _share(negative, n)
        is_review_platform = str(items[0].get("source_type")) in REVIEW_PLATFORM_SOURCES
        source_mix[source] = {
            "n": n,
            "share": _share(n, total),
            "negative_share": negative_share,
            "review_platform": is_review_platform,
        }
        if is_review_platform and negative_share >= settings.negative_source_threshold:
            flagged_sources.append(source)

    review_rows = [
        row for row in rows if str(row.get("source_type")) in REVIEW_PLATFORM_SOURCES
    ]
    other_rows = [
        row for row in rows if str(row.get("source_type")) not in REVIEW_PLATFORM_SOURCES
    ]
    review_negative = _share(
        sum(1 for row in review_rows if row.get("emotion") == "negative"),
        len(review_rows),
    )
    other_negative = _share(
        sum(1 for row in other_rows if row.get("emotion") == "negative"),
        len(other_rows),
    )
    ratio = round(review_negative / other_negative, 2) if other_negative else None

    proxy_ids: list[str] = []
    proxy_examples: list[dict] = []
    for row in rows:
        themes = row.get("theme_tags") or []
        text = row.get("verbatim") or ""
        if SILENT_LEAVER_PATTERN.search(text):
            proxy_ids.append(row["record_id"])
            if len(proxy_examples) < 5:
                proxy_examples.append(
                    {
                        "record_id": row["record_id"],
                        "source": row.get("source"),
                        "source_type": row.get("source_type"),
                        "text": text[:240],
                        "theme_tags": themes,
                    }
                )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_records": total,
        "fixture_share": _share(sum(1 for row in rows if row.get("fixture")), total),
        "source_mix": source_mix,
        "negative_source_overrepresentation": {
            "threshold": settings.negative_source_threshold,
            "flagged_sources": flagged_sources,
            "flag": bool(flagged_sources),
            "note": (
                "Review/complaint platforms over-sample negative experiences. "
                "Treat their theme shares as directional, not population base rates."
            ),
        },
        "loud_complainer_check": {
            "review_platform_negative_share": review_negative,
            "other_sources_negative_share": other_negative,
            "ratio": ratio,
            "note": (
                "Compares negative share on review platforms with all other sources. "
                "A ratio above 1 signals complaint skew; no correction is applied to counts."
            ),
        },
        "silent_leaver_proxies": {
            "definition": (
                "Items that mention switching to a local/private provider, a neighbour, "
                "friend, family or WhatsApp group. They are labelled proxies for people "
                "who left, not a representative sample of non-returners."
            ),
            "count": len(proxy_ids),
            "share": _share(len(proxy_ids), total),
            "record_ids": proxy_ids,
            "examples": proxy_examples,
        },
        "caveats": [
            "Public posts are written by a self-selected minority; negative experiences are louder.",
            "Silent leavers leave no public trace, so their share is a lower bound with unknown error.",
            "Proxies are labelled and kept separate from rebook/not-rebook counts.",
            "Fixture rows (if any) are synthetic placeholders and must not be cited as evidence.",
        ],
        "sources": dict(sorted(Counter(str(row.get("source")) for row in rows).items())),
    }
    write_json(output_path, payload)
    print(
        f"[bias] sources={len(source_mix)} flagged={flagged_sources or 'none'} "
        f"silent_leaver_proxies={len(proxy_ids)}"
    )
    return payload
