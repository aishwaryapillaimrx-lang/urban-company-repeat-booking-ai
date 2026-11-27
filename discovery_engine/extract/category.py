"""Normalise service category onto a fixed taxonomy (post-extraction, rule-based, auditable).

The LLM extractor leaves `category` empty for most rows because reviews and comments
rarely say it outright. This stage fills it with transparent keyword rules and records
*where the label came from*, so analysis can exclude weaker evidence:

  category_basis = "text"          the row's own words name the service
                 = "context"       only the thread / video / review title names it
                 = "llm"           the extractor's own category, mapped to the taxonomy
                 = "unspecified"   nothing identifies a service

The original LLM value is kept in `category_raw`. Run after `extract`:

    python -m discovery_engine.pipeline categorize

Taxonomy follows the brief: core categories vs InstaHelp (excluded from the metric) vs
Native (product line, not a home-service booking).
"""

from __future__ import annotations

import json
import re
from collections import Counter

from discovery_engine.config import EXTRACTIONS_PATH, REAL_SEED_DIR
from discovery_engine.io_utils import write_jsonl

CORE = ("cleaning", "ac_appliance", "pest_control", "repairs_handyman", "salon_beauty_wellness")
EXCLUDED_FROM_CORE = ("instahelp_maid", "native_products")
UNSPECIFIED = "unspecified"

# Order matters only for tie-breaks. Patterns are deliberately specific.
RULES: dict[str, re.Pattern] = {
    "instahelp_maid": re.compile(
        r"insta ?help|\bmaids?\b|house ?helps?|househol(d)? helps?|housekeep|domestic help|\bbai\b|"
        r"pronto|snabbit|daily help|part[- ]time help|\bjhadu|\bbartan", re.I),
    "native_products": re.compile(
        r"native (m1|m2|m3|ro|purifier|lock|water)|water purifier|\bro purifier\b|\bro service\b|"
        r"smart lock|digital lock|\bfilter (change|replacement)|\bm1 purifier|\bpurifier\b", re.I),
    "pest_control": re.compile(r"pest|cockroach|termite|bed ?bug|mosquito|rodent|\bants?\b control", re.I),
    "salon_beauty_wellness": re.compile(
        r"salon|\bspa\b|facial|haircut|hair ?cut|hair ?style|beautician|waxing|\bwax\b|"
        r"manicure|pedicure|threading|massage|bridal|makeup|make-up|therapist|\bgrooming|"
        r"men'?s salon|women'?s salon|beauty", re.I),
    "ac_appliance": re.compile(
        r"\bacs?\b|air ?condition|ac (service|repair|servicing|cleaning|gas|install)|split ac|window ac|"
        r"washing machine|\bfridge|refrigerator|geyser|water heater|chimney|\bhob\b|microwave|"
        r"dishwasher|\btv (repair|mount)|appliance|gas (refill|leak)", re.I),
    "repairs_handyman": re.compile(
        r"plumb|electrician|electrical|wiring|\bcarpent|\bpainter|painting|\bdrill|leak(age|ing)? (pipe|tap)|"
        r"\bswitch ?board|\bmcb\b|\bfan (repair|install)|handyman|locksmith|furniture (assembly|repair)|"
        r"\bwall paint|\btiles?\b|waterproof", re.I),
    "cleaning": re.compile(
        r"deep clean|home clean|house clean|bathroom clean|kitchen clean|sofa clean|carpet clean|"
        r"\bcleaning\b|\bclean(ed|er|ers)?\b|\bsafai|\bscrub|\bmopp?ing|\bsanitiz|sanitis|"
        r"\bwater tank", re.I),
}

# Map the LLM's free-text category onto the taxonomy.
LLM_MAP: list[tuple[re.Pattern, str]] = [(rx, key) for key, rx in RULES.items()]


def _score(text: str) -> Counter:
    hits: Counter = Counter()
    for key, rx in RULES.items():
        n = len(rx.findall(text))
        if n:
            hits[key] = n
    return hits


def classify(text: str, context: str, llm_value: str | None) -> tuple[str, list[str], str]:
    """-> (category, all_categories, basis)."""
    own = _score(text)
    if own:
        ranked = [k for k, _ in own.most_common()]
        return ranked[0], ranked, "text"
    if llm_value:
        mapped = _score(llm_value)
        if mapped:
            ranked = [k for k, _ in mapped.most_common()]
            return ranked[0], ranked, "llm"
    ctx = _score(context)
    if ctx:
        ranked = [k for k, _ in ctx.most_common()]
        return ranked[0], ranked, "context"
    return UNSPECIFIED, [], "unspecified"


def _titles() -> dict[str, str]:
    """record_id -> title (thread / video / review title) from the curated seed."""
    from discovery_engine.ingest.records import SourceRecord

    out: dict[str, str] = {}
    with (REAL_SEED_DIR / "collected.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            try:
                record = SourceRecord(**{k: v for k, v in row.items() if v not in ("", None)})
            except Exception:
                continue
            out[record.record_id] = record.title or ""
    return out


def categorize() -> Counter:
    titles = _titles()
    rows = [json.loads(line) for line in EXTRACTIONS_PATH.open(encoding="utf-8") if line.strip()]
    basis_counts: Counter = Counter()
    for row in rows:
        raw = row.get("category_raw", row.get("category"))
        row["category_raw"] = raw
        text = " ".join(str(row.get(k) or "") for k in ("verbatim", "stated_reason", "behaviour", "unmet_need"))
        # Review titles ("Worst app") rarely help; thread/video titles do. Use both as context.
        context = titles.get(row.get("record_id"), "")
        category, all_cats, basis = classify(text, context, raw)
        row["category"] = category
        row["categories"] = all_cats
        row["category_basis"] = basis
        row["in_core_scope"] = category in CORE
        basis_counts[(category, basis)] += 1
    write_jsonl(EXTRACTIONS_PATH, rows)
    by_cat = Counter(r["category"] for r in rows)
    by_basis = Counter(r["category_basis"] for r in rows)
    print(f"[category] rows={len(rows)} basis={dict(by_basis)}")
    print(f"[category] by_category={dict(by_cat.most_common())}")
    return by_cat
