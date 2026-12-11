"""Resolve relative time words ("last summer", "two weeks ago", "in two weeks", "in September") in code.

The AI is told what each phrase means instead of working it out itself, and the app overrides any date the
AI gives for a phrase it recognises. Pure Python: no network, no AI.

Seasons (India): summer is 1 Mar to 30 Jun, monsoon is 1 Jul to 30 Sep, winter is 1 Nov to the end of Feb.
"Last summer" means the most recent summer that has already passed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
UNIT_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
SLACK_DAYS = {"day": 0, "week": 3, "month": 15, "year": 182}  # "2 months ago" is about, not exactly, 60 days
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "couple of": 2, "a couple of": 2, "few": 3, "a few": 3}
_NUM = r"(?:\d+|a couple of|a few|couple of|few|an?|one|two|three|four|five|six|seven|eight|nine|ten)"
_MONTH_NAMES = "|".join(MONTHS)

_LAST_SEASON = re.compile(r"\blast\s+(summer|monsoon|winter)\b", re.I)
_LAST_UNIT = re.compile(r"\blast\s+(year|month)\b", re.I)
_AGO = re.compile(rf"\b({_NUM})\s+(day|week|month|year)s?\s+ago\b", re.I)
_IN_FUTURE = re.compile(rf"\bin\s+({_NUM})\s+(day|week|month)s?\b", re.I)
_NEXT_UNIT = re.compile(r"\bnext\s+(week|month)\b", re.I)
_MONTH_WORD = re.compile(rf"\b(in|last|next)\s+({_MONTH_NAMES})\b(?!\s*,?\s*\d{{4}})", re.I)


@dataclass
class TimeRef:
    phrase: str  # the words as found in the note, lower case
    kind: str  # "past" or "future"
    start: date
    end: date
    label: str  # what the phrase was taken to mean, for example "summer 2026"
    alt: "TimeRef | None" = None  # a second reasonable reading (an unqualified month name)


def fmt(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def _month_end(year: int, month: int) -> date:
    first_of_next = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return first_of_next - timedelta(days=1)


def season_range(season: str, year: int) -> tuple[date, date]:
    if season == "summer":
        return date(year, 3, 1), date(year, 6, 30)
    if season == "monsoon":
        return date(year, 7, 1), date(year, 9, 30)
    return date(year, 11, 1), _month_end(year + 1, 2)  # winter runs into the next year


def _season_label(season: str, start: date) -> str:
    return f"winter {start.year}-{str(start.year + 1)[2:]}" if season == "winter" else f"{season} {start.year}"


def _count(word: str) -> tuple[int, int]:
    """(low, high) number of units: 'a few' is 2 to 4, 'two' is 2 to 2."""
    word = " ".join(word.lower().split())
    if word in ("few", "a few"):
        return 2, 4
    n = int(word) if word.isdigit() else NUMBER_WORDS[word]
    return n, n


def _phrase(match: re.Match) -> str:
    return " ".join(match.group(0).lower().split())


def _past_month(month: int, today: date, fully_passed: bool) -> TimeRef:
    if fully_passed:
        year = today.year if _month_end(today.year, month) < today else today.year - 1
    else:
        year = today.year if date(today.year, month, 1) <= today else today.year - 1
    start = date(year, month, 1)
    return TimeRef("", "past", start, min(_month_end(year, month), today), f"{MONTHS[month - 1].capitalize()} {year}")


def _next_month(month: int, today: date) -> TimeRef:
    year = today.year if date(today.year, month, 1) > today else today.year + 1
    return TimeRef("", "future", date(year, month, 1), _month_end(year, month), f"{MONTHS[month - 1].capitalize()} {year}")


def resolve_time_phrases(note: str, today: date) -> list[TimeRef]:
    """Find relative time words in the note and say what each means, relative to today."""
    refs: dict[str, TimeRef] = {}

    for m in _LAST_SEASON.finditer(note):
        season = m.group(1).lower()
        for year in range(today.year, today.year - 4, -1):
            start, end = season_range(season, year)
            if end < today:  # the most recent one that has already passed
                refs[_phrase(m)] = TimeRef(_phrase(m), "past", start, end, _season_label(season, start))
                break

    for m in _LAST_UNIT.finditer(note):
        if m.group(1).lower() == "year":
            start, end, label = date(today.year - 1, 1, 1), date(today.year - 1, 12, 31), str(today.year - 1)
        else:
            year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
            start, end, label = date(year, month, 1), _month_end(year, month), f"{MONTHS[month - 1].capitalize()} {year}"
        refs[_phrase(m)] = TimeRef(_phrase(m), "past", start, end, label)

    for m in _AGO.finditer(note):
        low, high = _count(m.group(1))
        unit = m.group(2).lower()
        start = today - timedelta(days=high * UNIT_DAYS[unit] + SLACK_DAYS[unit])
        end = min(today, today - timedelta(days=low * UNIT_DAYS[unit] - SLACK_DAYS[unit]))
        mid = start + (end - start) / 2
        refs[_phrase(m)] = TimeRef(_phrase(m), "past", start, end, f"around {fmt(mid)}")

    for m in _IN_FUTURE.finditer(note):
        low, high = _count(m.group(1))
        unit = m.group(2).lower()
        start = today + timedelta(days=low * UNIT_DAYS[unit])
        end = today + timedelta(days=high * UNIT_DAYS[unit])
        refs[_phrase(m)] = TimeRef(_phrase(m), "future", start, end, fmt(start))

    for m in _NEXT_UNIT.finditer(note):
        if m.group(1).lower() == "week":
            start, end = today + timedelta(days=7), today + timedelta(days=7)
            label = fmt(start)
        else:
            year, month = (today.year, today.month + 1) if today.month < 12 else (today.year + 1, 1)
            start, end = date(year, month, 1), _month_end(year, month)
            label = f"{MONTHS[month - 1].capitalize()} {year}"
        refs[_phrase(m)] = TimeRef(_phrase(m), "future", start, end, label)

    for m in _MONTH_WORD.finditer(note):
        mod, month = m.group(1).lower(), MONTHS.index(m.group(2).lower()) + 1
        phrase = _phrase(m)
        if mod == "last":
            ref = _past_month(month, today, fully_passed=True)
        elif mod == "next":
            ref = _next_month(month, today)
        else:  # "in September" could mean the one just gone or the one coming: two readings
            ref = _past_month(month, today, fully_passed=False)
            ref.alt = _next_month(month, today)
            ref.alt.phrase = phrase
        ref.phrase = phrase
        refs[phrase] = ref

    return list(refs.values())


def resolved_block(refs: list[TimeRef]) -> str:
    """Lines added after the note so the AI uses the app's reading of each time phrase."""
    if not refs:
        return ""
    lines = []
    for r in refs:
        if r.alt is not None:
            lines.append(
                f'- "{r.phrase}" = {r.label} ({fmt(r.start)} to {fmt(r.end)}) if it already happened, '
                f"or {r.alt.label} if it is still to come; the app decides"
            )
        else:
            lines.append(f'- "{r.phrase}" = {r.label} ({fmt(r.start)} to {fmt(r.end)})')
    return (
        "\n\nTime words resolved by the app (use these meanings; do not work them out yourself, and copy the "
        "phrase exactly into time_phrase):\n" + "\n".join(lines)
    )
