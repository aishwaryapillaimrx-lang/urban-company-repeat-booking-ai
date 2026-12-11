"""Plain, deterministic helpers for the advisor's rules. No AI and no network: text in, facts out.

The model reads the note and reports needs, dates and factors. These helpers let the code check and decide:
whether wording is urgent, whether a repair is already arranged, which household factors the note states, how
often the person says they do a service, and whether a need is really named in the note.
"""

from __future__ import annotations

import json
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


# ---------------------------------------------------------------- reading the note: tokens, mentions, the person's own cycle
_STOP = {
    "the", "a", "an", "of", "and", "or", "for", "to", "in", "on", "at", "my", "our", "your", "with", "before", "after",
    "deep", "clean", "cleaning", "cleaned", "service", "servicing", "serviced", "help", "fix", "fixing", "repair", "need",
    "want", "get", "new", "home", "house", "whole", "full", "check", "maintenance", "work", "visit", "visiting", "coming",
    "arriving", "planned", "upcoming", "event", "occasion", "regular", "general", "professional", "pickup", "booking",
}
_TOKEN = re.compile(r"[a-z0-9]+|[ऀ-ॿ]+", re.I)
_SENTENCE_END = re.compile(r"[.!?;\n।]+")


def normalise(text: str) -> str:
    """Lower case, with a few spellings made equal (a/c, a.c.) so that word matching is simple."""
    text = (text or "").lower()
    text = re.sub(r"\ba\s*/\s*c\b|\ba\.c\.?", "ac", text)
    return text.replace("’", "'")


def stem(word: str) -> str:
    word = word.lower()
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            word = word[: -len(suffix)]
            break
    return word.rstrip("e") if len(word) > 3 else word


def _same(a: str, b: str) -> bool:
    return a == b or (len(a) >= 5 and len(b) >= 5 and a[:5] == b[:5])


def _sentences(text: str) -> list[tuple[int, list[tuple[str, int]]]]:
    """[(start offset, [(stem, char position)...])] one entry per sentence."""
    out, pos = [], 0
    for part in _SENTENCE_END.split(text):
        start = text.find(part, pos) if part else pos
        toks = [(stem(m.group()), start + m.start()) for m in _TOKEN.finditer(part)]
        if toks:
            out.append((start, toks))
        pos = start + len(part)
    return out


def alias_positions(note: str, aliases: list[str], window: int = 5) -> list[int]:
    """Character positions where an alias is named: all its words appear in one sentence within `window` words.

    A one-word alias is a plain word match, so "ac" is not found inside "place". A multi-word alias such as
    "bathroom clean" needs both words close together, so "pest control did the kitchen and bathrooms" does not
    count as asking for a bathroom clean.
    """
    text = normalise(note)
    found = []
    wanted = [[stem(t.group()) for t in _TOKEN.finditer(normalise(a))] for a in aliases or []]
    for _start, toks in _sentences(text):
        stems = [s for s, _ in toks]
        for alias in wanted:
            if not alias:
                continue
            for i, s in enumerate(stems):
                if not _same(s, alias[0]):
                    continue
                span = range(max(0, i - window), min(len(stems), i + window + 1))
                if all(any(_same(stems[j], a) for j in span) for a in alias[1:]):
                    found.append(toks[i][1])
    return sorted(set(found))


def name_positions(note: str, name: str) -> list[int]:
    """Positions of the name's meaningful words in the note (words such as 'clean' or 'service' do not count)."""
    words = [stem(t.group()) for t in _TOKEN.finditer(normalise(name)) if t.group().lower() not in _STOP]
    found = []
    for _start, toks in _sentences(normalise(note)):
        for s, p in toks:
            if any(_same(s, w) for w in words if w):
                found.append(p)
    return sorted(set(found))


def mentions(note: str, name: str, aliases: list[str] | None = None) -> list[int]:
    """Where the note names this need: by an alias when it has aliases, otherwise by the words of its name."""
    return alias_positions(note, aliases) if aliases else name_positions(note, name)


# ---- how often the person says they do it
_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "other": 2, "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "che": 6, "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
}
_NUM = r"(?:\d+|" + "|".join(re.escape(w) for w in sorted(_NUMBERS, key=len, reverse=True)) + ")"
_UNIT = (r"(?P<unit>weeks?|wks?|hafte|hafta|haftey|हफ्ते|हफ़्ते|हफ्ता|सप्ताह|months?|mahine|mahina|mahinay|महीने|महीना|माह"
         r"|years?|yrs?|saal|sal|varsh|साल|वर्ष|days?|din|दिन)(?![a-z])")
_UNIT_DAYS = [("w", 7), ("h", 7), ("हफ", 7), ("सप्ता", 7), ("m", 30), ("महीन", 30), ("माह", 30), ("y", 365), ("s", 365),
              ("साल", 365), ("वर्ष", 365), ("d", 1), ("दिन", 1)]
_WORD_CYCLES = {"weekly": 7, "fortnightly": 14, "biweekly": 14, "bi-weekly": 14, "monthly": 30, "quarterly": 91,
                "yearly": 365, "annually": 365, "half-yearly": 182, "half yearly": 182, "six-monthly": 182,
                "six monthly": 182, "halfyearly": 182}
_EVERY = re.compile(rf"(?<![a-z])(?:every|har|each|हर)\s*(?:(?P<n>{_NUM})\s*-?\s*)?{_UNIT}", re.I)
_TIMES = re.compile(rf"(?P<k>once|twice|(?:\d+|{'|'.join(list(_NUMBERS)[:12])})\s+times?)\s+(?:a|per|every|in\s+a|in\s+one)\s+{_UNIT}", re.I)
_MEIN = re.compile(rf"{_UNIT}\s+(?:mein|me|में)\s+(?:(?P<n>{_NUM})\s+)?(?:baar|bar|बार)", re.I)
_WORDS = re.compile(r"(?<![a-z])(" + "|".join(sorted((re.escape(w) for w in _WORD_CYCLES), key=len, reverse=True)) + r")(?![a-z])", re.I)


def _unit_days(unit: str) -> int:
    unit = unit.lower()
    for prefix, days in _UNIT_DAYS:
        if unit.startswith(prefix):
            return days
    return 30


def _count(token: str | None) -> int:
    if not token:
        return 1
    token = token.lower()
    return int(token) if token.isdigit() else _NUMBERS.get(token, 1)


def cycle_expressions(text: str) -> list[dict]:
    """Every 'how often' wording in the text, in English, Hinglish or Hindi, as {days, start, text}.

    'every two weeks', 'weekly', 'monthly', 'every 3 months', 'har do hafte', 'हर महीने', 'हर दो हफ्ते',
    'once a month', 'twice a year', 'mahine mein ek baar'.
    """
    text = (text or "")
    found = []
    for m in _EVERY.finditer(text):
        found.append({"days": _count(m.group("n")) * _unit_days(m.group("unit")), "start": m.start(), "text": m.group().strip()})
    for m in _TIMES.finditer(text):
        k = m.group("k").lower()
        times = 1 if k == "once" else 2 if k == "twice" else _count(k.split()[0])
        found.append({"days": max(1, round(_unit_days(m.group("unit")) / max(1, times))), "start": m.start(), "text": m.group().strip()})
    for m in _MEIN.finditer(text):
        found.append({"days": max(1, round(_unit_days(m.group("unit")) / _count(m.group("n")))), "start": m.start(), "text": m.group().strip()})
    for m in _WORDS.finditer(text):
        found.append({"days": _WORD_CYCLES[m.group(1).lower()], "start": m.start(), "text": m.group(1)})
    # the same wording found twice (for example "every month" and "monthly") is kept once, by position
    unique = {}
    for f in found:
        unique.setdefault(f["start"], f)
    return sorted(unique.values(), key=lambda f: f["start"])


def own_cycle(note: str, name: str, aliases: list[str] | None, model_phrase: str | None = None) -> dict | None:
    """How often the person says they do this service: {days, text}, or None.

    The model may quote the wording it used; the code parses that wording itself and only accepts it if the note
    really contains the same cycle. Without a quote, the wording must sit in the same sentence as the service and the
    nearest one to the service's name wins.
    """
    exprs = cycle_expressions(note)
    if not exprs:
        return None
    if model_phrase:
        quoted = cycle_expressions(model_phrase)
        if quoted:
            for e in exprs:
                if e["days"] == quoted[0]["days"]:
                    return {"days": e["days"], "text": e["text"]}
    spots = mentions(note, name, aliases)
    if not spots:
        return None
    best = None
    for e in exprs:
        for _start, toks in _sentences(normalise(note)):
            lo, hi = toks[0][1], toks[-1][1] + 1
            if not (lo <= e["start"] <= hi):
                continue
            near = [abs(p - e["start"]) for p in spots if lo <= p <= hi]
            if near and (best is None or min(near) < best[0]):
                best = (min(near), e)
    return {"days": best[1]["days"], "text": best[1]["text"]} if best else None


def cycle_words(days: int) -> str:
    """'every 2 weeks', 'every month', 'every 3 months', 'every 10 days'."""
    for size, unit in ((365, "year"), (30, "month"), (7, "week")):
        if days % size == 0:
            n = days // size
            return f"every {unit}" if n == 1 else f"every {n} {unit}s"
    return "every day" if days == 1 else f"every {days} days"


# ---------------------------------------------------------------- occasions and friendly wording
_OCCASION_GROUPS = [
    {"guest", "visitor", "relative", "friend", "family", "inlaw", "in-law", "parent", "cousin", "mehmaan", "rishtedar"},
    {"move", "moving", "moved", "shift", "shifting", "shifted", "relocat", "housewarming", "possession", "tenant"},
    {"diwali", "holi", "eid", "christmas", "navratri", "dussehra", "festival", "wedding", "shaadi", "party", "function",
     "puja", "pooja", "celebration", "newyear", "birthday", "anniversary", "ganesh", "durga", "onam", "pongal", "lohri",
     "baisakhi", "raksha", "bandhan", "janmashtami", "ramadan", "event", "gathering", "reception", "baby", "shower"},
]
_PROPER = ["raksha bandhan", "ganesh chaturthi", "durga puja", "new year", "diwali", "holi", "eid", "christmas", "navratri",
           "dussehra", "onam", "pongal", "lohri", "baisakhi", "janmashtami", "ramadan", "easter", "thanksgiving"]
_VERBS = {"visiting": "visit", "coming": "come", "arriving": "arrive", "staying": "stay", "coming over": "come over"}


def occasion_named(note: str, name: str) -> bool:
    """True if the note names this occasion: by its own words, or by a word from the same kind of occasion
    (guests, a move, a festival or a party), so 'Relatives visiting' matches a note about 'my in-laws are coming'."""
    if name_positions(note, name):
        return True
    mine = {stem(t.group()) for t in _TOKEN.finditer(normalise(name))}
    theirs = {stem(t.group()) for t in _TOKEN.finditer(normalise(note))}
    if "new" in mine and "year" in mine:
        mine.add("newyear")
    if "new" in theirs and "year" in theirs:
        theirs.add("newyear")
    for group in _OCCASION_GROUPS:
        if any(_same(a, g) for a in mine for g in group) and any(_same(b, g) for b in theirs for g in group):
            return True
    return False


def occasion_phrase(name: str) -> str:
    """The occasion as it reads after 'before' or 'until after': 'the relatives visit', 'Diwali', 'the New Year party'."""
    low = " ".join(tidy_label(name).lower().split())
    if not low:
        return "the occasion"
    m = re.match(r"^(?P<who>.+?)\s+(?P<verb>coming over|visiting|coming|arriving|staying)$", low)
    if m:
        return f"the {m.group('who')} {_VERBS[m.group('verb')]}"
    for proper in _PROPER:
        if proper in low:
            text = low.replace(proper, proper.title())
            return text if text == proper.title() else ("the " + text if not text.split()[0] in ("a", "an", "the", "my", "our") else text)
    if low.split()[0] in ("moving", "renovating", "shifting", "the", "a", "an", "my", "our", "your", "her", "his", "their"):
        return low
    return "the " + low


def with_article(phrase: str) -> str:
    """'bathroom deep clean' -> 'a bathroom deep clean'; mass nouns ('pest control') get none."""
    text = phrase.strip()
    if text and not (text.split()[0].isupper() and len(text.split()[0]) > 1):  # keep "AC", lower-case "Bathroom"
        text = text[0].lower() + text[1:]
    low = text.lower()
    if not low or low.split()[0] in ("a", "an", "the", "some", "any", "my"):
        return text
    if re.search(r"(control|cleaning|servicing|waxing|threading|help|paint|painting|polish|polishing)$", low):
        return text
    first = text.split()[0]
    initialism = first.isupper() and len(first) <= 3  # "AC" is read "ay-see": an AC service
    an = first[0] in "AEFHILMNORSX" if initialism else low[0] in "aeiou"
    return ("an " if an else "a ") + text


# ---------------------------------------------------------------- a new home or a finished renovation
SITUATION_NAMES = {"new_home": "Settling into a new home", "renovation": "After the renovation", "not_sure": "Getting started"}
SITUATION_REASONS = {
    "not_sure": "You aren't sure what needs doing, so I'd like to know where to start before suggesting anything.",
    "new_home": "You've just moved in, so I'd like to know what matters most before suggesting anything.",
    "renovation": "Your renovation has just finished, so I'd like to know what matters most before suggesting anything.",
}
SITUATION_QUESTION = {
    "not_sure": "What would you like help with first: cleaning, pest control, a repair, or something else?",
    "new_home": "What matters most to get sorted first in your new home: a deep clean, pest control, or something else?",
    "renovation": "What matters most to get sorted first after the renovation: a deep clean, pest control, or something else?",
}
_JUST_MOVED = re.compile(
    r"\b(?:just|recently|newly)\s+(?:moved|shifted)\b|\b(?:moved|shifted)\s+(?:in|into)\s+(?:a|my|our|the)?\s*new\b"
    r"|\bmoved\s+in\s+(?:yesterday|today|last\s+week|this\s+week|recently)\b|\bnew\s+(?:home|flat|house|apartment)\b|\bnaye?\s+(?:ghar|flat|makaan)\b|नए\s+(?:घर|फ्लैट|मकान)",
    re.I,
)
_JUST_RENOVATED = re.compile(
    r"\b(?:just|recently)\s+(?:finished|completed|done)\b[^.;]{0,30}\brenovat\w*|\brenovat\w*[^.;]{0,30}\b(?:done|finished|complete\w*|over|ended)\b"
    r"|\bpost[\s-]renovation\b|\bafter\s+(?:the\s+)?renovation\b",
    re.I,
)


def situation(note: str) -> str | None:
    """'new_home' if the note says I have just moved in, 'renovation' if a renovation has just finished, else None."""
    if _JUST_RENOVATED.search(note or ""):
        return "renovation"
    if _JUST_MOVED.search(note or ""):
        return "new_home"
    if _NOT_SURE.search(note or ""):
        return "not_sure"
    return None


# ---------------------------------------------------------------- evidence: the words in the note that support a need
import difflib
import unicodedata

EVIDENCE_MIN_RATIO = 0.85
EVIDENCE_FALLBACK_RATIO = 0.6
_UNITS = {"L", "M", "N"}  # letters, combining marks (Devanagari vowel signs) and digits are kept; everything else is a space


def normalise_text(text: str) -> str:
    """Unicode NFC, lower case, punctuation turned into spaces, spaces collapsed. Works in every script."""
    text = unicodedata.normalize("NFC", text or "").casefold()
    text = "".join(ch if unicodedata.category(ch)[0] in _UNITS else " " for ch in text)
    return " ".join(text.split())


def evidence_score(note: str, evidence: str) -> float:
    """How well the quoted evidence is found in the note: 1.0 if it is a substring after normalising, else the best
    fuzzy ratio over windows of the note's words (difflib). 0.0 if there is no evidence."""
    ev, nn = normalise_text(evidence), normalise_text(note)
    if not ev or not nn:
        return 0.0
    if ev in nn:
        return 1.0
    words, ev_words = nn.split(), ev.split()
    best = 0.0
    for size in {max(1, len(ev_words) - 1), len(ev_words), len(ev_words) + 1}:
        for i in range(0, max(1, len(words) - size + 1)):
            window = " ".join(words[i:i + size])
            best = max(best, difflib.SequenceMatcher(None, window, ev).ratio())
            if best >= 0.97:
                return best
    return best


def trim_evidence(text: str, limit_words: int = 12) -> str:
    return " ".join((text or "").split()[:limit_words])


def guess_evidence(note: str, name: str) -> str:
    """Only for the offline dry run and the tests, where no model writes evidence: the part of the note (a clause)
    that shares the most word beginnings with the need's name. Empty if nothing overlaps."""
    stems = {w[:4] for w in normalise_text(name).split() if len(w) > 2}
    best, best_n = "", 0
    for clause in re.split(r"[.;,\n]|\band\b|\bbut\b", note or ""):
        n = len(stems & {w[:4] for w in normalise_text(clause).split()})
        if n > best_n:
            best, best_n = clause.strip(), n
    return trim_evidence(best, 12)


def add_missing_evidence(note: str, raw):
    """Fill `evidence` where the key is absent (not where it is present but empty). Dry run and tests only."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return raw
    if isinstance(raw, dict) and isinstance(raw.get("needs"), list):
        for x in raw["needs"]:
            if isinstance(x, dict) and "evidence" not in x:
                x["evidence"] = guess_evidence(note, str(x.get("need") or ""))
    return raw


# ---------------------------------------------------------------- repairs need a concrete fault; habits are not repairs (D34)
# A concrete fault or object that is broken, in English, Hinglish (Latin letters) and Hindi (Devanagari). Plain word
# starts are used for the Devanagari words, because \b does not work reliably around Devanagari vowel signs.
FAULT = re.compile(
    r"\b(?:broke\w*|broken|leak\w*|drip\w*|noisy|noise|rattl\w*|squeak\w*|stuck|jam\w*|clog\w*|block(?:ed|age)|flicker\w*|spark\w*"
    r"|not\s+working|stopped\s+working|doesn'?t\s+work|won'?t\s+(?:start|turn|open|close)|dead|hinge|loose|cracked?|crack\w*|burst|short[\s-]?circuit\w*"
    r"|smell\w*|burning|smok\w*|overflow\w*|seep\w*|damp|fix\w*|repair\w*|replace\w*|tap|faucet|pipe|drain|fan|switch|socket|plug|lock|door|window"
    r"|geyser|fridge|washing\s+machine|chimney|light|bulb|wire|wiring|toota|tooti|tut\s+gaya|tapak\w*|aawaz|awaaz|khadkhad\w*|atka\w*|atak\w*"
    r"|kharab|kaam\s+nahi|band\s+ho|chal\s+nahi|jam\s+ho\w*|chingari|marammat|theek\s+karna|badalna|nal|pankha|darwaza|khidki)\b"
    r"|टूट|लीक|टपक|खराब|आवाज|अटक|जाम|काम\s+नहीं|बंद|चिंगारी|मरम्मत|ठीक\s+कर|बदल|नल|पंखा|दरवाज|खिड़की|बिजली|पाइप|नाली",
    re.I,
)
# A habit, a feeling or a worry: not a thing that is broken.
HABIT = re.compile(
    r"\b(?:never\s+(?:remember|get\s+around|have\s+time)\w*|always\s+(?:forget|late|miss|delay|put)\w*|keep\s+forgetting|forget\w*|forgot\w*"
    r"|(?:always|usually|often)\s+late|too\s+late|last\s+minute|worr(?:y|ied|ies)|stress\w*|anxious|nervous|overwhelm\w*|lazy|procrastinat\w*"
    r"|bhool\w*|bhul\w*|yaad\s+nahi|yaad\s+nahin|hamesha\s+late|chinta|tension|ghabra\w*|taal\w*)\b"
    r"|भूल|याद\s+नहीं|चिंता|हमेशा\s+देर|टाल|घबरा|परेशान",
    re.I,
)


def names_a_fault(text: str) -> bool:
    return bool(FAULT.search(text or "") or URGENT.search(text or ""))


def is_habit(text: str) -> bool:
    return bool(HABIT.search(text or ""))


# ---------------------------------------------------------------- dates with no year (D35)
_MONTH_FORMS = {
    1: "january|jan|janvari|जनवरी", 2: "february|feb|farvari|फरवरी|फ़रवरी", 3: "march|mar|मार्च", 4: "april|apr|aprail|अप्रैल",
    5: "may|मई", 6: "june|jun|जून", 7: "july|jul|julai|जुलाई", 8: "august|aug|agast|अगस्त",
    9: "september|sept|sep|sitambar|सितंबर|सितम्बर", 10: "october|oct|aktubar|अक्टूबर", 11: "november|nov|navambar|नवंबर|नवम्बर",
    12: "december|dec|disambar|दिसंबर|दिसम्बर",
}
_MONTH_LOOKUP = {form: m for m, forms in _MONTH_FORMS.items() for form in forms.split("|")}
_MONTH_ALT = "|".join(sorted(_MONTH_LOOKUP, key=len, reverse=True))
_DAY_FIRST = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({_MONTH_ALT})\.?(?![a-zA-Z])(?!\s*,?\s*\d{{4}})", re.I)
_MONTH_FIRST = re.compile(rf"(?<![a-zA-Z])({_MONTH_ALT})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?!\d)(?!\s*,?\s*\d{{4}})", re.I)


def yearless_dates(text: str) -> set[tuple[int, int]]:
    """(month, day) for each date the text states with a day and a month but no year: "5 Dec", "5th December",
    "December 5", "5 दिसंबर"."""
    found = set()
    for m in _DAY_FIRST.finditer(text or ""):
        found.add((_MONTH_LOOKUP[m.group(2).lower()], int(m.group(1))))
    for m in _MONTH_FIRST.finditer(text or ""):
        found.add((_MONTH_LOOKUP[m.group(1).lower()], int(m.group(2))))
    return {(mo, d) for mo, d in found if 1 <= d <= 31}


def pick_year(month: int, day: int, today, future: bool):
    """A date with no year. In the past sense (when something was last done): the most recent one on or before today.
    In the future sense (an event to come): the next one on or after today. None if no such date exists."""
    from datetime import date as _date
    step = 1 if future else -1
    year = today.year
    for _ in range(12):
        try:
            d = _date(year, month, day)
        except ValueError:
            year += step
            continue
        if (future and d >= today) or (not future and d <= today):
            return d
        year += step
    return None


# ---------------------------------------------------------------- tidy occasion labels and service names (D36)
_MONTH_WORDS = "january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
_DATE_BITS = re.compile(
    rf"\b(?:on|from|by|around|at|till|until)?\s*(?:the\s+)?\d{{1,2}}(?:st|nd|rd|th)?(?:\s+(?:of\s+)?(?:{_MONTH_WORDS}))?\b"
    rf"|\b(?:on|from|by|around|at)?\s*(?:{_MONTH_WORDS})\s+\d{{1,2}}(?:st|nd|rd|th)?\b",
    re.I,
)
_TAIL = re.compile(r"\s+\b(?:before|ahead\s+of|prior\s+to|for|until|till|after)\b.*$", re.I)


def tidy_label(text: str) -> str:
    """An occasion label with no brackets, dates or repeated words: "relatives' visit (guests) on the 20th" ->
    "relatives' visit"."""
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", text or "")
    t = _DATE_BITS.sub(" ", t)
    t = re.sub(r"\s+\b(?:on|from|by|around|at|till|until|in)\s*$", "", " ".join(t.split()), flags=re.I)
    seen, out = set(), []
    for w in t.split():
        key = w.lower().strip(".,;:")
        if key in seen and key not in ("the", "a", "an"):
            continue
        seen.add(key)
        out.append(w)
    return " ".join(out).strip(" ,.;:-")


def tidy_service(text: str) -> str:
    """A suggested service name without brackets or an occasion tail: "Deep clean before the festival" -> "Deep clean"."""
    t = re.sub(r"\([^)]*\)", " ", text or "")
    return " ".join(_TAIL.sub("", " ".join(t.split())).split()).strip(" ,.;:-")


_NOT_SURE = re.compile(
    r"\b(?:(?:don'?t|do\s+not|dont)\s+(?:really\s+)?know\s+(?:what|where|which)\b[^.;]{0,30}\b(?:need|do|start|book|fix|clean)\w*"
    r"|not\s+sure\s+(?:what|where|which)\b[^.;]{0,30}\b(?:need|do|start|book|fix|clean)\w*"
    r"|no\s+idea\s+(?:what|where)\b[^.;]{0,30}\b(?:need|do|start)\w*"
    r"|(?:kya|kaun\s+sa)\b[^.;]{0,25}\bpata\s+nahi\w*|samajh\s+nahi\s+aa\s+raha)"
    r"|(?:क्या|कौन\s+सा)[^.;।]{0,25}(?:पता\s+नहीं|समझ\s+नहीं)",
    re.I,
)


# ---------------------------------------------------------------- which language a note is written in (D38)
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")
_HINGLISH_WORDS = {"hai", "hain", "hu", "hoon", "ghar", "ka", "ki", "ke", "ko", "mein", "me", "nahi", "nahin", "kya", "karwana",
                   "karna", "karwani", "chahiye", "sab", "theek", "abhi", "aur", "bhi", "se", "pehle", "hua", "hui", "kab",
                   "kuch", "mujhe", "humein", "hum", "plan", "karun", "karu", "karoon", "lagta", "raha", "rahi", "rahe"}


def note_language(note: str) -> str:
    """'hi' for Devanagari, 'hinglish' for Hindi in Latin letters (several common Hindi words), else 'en'."""
    if len(_DEVANAGARI.findall(note or "")) >= 3:
        return "hi"
    words = set(normalise_text(note).split())
    return "hinglish" if len(words & (_HINGLISH_WORDS - {"plan", "me", "se", "hu", "kab"})) >= 2 else "en"


# ---------------------------------------------------------------- occasion words in a service name, and vague requests (D41)
_EXTRA_OCCASION_WORDS = {"tyohar", "tyauhar", "त्योहार", "दिवाली", "होली", "ईद", "शादी", "मेहमान", "पार्टी", "दीवाली", "क्रिसमस"}
_BEFORE_TAIL = re.compile(
    r"\b(?:before|ahead\s+of|prior\s+to)\s+(?:the\s+|a\s+|my\s+|our\s+|your\s+)?(?P<occ>[^.;,]+)$"
    r"|(?P<occ2>[A-Za-z]+(?:\s+[A-Za-z]+)?)\s+se\s+pehle\b"
    r"|(?P<occ3>[\u0900-\u097F]+(?:\s+[\u0900-\u097F]+)?)\s+से\s+पहले",
    re.I,
)


# Hinglish and Hindi occasion words, as the English labels used in questions.
_LOCAL_LABELS = {"tyohar": "the festival", "tyauhar": "the festival", "त्योहार": "the festival", "shaadi": "the wedding",
                 "शादी": "the wedding", "mehmaan": "your guests' visit", "मेहमान": "your guests' visit", "party": "the party",
                 "पार्टी": "the party", "diwali": "Diwali", "दिवाली": "Diwali", "दीवाली": "Diwali", "होली": "Holi", "ईद": "Eid",
                 "holi": "Holi", "eid": "Eid", "क्रिसमस": "Christmas"}


def is_occasion_words(text: str) -> bool:
    """True if the words are about an occasion: guests, a festival, a party, a wedding, a move..."""
    tokens = {stem(t.group()) for t in _TOKEN.finditer(normalise(text or ""))} | set(normalise_text(text).split())
    if "new" in tokens and "year" in tokens:
        tokens.add("newyear")
    if tokens & _EXTRA_OCCASION_WORDS:
        return True
    return any(_same(a, g) for a in tokens for group in _OCCASION_GROUPS for g in group)


def occasion_in_service_name(text: str) -> str | None:
    """The occasion a name or quote says a service is wanted before ("deep clean before the festival" -> "the festival",
    "Diwali se pehle sofa" -> "Diwali"), if those words are about an occasion; else None. It has no date."""
    m = _BEFORE_TAIL.search(" ".join((text or "").split()))
    if not m:
        return None
    label = tidy_label(m.group("occ") or m.group("occ2") or m.group("occ3") or "")
    label = _LOCAL_LABELS.get(label.lower(), label)
    return label if label and is_occasion_words(label) else None


def known_date_occasion(text: str) -> bool:
    """A named festival or occasion whose date or season is widely known (Diwali, Holi, Eid, Christmas, New Year...)."""
    low = normalise_text(text)
    return any(p in low for p in _PROPER) or bool(set(low.split()) & {"दिवाली", "दीवाली", "होली", "ईद", "क्रिसमस", "दशहरा", "नवरात्रि"})


_VAGUE = re.compile(
    r"\b(?:help|someone|somebody|anyone|a\s+person|a\s+maid)\b[^.;]{0,40}\b(?:organi[sz]\w*|sort\w*|tidy\w*|manag\w*|handl\w*|look\s+after)\b"
    r"[^.;]{0,25}\b(?:house|home|flat|things|stuff|everything|chores)\b"
    r"|\bhelp\s+(?:with|in)\s+(?:a\s+few|some|many|several|a\s+couple\s+of)\s+(?:things|tasks|jobs|chores|work)\b"
    r"|\bget(?:ting)?\s+(?:the\s+|my\s+|our\s+)?(?:house|home|flat)\s+(?:sorted|in\s+order|organi[sz]ed)\b"
    r"|\bghar\s+(?:ko\s+)?(?:theek|set|sort|organi[sz]e)\b|\bkuch\s+(?:kaam|cheezein|cheezon)\b[^.;]{0,25}\b(?:help|madad)\b"
    r"|\bghar\s+ke\s+kaam\w*\s+mein\s+(?:help|madad)\b|\bghar\s+sambhal\w*"
    r"|घर\s+(?:को\s+)?(?:ठीक|व्यवस्थित|सेट)|कुछ\s+(?:काम|चीज़|चीजों|चीज)[^.;।]{0,25}(?:मदद|हेल्प)|घर\s+के\s+कामों\s+में\s+मदद|घर\s+संभाल",
    re.I,
)


def is_vague_request(text: str) -> bool:
    """Help wanted with no service named ("someone to help organise the house", "need help with a few things")."""
    return bool(_VAGUE.search(text or ""))


# ---------------------------------------------------------------- home words, for the off-topic guard (D43)
# The one place for the list. A note with any of these is about the home, so it is never shown as off topic.
HOME_WORDS_LATIN = ("home", "house", "flat", "apartment", "room", "kitchen", "bathroom", "service", "services", "clean", "cleaning",
                    "repair", "plan", "planning", "maintenance", "maintain", "ghar", "makan", "kamra", "safai", "marammat")
HOME_WORDS_DEVANAGARI = ("घर", "मकान", "फ्लैट", "कमरा", "सर्विस", "सफाई", "मरम्मत", "प्लान", "योजना")
_HOME_LATIN = re.compile(r"\b(?:" + "|".join(HOME_WORDS_LATIN) + r")\b", re.I)


def has_home_words(note: str) -> bool:
    return bool(_HOME_LATIN.search(note or "")) or any(w in (note or "") for w in HOME_WORDS_DEVANAGARI)


# ---------------------------------------------------------------- does the note give a time for a past service? (D49)
_MONTH_FULL = {k: v for k, v in _MONTH_LOOKUP.items() if k != "may"}
_MONTH_WORD = re.compile(r"(?<![A-Za-z])(" + "|".join(sorted(_MONTH_FULL, key=len, reverse=True)) + r")\.?(?![A-Za-z])", re.I)
_MAY = re.compile(r"\b(?:in|of|since|from|last|early|late|mid|end\s+of|during)\s+may\b|\bmay\s+\d|\d\s+may\b|मई", re.I)
_NUMERIC_DATE = re.compile(r"\b\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?\b|\b\d{4}-\d{2}-\d{2}\b")
_YEAR = re.compile(r"\b(20\d\d)\b")
# What counts as a time for a past service, apart from month names and numeric dates. One short list, in the three
# languages. Only truly vague wording ("sometime this year", "a while ago", "kuch samay pehle", "कुछ समय पहले") is absent.
_NUM_EN = r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|couple\s+of|few)"
_NUM_HI = r"(?:\d+|ek|do|teen|char|chaar|paanch|panch|chhe|chhah|saat|aath|nau|das)"
_UNIT_EN = r"(?:days?|d|weeks?|wks?|wk|months?|mths?|mth|mos?|years?|yrs?|yr)"
_SEASON_FESTIVAL = (r"diwali|deepavali|dussehra|navratri|holi|eid|christmas|xmas|new\s+year|summer|winter|monsoon|spring|autumn|"
                    r"rainy\s+season|garmi|garmiyon|sardi|sardiyon|barsaat|baarish|barish|ganesh\s+chaturthi|raksha\s+bandhan|lohri|onam|pongal")
_CONCRETE_PAST = re.compile(
    r"\byesterday\b|\bkal\b|\bparson\b|\bparso\b"
    rf"|\blast\s+(?:week|wk|month|mth|mo|year|yr|{_SEASON_FESTIVAL})\b"
    rf"|\b{_NUM_EN}\s*{_UNIT_EN}\s+(?:ago|back)\b"
    r"|\bpichle\s+(?:hafte|hafta|mahine|mahina|saal|sal|barsaat|garmi|sardi|diwali|holi)\b"
    rf"|\b{_NUM_HI}\s+(?:din|hafte|hafta|mahine|mahina|saal|sal)\s+(?:pehle|pahle)\b"
    rf"|\b(?:{_SEASON_FESTIVAL})\b",
    re.I,
)
_D = r"[ऀ-ॿ]"
_CONCRETE_PAST_DEV = re.compile(
    rf"(?<!{_D})(?:कल|परसों|परसो)(?!{_D})"
    rf"|पिछले\s+(?:हफ्ते|हफ़्ते|महीने|साल|सप्ताह|गर्मी|सर्दी|बरसात|दिवाली|दीवाली|होली)"
    rf"|(?:\d+|एक|दो|तीन|चार|पांच|पाँच|छह|छः|सात|आठ|नौ|दस)\s+(?:दिन|हफ्ते|हफ़्ते|महीने|साल|सप्ताह)\s+पहले"
    r"|गर्मी|सर्दी|बरसात|बारिश|मानसून|दिवाली|दीवाली|होली|ईद|क्रिसमस|नए\s+साल|नया\s+साल",
)


def months_in(text: str) -> set[int]:
    found = {_MONTH_FULL[m.group(1).lower()] for m in _MONTH_WORD.finditer(text or "")}
    if _MAY.search(text or ""):
        found.add(5)
    return found


def date_supported(note: str, dates) -> bool:
    """True if the note itself gives a time that the model's last-done date(s) could come from: a month name that matches,
    a year that matches, a numeric date, or a concrete span ("last month", "two weeks ago", "pichle mahine"). Vague words
    ("sometime this year", "a while ago", "kabhi") are not a time, so a date the model gives for them was invented."""
    note = note or ""
    if _NUMERIC_DATE.search(note) or _CONCRETE_PAST.search(note) or _CONCRETE_PAST_DEV.search(note):
        return True
    months, years = months_in(note), {int(y) for y in _YEAR.findall(note)}
    return any(d.month in months or d.year in years for d in dates)
