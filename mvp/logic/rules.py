"""Plain, deterministic helpers for the advisor's rules. No AI and no network: text in, facts out.

The model reads the note and reports needs, dates and factors. These helpers let the code check and decide:
whether wording is urgent, whether a repair is already arranged, which household factors the note states, how
often the person says they do a service, and whether a need is really named in the note.
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------- repairs
# Truly urgent safety wording: water leaking, sparking, gas smell, no power, not working at all.
URGENT = re.compile(
    r"\b(?:water\s+(?:is\s+)?leak\w*|leak(?:ing|s)?\s+(?:badly|everywhere|water)|burst\s+pipe|flood\w*|spark\w*|short[\s-]?circuit\w*"
    r"|gas\s+(?:smell|leak)\w*|smell\w*\s+(?:of\s+)?gas|burning\s+smell|smoke\s+(?:from|coming)|electric\s+shock"
    r"|no\s+(?:power|electricity|water|current|light)\b|power\s+(?:is\s+)?(?:out|cut|gone)|not\s+working\s+at\s+all|completely\s+(?:dead|broken)"
    r"|totally\s+dead|stopped\s+working\s+completely|band\s+ho\s+gaya)",
    re.I,
)
# Wording that says someone is already booked or coming.
ARRANGED = re.compile(
    r"\b(?:already\s+(?:booked|arranged|scheduled|called|sorted|fixed|handled)|(?:have|has|had|just)\s+(?:booked|arranged|scheduled)"
    r"|(?:is|are|been)\s+(?:booked|arranged|scheduled)|booked\s+(?:a|an|the|for)\b|appointment\s+(?:is\s+)?(?:set|fixed|booked|for|on)"
    r"|(?:plumber|electrician|technician|carpenter|mechanic|painter|handyman|someone|somebody|man|guy|person|team)\s+(?:is\s+|will\s+be\s+)?(?:coming|visiting|arriving|comes|called)"
    r"|(?:coming|visiting|arriving)\s+(?:tomorrow|today|tonight|on\s+\w+|this\s+\w+)\s*(?:to\s+(?:fix|repair|check))?)",
    re.I,
)


def is_urgent(text: str) -> bool:
    return bool(URGENT.search(text or ""))


def arranged_in_note(note: str) -> bool:
    """True if the note says somebody is already booked or coming. The model may only claim 'already arranged'
    when this is true, so the reason never claims a repair is in hand when the note does not say so."""
    return bool(ARRANGED.search(note or ""))


# ---------------------------------------------------------------- household factors
FACTOR_PATTERNS = {
    "small_children": r"\b(?:small|young|little|tiny)\s+(?:child|children|kids?|baby|babies)\b|\b(?:toddlers?|infants?|newborns?|babies|baby|kids?|child|children)\b|\bbachch\w+|\bbacche\b|बच्च\w*",
    "pets": r"\b(?:pets?|dogs?|cats?|puppy|puppies|kittens?|parrots?)\b|कुत्त\w*|बिल्ली|पालतू",
    "smokers": r"\b(?:smokers?|smokes|smoking|chain[\s-]smok\w+)\b",
    "large_family": r"\b(?:large|big|joint|extended)\s+family\b|\bfamily\s+of\s+(?:[5-9]|\d{2})\b|\b(?:[5-9]|\d{2})\s+(?:people|members|of\s+us)\b",
    "heavy_daily_use": r"\bheavy\s+(?:daily\s+)?(?:use|usage)\b|\b(?:used|runs?|running|on)\s+(?:daily|every\s+day|all\s+day|all\s+night|24\s*[x/]\s*7|round\s+the\s+clock)\b|\b(?:daily|everyday)\s+use\b",
    "dusty_area": r"\b(?:dusty|dust|construction\s+(?:nearby|next\s+door|site))\b",
    "older_building": r"\b(?:old|older|ageing|aging|purani)\s+(?:building|house|flat|apartment|home|society)\b",
    "ground_floor": r"\bground\s+floor\b",
    "near_drains": r"\b(?:near|next\s+to|beside)\s+(?:a\s+|the\s+)?(?:drains?|nala|nullah|sewer|gutter)\b",
    "heavy_cooking": r"\b(?:heavy|lots\s+of|a\s+lot\s+of|daily|deep)\s+(?:cooking|frying)\b|\bcook\s+(?:a\s+lot|daily|every\s+day)\b",
    "recent_move": r"\b(?:just\s+|recently\s+)?(?:moved|shifted|moving)\s+(?:in|into)\b|\bnew\s+(?:home|flat|house|apartment)\b|\bhousewarming\b",
    "renovation": r"\brenovat\w*|\bremodel\w*|\binterior\s+work\b|\bconstruction\s+(?:work\s+)?(?:finished|done|completed)\b",
}
FACTOR_PHRASE = {
    "small_children": "small children", "pets": "pets", "smokers": "smokers at home", "large_family": "a large household",
    "heavy_daily_use": "heavy daily use", "dusty_area": "a dusty area", "older_building": "an older building",
    "ground_floor": "a ground-floor home", "near_drains": "drains nearby", "heavy_cooking": "heavy cooking",
    "recent_move": "a recent move", "renovation": "a recent renovation",
}
_FACTOR_RE = {k: re.compile(v, re.I) for k, v in FACTOR_PATTERNS.items()}
_NEGATION = re.compile(r"(?:\bno\b|\bnot\b|\bwithout\b|n't\b|\bnever\b|\bnahi\b|\bnahin\b)[^.;\n]{0,20}$", re.I)


def household_factors(note: str, from_model=None) -> set[str]:
    """The household factors the note states, anywhere in it (not only next to the service they affect).

    Found by plain pattern matching, so the same note always gives the same set. "No pets" does not count.
    Factors the model lists are added if they are known ones.
    """
    found = set()
    note = note or ""
    for key, pattern in _FACTOR_RE.items():
        for m in pattern.finditer(note):
            if not _NEGATION.search(note[max(0, m.start() - 30):m.start()]):
                found.add(key)
                break
    for key in from_model or []:
        if isinstance(key, str) and key in FACTOR_PATTERNS:
            found.add(key)
    return found


def apply_factors(entry: dict, factors: set[str]) -> tuple[dict, dict | None]:
    """The cycle entry to use when the note states household factors the entry lists.

    Returns (entry, info). With a matching rule the range becomes at most the rule's days (the shortest matching
    rule wins) and info says which factors applied. Without one, the entry is returned unchanged and info is None.
    """
    matching = [r for r in entry.get("shorter_if_rules") or [] if set(r.get("factors", [])) & factors]
    rng = entry.get("typical_range_days")
    if not matching or not (isinstance(rng, list) and len(rng) == 2):
        return entry, None
    rule = min(matching, key=lambda r: r["days"])
    days = int(rule["days"])
    present = [FACTOR_PHRASE[f] for f in rule["factors"] if f in factors and f in FACTOR_PHRASE]
    changed = dict(entry)
    changed["typical_range_days"] = [min(int(rng[0]), days), min(int(rng[1]), days)]
    return changed, {"days": days, "text": " and ".join(present), "original": [int(rng[0]), int(rng[1])]}
