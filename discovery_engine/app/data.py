"""Data layer for the engine UI. Pure Python (no Streamlit) so it can be tested.

Everything the UI shows is computed here from the committed artefacts, using the rules in
`docs/decision_log.md` (D6 core scope, D7 rebooking signal, D9/D10 roles). Nothing is hard-coded
that could drift from the data.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from discovery_engine.quantify.repeat_signal import classify

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "discovery_engine" / "data"
PROCESSED = DATA / "processed"
CLUSTERS = DATA / "clusters"

CORE = {
    "ac_appliance": "AC / appliance",
    "repairs_handyman": "Repairs / handyman",
    "cleaning": "Cleaning",
    "salon_beauty_wellness": "Salon / beauty / wellness",
    "pest_control": "Pest control",
}
OTHER_CATEGORIES = {
    "instahelp_maid": "InstaHelp / maid (outside our five main services)",
    "native_products": "Native products (outside our five main services)",
    "unspecified": "Not stated",
}
ALL_CATEGORIES = {**CORE, **OTHER_CATEGORIES}

# D7: a category counts only when it comes from the comment's own words.
OWN_TEXT_BASIS = {"text", "llm"}
# D7: below this many rows with a signal, a share is indicative only.
MIN_BASE = 15

ROLE_LABELS = {
    "customer": "Customer",
    "bystander": "Bystander",
    "prospective_customer": "Would-be customer",
    "worker": "Worker",
    "prospective_worker": "Would-be worker",
    "unclear": "Unclear",
}


def _read_jsonl(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=1)
def load_rows() -> list[dict]:
    """Extraction rows joined with theme, role and rebooking signal."""
    rows = _read_jsonl(PROCESSED / "extractions.jsonl")
    theme_map = _read_json(CLUSTERS / "theme_map.json")
    record_theme = theme_map["record_to_theme"]
    labels = {c["theme_id"]: c["label"] for c in theme_map["clusters"]}
    roles_path = PROCESSED / "respondent_roles.jsonl"
    roles = {r["record_id"]: r["role"] for r in _read_jsonl(roles_path)} if roles_path.exists() else {}
    for row in rows:
        row["theme_id"] = record_theme.get(row["record_id"], "T00")
        row["theme_label"] = labels.get(row["theme_id"], row["theme_id"])
        row["role"] = roles.get(row["record_id"])
        signal, tier, basis = classify(row)
        row["signal"], row["signal_tier"], row["signal_basis"] = signal, tier, basis
        row["own_text_category"] = row.get("category_basis") in OWN_TEXT_BASIS
    return rows


@lru_cache(maxsize=1)
def load_themes() -> list[dict]:
    return _read_json(CLUSTERS / "theme_map.json")["clusters"]


@lru_cache(maxsize=1)
def load_bias() -> dict:
    return _read_json(PROCESSED / "bias_report.json")


@lru_cache(maxsize=1)
def load_company_facts() -> dict:
    return _read_json(PROCESSED / "company_facts.json")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def core_rows(rows: list[dict]) -> list[dict]:
    """D6 + D7 rules: five core categories, category from the comment's own words."""
    return [r for r in rows if r["category"] in CORE and r["own_text_category"]]


def rebooking_table(rows: list[dict], include_proxies: bool = False) -> list[dict]:
    """Won't-rebook share per core category (D7).

    won't-rebook share = lapse / (repeat + lapse) among rows with a signal.
    Tier A is stated intent only; with `include_proxies`, Tier B behaviour wording is added.
    Coverage is always returned: the share of rows with any signal.
    """
    base = core_rows(rows)
    out = []
    for key, label in [*CORE.items(), (None, "All core")]:
        subset = base if key is None else [r for r in base if r["category"] == key]
        usable = [r for r in subset if r["signal"] != "none" and (include_proxies or r["signal_tier"] == "A")]
        lapse = sum(r["signal"] == "lapse" for r in usable)
        repeat = len(usable) - lapse
        low, high = wilson(lapse, len(usable))
        out.append(
            {
                "key": key or "all",
                "label": label,
                "rows": len(subset),
                "with_signal": len(usable),
                "lapse": lapse,
                "repeat": repeat,
                "wont_share": (lapse / len(usable)) if usable else None,
                "ci_low": low,
                "ci_high": high,
                "coverage": (len(usable) / len(subset)) if subset else 0.0,
                "indicative": len(usable) < MIN_BASE,
            }
        )
    return out


def source_mix(rows: list[dict]) -> list[dict]:
    counts = Counter(r["source"] for r in rows)
    negative = Counter(r["source"] for r in rows if r["emotion"] == "negative")
    total = len(rows)
    return [
        {
            "source": s,
            "rows": n,
            "share": n / total,
            "negative_share": negative[s] / n,
        }
        for s, n in counts.most_common()
    ]


def category_source_mix(rows: list[dict], category: str) -> dict[str, float]:
    subset = [r for r in core_rows(rows) if r["category"] == category]
    counts = Counter(r["source"] for r in subset)
    total = sum(counts.values()) or 1
    return {s: n / total for s, n in counts.most_common()}


def theme_table(rows: list[dict]) -> list[dict]:
    """One row per theme with size, main source, role mix and use-type."""
    by_theme: dict[str, list[dict]] = {}
    for r in rows:
        by_theme.setdefault(r["theme_id"], []).append(r)
    out = []
    for cluster in load_themes():
        members = by_theme.get(cluster["theme_id"], [])
        sources = Counter(r["source"] for r in members)
        main_source, main_n = (sources.most_common(1) or [("", 0)])[0]
        tagged = [r for r in members if r["role"]]
        roles = Counter(r["role"] for r in tagged)
        out.append(
            {
                "theme_id": cluster["theme_id"],
                "label": cluster["label"],
                "rows": len(members),
                "main_source": main_source,
                "main_source_share": main_n / len(members) if members else 0.0,
                "use": cluster.get("use", ""),
                "human_reviewed": cluster.get("label_source") == "human_review",
                "tagged": len(tagged),
                "customer_share": (roles["customer"] / len(tagged)) if tagged else None,
                "bystander_share": (roles["bystander"] / len(tagged)) if tagged else None,
            }
        )
    return out


_STOP = {"a", "an", "the", "to", "of", "and", "or", "is", "it", "i", "my", "me", "in", "on", "at", "for", "was", "were", "be", "am"}
_WORD = re.compile(r"[a-z0-9]+")


def stem(word: str) -> str:
    """Tiny suffix-stripper so simple variants match: refund/refunded/refunds, cancel/cancelled/cancellation."""
    w = word
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        w = w[:-1]
    for suffix in ("ation", "ing", "ed"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            w = w[: -len(suffix)]
            break
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    if len(w) > 3 and w[-1] == w[-2] and w[-1] != "s":
        w = w[:-1]
    return w


@lru_cache(maxsize=None)
def _tokens(text: str) -> tuple[str, ...]:
    return tuple(stem(t) for t in _WORD.findall(text.lower()))


def _query_terms(query: str) -> list[str]:
    words = _WORD.findall(query.lower())
    kept = [w for w in words if w not in _STOP] or words  # a query of only small words still works
    return list(dict.fromkeys(stem(w) for w in kept))


def _text(r: dict) -> str:
    return f"{r.get('verbatim') or ''} {r.get('stated_reason') or ''} {r.get('behaviour') or ''}"


def _bm25_rank(candidates: list[dict], terms: list[str]) -> tuple[list[dict], bool]:
    """Rank by how many query words match, then BM25 score. Partial matches are kept, after full ones."""
    docs = [_tokens(_text(r)) for r in candidates]
    n = len(docs)
    avg = (sum(len(d) for d in docs) / n) if n else 1.0
    avg = avg or 1.0
    df = {t: sum(1 for d in docs if t in d) for t in terms}
    k1, b = 1.5, 0.75
    scored = []
    for r, d in zip(candidates, docs):
        counts = Counter(d)
        matched = [t for t in terms if counts[t]]
        if not matched:
            continue
        score = 0.0
        for t in matched:
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            f = counts[t]
            score += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * len(d) / avg))
        scored.append((len(matched), score, r))
    scored.sort(key=lambda x: (-x[0], -x[1], x[2]["record_id"]))
    exact = bool(scored) and scored[0][0] == len(terms)
    return [r for _, _, r in scored], exact


def search_ranked(
    rows: list[dict],
    query: str = "",
    sources: list[str] | None = None,
    categories: list[str] | None = None,
    themes: list[str] | None = None,
    intents: list[str] | None = None,
    roles: list[str] | None = None,
    core_only: bool = False,
) -> tuple[list[dict], bool]:
    """Filter, then (if there is a query) rank by keyword match.

    Returns (comments, exact). With a query, comments matching more of the words come first and comments
    matching only some still appear; `exact` is False when no comment contains every word (closest matches).
    Without a query, `exact` is True and the filtered rows come back in their original order.
    """
    kept = []
    for r in rows:
        if core_only and r["category"] not in CORE:
            continue
        if sources and r["source"] not in sources:
            continue
        if categories and r["category"] not in categories:
            continue
        if themes and r["theme_id"] not in themes:
            continue
        if intents and r["intent_to_rebook"] not in intents:
            continue
        if roles and (r["role"] or "untagged") not in roles:
            continue
        kept.append(r)
    terms = _query_terms(query)
    if not terms:
        return kept, True
    return _bm25_rank(kept, terms)


def search(rows: list[dict], *args, **kwargs) -> list[dict]:
    """Same as `search_ranked`, returning only the comments. `core_only` keeps the five main services."""
    return search_ranked(rows, *args, **kwargs)[0]


def role_summary(rows: list[dict]) -> dict:
    tagged = [r for r in rows if r["role"]]
    counts = Counter(r["role"] for r in tagged)
    return {"tagged": len(tagged), "total": len(rows), "counts": dict(counts)}


def pipeline_counts(rows: list[dict]) -> dict:
    llm = [r for r in rows if r.get("extraction_mode") == "llm"]
    return {
        "records": len(rows),
        "llm_extracted": len(llm),
        "models": sorted({r.get("model", "") for r in rows}),
        "prompt_versions": sorted({r.get("prompt_version", "") for r in rows}),
        "own_text_category": sum(r["own_text_category"] for r in rows),
        "core_own_text": len(core_rows(rows)),
        "with_stated_intent": sum(r["intent_to_rebook"] in ("yes", "no") for r in rows),
    }


# ---------- answers to the brief's questions (plain-language views) ----------
TOPIC_LABELS = {
    "quality": "Quality of the work",
    "professional_behaviour": "How the professional behaved",
    "trust": "Trust and safety",
    "pricing": "Price",
    "support": "Customer support",
    "expectations": "Expectations not met",
    "convenience": "Ease of booking",
    "cancellations": "Cancellations and no slots",
    "refunds": "Refunds",
    "reminders": "Reminders and timing",
    "switching_local": "Going to local providers",
}


def topic_rates(subset: list[dict]) -> dict[str, float]:
    """Share of comments in `subset` that carry each topic tag (a comment can carry several)."""
    if not subset:
        return {k: 0.0 for k in TOPIC_LABELS}
    return {k: sum(k in (r.get("theme_tags") or []) for r in subset) / len(subset) for k in TOPIC_LABELS}


def top_topics(subset: list[dict], n: int = 3) -> list[tuple[str, float]]:
    rates = topic_rates(subset)
    return sorted(((TOPIC_LABELS[k], v) for k, v in rates.items()), key=lambda x: -x[1])[:n]


def after_service(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["journey_stage"] == "post_service"]


def stage_share(rows: list[dict], stage: str) -> float:
    return sum(r["journey_stage"] == stage for r in rows) / len(rows)


def core_stated(rows: list[dict]) -> dict[str, list[dict]]:
    """Core-category comments that state whether they will use again (D7 Tier A), split by answer.

    Uses the five core categories from any basis, because here the category is not the thing being compared.
    """
    a = [r for r in rows if r["category"] in CORE and r["signal_tier"] == "A"]
    return {"lapse": [r for r in a if r["signal"] == "lapse"], "repeat": [r for r in a if r["signal"] == "repeat"]}


def returner_vs_leaver(rows: list[dict]) -> list[dict]:
    g = core_stated(rows)
    lapse, repeat = topic_rates(g["lapse"]), topic_rates(g["repeat"])
    out = [
        {"topic": TOPIC_LABELS[k], "leave": lapse[k], "return": repeat[k], "gap": lapse[k] - repeat[k]}
        for k in TOPIC_LABELS
    ]
    return sorted(out, key=lambda r: -abs(r["gap"]))


def quotes(subset: list[dict], n: int = 3, min_len: int = 70, max_len: int = 320, per_source: int = 2) -> list[dict]:
    """Readable examples: customers first, most confident extraction first, spread across sources."""
    ranked = sorted(
        (r for r in subset if min_len <= len(r.get("verbatim") or "") <= 1200),
        key=lambda r: (r["role"] not in ("customer", None), -(r.get("confidence") or 0), r["record_id"]),
    )
    taken: list[dict] = []
    seen: Counter = Counter()
    for r in ranked:
        if seen[r["source"]] >= per_source:
            continue
        seen[r["source"]] += 1
        taken.append({**r, "snippet": (r["verbatim"] if len(r["verbatim"]) <= max_len else r["verbatim"][:max_len].rsplit(" ", 1)[0] + "…")})
        if len(taken) == n:
            break
    return taken


def tag_rows(rows: list[dict], tag: str) -> list[dict]:
    return [r for r in rows if tag in (r.get("theme_tags") or [])]


def tag_share_by_source(rows: list[dict], tag: str) -> dict[str, float]:
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["source"], []).append(r)
    return {s: sum(tag in (r.get("theme_tags") or []) for r in rs) / len(rs) for s, rs in by.items()}


def city_summary(rows: list[dict]) -> dict:
    known = [r for r in rows if r.get("city")]
    g = core_stated(rows)
    stated = Counter(r["city"] for r in g["lapse"] + g["repeat"] if r.get("city"))
    return {
        "known_share": len(known) / len(rows),
        "stated_by_city": stated.most_common(),
        "comparable_cities": [c for c, n in stated.items() if n >= MIN_BASE],
    }


_NEED_PLAIN = {
    "pricing": "Fair, clear prices",
    "quality": "Work done properly, every time",
    "professional_behaviour": "Professionals who turn up and behave well",
    "support": "A real person who answers",
    "cancellations": "Slots that are there when you book",
    "refunds": "Refunds that arrive",
    "trust": "Safety and warranty you can rely on",
    "expectations": "Knowing what to expect",
    "convenience": "Easier booking and rescheduling",
    "reminders": "Reminders when it is time again",
    "switching_local": "A reason to stay with Urban Company",
}
_PRIORITY = (
    "refunds", "cancellations", "support", "pricing", "professional_behaviour", "trust",
    "expectations", "quality", "convenience", "reminders", "switching_local",
)


def unmet_needs(rows: list[dict], n: int = 5) -> list[tuple[str, float]]:
    """Main need per comment (same priority order as the committed insights), excluding 'other'."""
    counts: Counter = Counter()
    for r in rows:
        tags = r.get("theme_tags") or []
        for t in _PRIORITY:
            if t in tags:
                counts[t] += 1
                break
    total = len(rows)
    return [(_NEED_PLAIN[k], v / total) for k, v in counts.most_common(n)]


def funnel(rows: list[dict]) -> list[tuple[str, int, str]]:
    """Steps from all comments to the comments we can actually use. The steps are different cuts
    of the data, not strict subsets (e.g. the 436 includes other services; the 863 includes short
    comments that were never grouped into topics)."""
    themed = sum(r["theme_id"] != "T00" for r in rows)
    stated = sum(r["signal_tier"] == "A" for r in rows)
    g = core_stated(rows)
    return [
        ("Comments read", len(rows), "App stores, Reddit and YouTube"),
        ("Grouped into topics", themed, "Long enough to group by meaning (60+ characters)"),
        ("On the five main services", len(core_rows(rows)), "Service named in the comment itself"),
        ("Say what they'll do", stated, "Will book again, or won't, on any service"),
        ("Usable for the main question", len(g["lapse"]) + len(g["repeat"]),
         "On a main service and say what they'll do"),
    ]


def leaver_topics(rows: list[dict]) -> dict[str, list[dict]]:
    """Topics that mostly show up among people who won't return, versus topics both groups raise.

    separate: almost absent among returners (under 10%) yet raised by at least 20% of leavers.
    common:   raised by at least 35% of both groups, so common to everyone who writes.
    """
    out = {"separate": [], "common": []}
    for r in returner_vs_leaver(rows):
        if r["return"] < 0.10 and r["leave"] >= 0.20:
            out["separate"].append(r)
        elif r["return"] >= 0.35 and r["leave"] >= 0.35:
            out["common"].append(r)
    out["separate"].sort(key=lambda r: -r["leave"])
    out["common"].sort(key=lambda r: -r["leave"])
    return out


# ---------- metric breakdown (the tree on the "Metric breakdown" tab) ----------
@lru_cache(maxsize=1)
def collection_info() -> dict:
    """When the comments were collected and which model read them (read from the committed data)."""
    stamps: list[str] = []
    path = DATA / "seed" / "real" / "collected.jsonl"
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if line.strip():
                    stamp = json.loads(line).get("collected_at")
                    if stamp:
                        stamps.append(stamp[:10])
    except OSError:
        pass
    models = sorted({r.get("model", "") for r in load_rows()})
    return {"first": min(stamps) if stamps else None, "last": max(stamps) if stamps else None, "models": models}


def metric_boxes(rows: list[dict], clear_cases: int) -> list[dict]:
    """The five links that must all hold for a repeat booking, plus the foundation underneath.

    status: green = well supported, amber = partial, grey = unknown (set by the owner).
    `interview` is the row each non-green box adds to the interviews tab.
    """
    pre = stage_share(rows, "pre_booking")
    canc = len(tag_rows(rows, "cancellations")) / len(rows)
    n_local = len(tag_rows(rows, "switching_local"))
    return [
        {
            "key": "need", "title": "A need arises", "status": "grey", "influence": "Partly",
            "influence_note": "we can't create a need, but can help people notice one coming",
            "measure": "Interviews: what set off the last need, and how long since the one before.",
            "interview": ("How and when does a household decide it needs a service?",
                          f"Only {pre:.0%} of comments are about the time before booking.",
                          "People describe a trigger (season, a breakdown, a reminder) and how long before they act."),
        },
        {
            "key": "knows", "title": "Knows Urban Company offers the service", "status": "grey", "influence": "Yes",
            "influence_note": "by showing what is offered, without any offer or discount",
            "measure": "Interviews: which services they thought Urban Company offers. Public: 'didn't know they do this' comments.",
            "interview": ("Did they know Urban Company offers the services they needed, and how did they first find it?",
                          "Public comments almost never say.",
                          "Clear answers from most interviewees, including services they didn't know were offered."),
        },
        {
            "key": "thinks", "title": "Thinks of Urban Company when the need arises", "status": "amber", "influence": "Yes",
            "influence_note": "a customer-side reminder or plan can bring it to mind",
            "measure": "Interviews: what they thought of first. MVP test: did they come back at the right moment.",
            "interview": ("When the need came up, did they think of Urban Company, or forget when it was due and who to call?",
                          "Customers with no problem leave no comment. This is the main idea we are testing.",
                          "At least half of the household-service customers who didn't rebook, and at least 2 people, give timing or 'who to call' as a reason."),
        },
        {
            "key": "chooses", "title": "Chooses Urban Company over a local provider, family or WhatsApp group", "status": "amber",
            "influence": "Partly", "influence_note": "we can help people compare, but can't change price",
            "measure": f"Interviews: who they called and why. Public: {n_local:,} comments mention local options ({clear_cases} clear cases).",
            "interview": ("Where do they go instead: local provider, neighbour, family, WhatsApp group, and why?",
                          f"Only {clear_cases} clear cases, and we can't tell how many more.",
                          "Named alternatives and why they were chosen."),
        },
        {
            "key": "completes", "title": "The booking completes", "status": "amber", "influence": "Partly",
            "influence_note": "we can help plan around busy slots; supply is out of scope",
            "measure": f"Public: {canc:.0%} of comments mention cancellations or no slots. Interviews: did it go through, and what got in the way.",
            "interview": ("When they tried to book again, did the booking go through? What got in the way?",
                          f"Only {canc:.0%} of comments mention cancellations or no slots, and those are complaints.",
                          "Interviewees describe a booking that failed, was cancelled or found no slot, or say none of this happened."),
        },
        {
            "key": "first", "title": "The first booking was acceptable", "status": "green", "influence": "No",
            "influence_note": "that is service quality, outside a customer-side solution",
            "measure": "Public: comments about quality and behaviour. Interviews: how they describe the first visit.",
            "note": "Well supported for complaint-driven churn only.",
            "interview": None,
        },
    ]


# ---------- opportunity areas and the AI evidence log ----------
@lru_cache(maxsize=1)
def load_insights() -> dict:
    return _read_json(PROCESSED / "insights.json")


@lru_cache(maxsize=1)
def theme_meta() -> dict:
    meta = _read_json(CLUSTERS / "theme_map.json")
    return {"embedding_model": meta.get("embedding_model"), "k": meta.get("k")}


def _any_tag(rows: list[dict], *tags: str) -> list[dict]:
    return [r for r in rows if any(t in (r.get("theme_tags") or []) for t in tags)]


def _breakdown(subset: list[dict]) -> tuple[list[tuple[str, int]], list[tuple[str, float]], float | None]:
    """Top services (counts), top sources (shares) and the share with a positive or neutral tone."""
    if not subset:
        return [], [], None
    services = Counter(ALL_CATEGORIES.get(r["category"], r["category"]) for r in subset).most_common(3)
    sources = [(s, n / len(subset)) for s, n in Counter(r["source"] for r in subset).most_common(3)]
    calm = sum(r["emotion"] in ("positive", "neutral") for r in subset) / len(subset)
    return services, sources, calm


_EVIDENCE_RANK = {"Clear": 0, "Partial": 1, "Interviews needed": 2}
_NOTHING_RANK = {"Yes": 0, "Unclear": 1, "No": 2}


def opportunity_areas(rows: list[dict], clear_cases: int) -> list[dict]:
    """Candidate opportunities, ordered by evidence strength, then by whether they apply when nothing
    went wrong, then by number of supporting comments. There is no score or weighting."""
    box = {b["key"]: b["title"] for b in metric_boxes(rows, clear_cases)}
    reminders = tag_rows(rows, "reminders")
    support_refunds = _any_tag(rows, "support", "refunds")
    cancels = tag_rows(rows, "cancellations")
    local = [r for r in tag_rows(rows, "switching_local") if r["category"] in ("ac_appliance", "repairs_handyman")]
    n_support, n_refunds = len(tag_rows(rows, "support")), len(tag_rows(rows, "refunds"))
    no_show_topic = sum(r["theme_id"] == "T05" for r in rows)

    def entry(key, title, affects, subset, evidence, influence, influence_note, nothing, nothing_note, count_note=""):
        services, sources, calm = _breakdown(subset) if subset is not None else ([], [], None)
        return {
            "key": key, "title": title, "affects": affects,
            "comments": None if subset is None else len(subset),
            "share": None if subset is None else len(subset) / len(rows),
            "count_note": count_note, "services": services, "sources": sources, "calm_share": calm,
            "evidence": evidence, "influence": influence, "influence_note": influence_note,
            "nothing_wrong": nothing, "nothing_note": nothing_note,
        }

    items = [
        entry("thinks", "Customers don't think of Urban Company when the next need arises", box["thinks"], reminders,
              "Interviews needed", "Yes", "a customer-side reminder or plan can bring it to mind", "Yes",
              "Forgetting needs no bad experience.", "Comments that mention reminders or timing."),
        entry("knows", "Customers don't know Urban Company covers the next service", box["knows"], None,
              "Interviews needed", "Yes", "by showing what is offered, without any offer or discount", "Yes",
              "Not knowing needs no bad experience.", "Not measured: the comments have no field for this."),
        entry("support", "Support and refund problems after the booking", box["first"], support_refunds,
              "Partial", "No", "fixing support and refunds is Urban Company's job, outside a customer-side solution", "No",
              "These are problems by definition.",
              f"Support {n_support:,}, refunds {n_refunds:,}; some comments mention both. "
              "They separate leavers from returners, in small groups."),
        entry("cancel", "Cancellations and no-shows", box["completes"], cancels,
              "Partial", "Partly", "we can help plan around busy slots; supply is out of scope", "No",
              "A cancelled or missed visit is something going wrong.",
              f"Cancellations only. The no-show topic has {no_show_topic:,} comments but only about 6 of 16 sampled fit, so it is not added."),
        entry("local", "Customers switching to local providers for AC or repairs", box["chooses"], local,
              "Partial", "Partly", "we can help people compare, but can't change price", "Unclear",
              "The comments can't tell whether anything went wrong.",
              f"AC and repairs comments that mention local options. Across all services, {clear_cases} clearly left."),
    ]
    items.sort(key=lambda o: (_EVIDENCE_RANK[o["evidence"]], _NOTHING_RANK[o["nothing_wrong"]], -(o["comments"] or 0)))
    return items


def evidence_log(rows: list[dict]) -> list[dict]:
    """The AI evidence log: one entry per step. Facts from the decision log are quoted as recorded
    there; sizes and shares are computed from the data."""
    n = len(rows)
    counts = pipeline_counts(rows)
    insights = load_insights()
    meta = theme_meta()
    roles = role_summary(rows)
    themed = sum(r["theme_id"] != "T00" for r in rows)
    core = core_rows(rows)
    reddit_core = sum(r["source"].startswith("Reddit") for r in core) / len(core)
    play = sum(r["source"].startswith("Google Play") for r in rows) / n
    unspecified = sum(r["category"] == "unspecified" for r in rows) / n
    no_intent = sum(r["intent_to_rebook"] == "unclear" for r in rows) / n
    low_conf = insights["confidence"]["low_confidence_share"]
    g = core_stated(rows)
    return [
        {"step": "Collect", "status": "Done",
         "ai": "No AI reads comments here. Scripts and official APIs collect them; a search service was used only to find Reddit thread links.",
         "model": "None", "sample": f"{n:,} comments from 4 sources (company filings kept apart)",
         "human": "Owner saved each Reddit thread by hand from their own browser and typed in 463 App Store reviews. Each source's rules were checked and logged.",
         "accuracy": "Not applicable (no AI)",
         "corrected": "Reddit text was HTML-escaped in 143 of 511 early rows; fixed and re-read. A tagged Excel of reviews was not used because its labels came from star ratings.",
         "failures": f"Google Play ({play:.0%} of the data) comes from an unofficial scraper. Trustpilot and X were left out. Reddit coverage is uneven and captured by hand."},
        {"step": "Read", "status": "Done",
         "ai": "Filled the same form for every comment: reason, what they'll do, service, mood, topics, confidence.",
         "model": f"{', '.join(counts['models'])}; prompt {', '.join(counts['prompt_versions'])}",
         "sample": f"{counts['llm_extracted']:,} (all comments)",
         "human": "No field-by-field check against hand labels yet (see the last row).", "accuracy": "Not measured",
         "corrected": "The form had no 'who is writing' field, so a separate step was added (see Check). Service is taken from the comment's own words where possible and flagged when it comes from the thread.",
         "failures": f"{unspecified:.0%} of comments name no service, {no_intent:.0%} say nothing about rebooking, and {low_conf:.0%} of readings carry a low confidence score from the model itself."},
        {"step": "Group", "status": "Done",
         "ai": "Grouped comments by meaning and wrote a name for each group.",
         "model": f"{meta['embedding_model']} ({meta['k']} groups); names by claude-sonnet-5-5, prompt cluster-label-v2",
         "sample": f"{themed:,} comments of 60+ characters; {n - themed:,} short comments not grouped",
         "human": "Owner rated 133 of 160 sample comments.",
         "accuracy": "Sampled comments that fit their topic: 6 to 16 of 16 per topic (lowest: the no-show topic, 6 of 16)",
         "corrected": "Two topics merged into one; one topic renamed. Owner confirmed two topics as chatter, not customer experience.",
         "failures": "Groups follow where a comment came from as well as what it says. About 40% of grouped comments are forum or video chatter. InstaHelp and worker comments leak into customer topics."},
        {"step": "Count", "status": "Done",
         "ai": "None. Code does all the counting, using fixed rules, including plain word patterns for repeat and stopping wording.",
         "model": "None (fixed rules in code)",
         "sample": f"{len(core):,} main-service comments; {counts['with_stated_intent']:,} comments say what they'll do; {len(g['lapse']) + len(g['repeat'])} of them on main services",
         "human": "Owner approved the definition. Every indirect-signal match among main-service comments was read by hand (11 rows).",
         "accuracy": "Indirect signals about 55–60% right (about 6 right, 4 wrong, 1 unclear of 11)",
         "corrected": "Two indirect signals dropped after spot-checks: long customer tenure and the 'switching local' tag. Wording rules were tightened after they matched app bugs and product attempts.",
         "failures": f"Only about 1 in 5 main-service comments says what the person will do. Reddit is {reddit_core:.0%} of main-service comments. Pest control can't be ranked."},
        {"step": "Check · who is writing", "status": "Done",
         "ai": "Labelled who wrote each comment: customer, worker, would-be worker, would-be customer, just commenting, unclear.",
         "model": "claude-haiku-5-5; prompt respondent-role-v2",
         "sample": f"{roles['tagged']:,} comments labelled; {roles['total'] - roles['tagged']:,} short comments not labelled",
         "human": "Read every worker and would-be-worker label.",
         "accuracy": "Worker label about 15 of 16 right in the first read; incomplete (2 of 4 known ex-employee comments caught)",
         "corrected": "The first version called would-be customers would-be workers (about 12 of 26 wrong). Adding a would-be-customer label fixed it.",
         "failures": "Misses workers whose status is only implied. Customer and bystander labels were not spot-checked."},
        {"step": "Check · interviews", "status": "In progress", "ai": "None.", "model": "None",
         "sample": "5 to 6 interviews planned",
         "human": "Interviews test whether the engine's findings hold, using a rule written before they started.",
         "accuracy": "Not measured (in progress)", "corrected": "Not yet.",
         "failures": "Small sample; customers who didn't rebook are hard to find."},
        {"step": "Check · hand-label accuracy", "status": "To do",
         "ai": "Compare the AI's reading with about 20 comments labelled by hand.",
         "model": "To be checked: claude-haiku-5-5, prompt extract-v3", "sample": "About 20 comments planned",
         "human": "To do: owner labels them without seeing the AI's answer.", "accuracy": "To do (not measured)",
         "corrected": "To do", "failures": "To do"},
    ]
