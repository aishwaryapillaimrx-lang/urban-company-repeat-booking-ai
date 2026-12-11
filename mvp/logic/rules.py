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
