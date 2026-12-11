"""Rebooking signal per row: an explicit statement plus auditable proxies, with the evidence tier.
`classify(row)` returns (signal, tier, basis): signal is "repeat", "lapse" or "none"."""
# The brief's metric is behavioural (a second completed booking within 90 days) and cannot be
# observed from public text. So each row is labelled with the best available evidence and its
# tier, and analysis can report the strong evidence on its own and with proxies added.
# Tiers (strongest first):
#   A  explicit   extractor's `intent_to_rebook` is yes / no
#   B  behaviour  the person describes what they did: repeat use of the service (positive) or
#                 stopping / uninstalling / refusing to use it (negative). Long tenure and the
#                 `switching_local` tag were tested and dropped (see docs/decision_log.md D7)
#   -  none       no usable signal; never imputed. Star rating and sentiment are not used here.
# `basis` names the rule that fired. Rules are plain regexes so every label can be audited.

from __future__ import annotations

import re

_COUNT = r"(?:\d+|two|three|four|five|six|many|several|multiple|a couple of|a lot of|couple of)"

# Repeat use must be tied to *using/booking/calling* the service. Bare "multiple times" is not
# enough: it also matches app bugs ("tried multiple times") and DIY attempts. "first time" and
# "1st time" are not repeats.
REPEAT_RE = re.compile(
    r"\b(?:"
    r"(?:2nd|3rd|4th|5th|[2-9]th|second|third|fourth|fifth) time (?:i |we )?(?:use|book|call|hire|order|avail)"
    r"|(?:used|booked|called|hired|availed|ordered|taken|had)\b[^.\n]{0,40}\b" + _COUNT + r" times"
    r"|(?:regular|repeat) customer"
    r"|always (?:book|use|call|hire)"
    r"|every (?:month|week|quarter)"
    r"|using (?:it |this |urban company |uc )?(?:since|for (?:\d+|two|three|four|five|several) (?:years?|months?))"
    r")",
    re.I,
)

# Explicit lapse only. NOT the `switching_local` tag: it marks talk about local alternatives
# (often favourable to UC), not that the person stopped using the platform.
LAPSE_RE = re.compile(
    r"\b(?:"
    r"uninstall(?:ed|ing)?"
    r"|stopped using (?:urban|uc|the app|them)"
    r"|stop using (?:urban|uc|the app)"
    r"|no longer (?:use|book|using) (?:urban|uc|the app|them|their)"
    r"|never (?:again|use|book) (?:urban|uc|with|from)"
    r"|(?:won'?t|will not|do not|don'?t) (?:use|book|recommend|ever use) (?:urban|uc|their|this app|them)"
    r"|deleted (?:the |my )?(?:urban company )?app"
    r"|left urban company|quit urban company"
    r")",
    re.I,
)


def classify(row: dict) -> tuple[str, str, str]:
    intent = row.get("intent_to_rebook")
    if intent == "yes":
        return "repeat", "A", "stated_yes"
    if intent == "no":
        return "lapse", "A", "stated_no"
    text = f"{row.get('behaviour') or ''} {row.get('verbatim') or ''}"
    lapse = bool(LAPSE_RE.search(text))
    repeat = bool(REPEAT_RE.search(text))
    if lapse and not repeat:
        return "lapse", "B", "lapse_wording"
    if repeat and not lapse:
        return "repeat", "B", "repeat_wording"
    return "none", "none", "conflict" if (lapse and repeat) else "no_signal"
