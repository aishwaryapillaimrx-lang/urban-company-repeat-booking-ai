"""Seed `theme_tags` with rules before the LLM layer sees an item.

Pre-tags are hints, not labels: the extractor may add or override them.
"""

from __future__ import annotations

import re
from typing import Iterable

THEME_TAXONOMY: tuple[str, ...] = (
    "cancellations",
    "refunds",
    "professional_behaviour",
    "support",
    "pricing",
    "reminders",
    "quality",
    "convenience",
    "expectations",
    "switching_local",
    "trust",
    "other",
)

_RULES: dict[str, tuple[str, ...]] = {
    "cancellations": (
        r"\bcancel",
        r"\breschedul",
        r"\bno[- ]show",
        r"did ?n[o']?t (turn up|show)",
        r"\blate\b",
        r"\bdelay",
    ),
    "refunds": (
        r"\brefund",
        r"\bmoney back\b",
        r"\bcharged\b",
        r"\bovercharg",
        r"\bcompensat",
        r"\bdeduct",
    ),
    "professional_behaviour": (
        r"\bbehaviou?r",
        r"\brude\b",
        r"\bpolite\b",
        r"\bunprofessional\b",
        r"\bhygiene\b",
        r"\buniform\b",
    ),
    "support": (
        r"\bsupport\b",
        r"\bcustomer care\b",
        r"\bchat\b",
        r"\bhelpline\b",
        r"\bcomplaint",
        r"\bescalat",
        r"\bapp (issue|problem)",
    ),
    "pricing": (
        r"\bprice",
        r"\bcost\b",
        r"\bexpensive\b",
        r"\bcheap",
        r"\bquote\b",
        r"\bbill\b",
        r"\bextra charge",
    ),
    "reminders": (
        r"\bremind",
        r"\bfollow[- ]?up\b",
        r"\bnotification",
        r"\bservice due\b",
        r"\bamc\b",
        r"\bannual maintenance",
    ),
    "quality": (
        r"\bquality\b",
        r"\bdirty\b",
        r"\bbroken\b",
        r"\bleak",
        r"\bredo\b",
        r"\bwarranty\b",
        r"\bdamage",
        r"\bincomplete\b",
    ),
    "convenience": (
        r"\bconvenien",
        r"\beasy\b",
        r"\bquick\b",
        r"\bsame[- ]day\b",
        r"\btime slot\b",
        r"\bslot\b",
        r"\bavailability\b",
    ),
    "expectations": (
        r"\bexpect",
        r"\bpromis",
        r"what i (asked|booked) for",
        r"\bincomplete\b",
        r"\bnot done\b",
    ),
    "switching_local": (
        r"\blocal\b",
        r"\bneighbou?r",
        r"\bwhatsapp\b",
        r"\bfriend\b",
        r"\bfamily\b",
        r"\bhandyman\b",
        r"\bfound someone\b",
        r"\bswitched\b",
        r"\bprivate (guy|person|provider)",
        r"\bmaid\b",
        r"\bcarpenter\b",
    ),
    "trust": (
        r"\btrust\b",
        r"\bsafe\b",
        r"\bverified\b",
        r"\bbackground (check|verif)",
        r"\bguarantee\b",
        r"\bscam\b",
    ),
}


def pretag_themes(*texts: str | None) -> list[str]:
    blob = " ".join(t for t in texts if t).lower()
    if not blob.strip():
        return ["other"]
    tags = [theme for theme in THEME_TAXONOMY if theme in _RULES and any(
        re.search(pattern, blob) for pattern in _RULES[theme]
    )]
    return tags or ["other"]


def merge_tags(*groups: Iterable[str]) -> list[str]:
    seen = {tag for group in groups for tag in group if tag in THEME_TAXONOMY}
    return [theme for theme in THEME_TAXONOMY if theme in seen]
