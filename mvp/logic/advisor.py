"""Need-timing advisor, stage 1: text in, one AI call, one card per need.

Hard rules (also in the prompt, but enforced here in code so the AI cannot break them):
- It never books anything and never contacts anyone. This module has no way to: it imports no network,
  email or messaging code. The only outbound call is the single AI request in `call_model`.
- It never invents a service cycle. Typical ranges come only from `services_cycles.json`.
- Personal details (phone, email, address-like text) are removed before the AI sees the note, scrubbed from
  the AI's answer, and never logged. The note itself is never stored.
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

MODEL = "claude-haiku-5-5"
MAX_INPUT_CHARS = 800
MAX_NEEDS = 8
WINDOW_DAYS = 90
DEFAULT_DAILY_LIMIT = 100

MVP_DIR = Path(__file__).resolve().parents[1]
CYCLES_PATH = MVP_DIR / "services_cycles.json"
LOG_DIR = MVP_DIR / "logs"

TYPES = ("cycle", "occasion", "reactive")
DECISIONS = ("nudge_now", "nudge_later", "skip", "ask_followup")
CONFIDENCE = ("low", "medium", "high")

EXAMPLE_NOTE = "Sofa deep clean in September, AC serviced last summer, guests coming in two weeks, the tap is dripping."

NO_RANGE = "no typical range known"
DISCLAIMER = "An independent prototype, not affiliated with Urban Company"

MESSAGES = {
    "empty": "Please type a short note about the home services you've had or need. For example: " + EXAMPLE_NOTE,
    "too_long": f"That note is too long. Please keep it to {MAX_INPUT_CHARS} characters or fewer.",
    "off_topic": (
        "I couldn't find any home-service needs in that note. Try describing services like cleaning, AC servicing, "
        "repairs, pest control or salon visits, and when you last had them."
    ),
    "limit": "This prototype has reached its limit for today. Please try again tomorrow.",
    "no_key": "The AI part isn't set up on this server yet (no API key found), so I can't make a plan right now.",
    "error": "Something went wrong while making your plan. Please try again in a minute.",
    "bad_output": "The AI's answer wasn't in a form I could use. Please try again.",
}


# ---------------------------------------------------------------- personal details
_REDACTED = "[removed]"
_PII_PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("phone", re.compile(r"(?<!\w)(?:\+?91[\s-]?)?(?:\d[\s-]?){9}\d(?!\w)")),
    ("pin", re.compile(r"\b\d{6}\b")),
    ("address", re.compile(r"\b(?:flat|house|plot|apartment|apt)\s*(?:no\.?|number|#)?\s*[\w/-]*\d[\w/-]*", re.I)),
    ("address", re.compile(r"\b(?:sector|block|phase|tower|wing)\s*[-#]?\s*(?:\d+|[A-Za-z])\b", re.I)),
    (
        "address",
        re.compile(
            r"\b\d+[\w/-]*,?\s+(?!(?:days?|weeks?|months?|years?|hours?|times?|people|guests)\b)"
            r"(?:[A-Za-z]+\s+){0,2}(?:road|street|nagar|colony|society|apartments?|layout|lane|marg|enclave)\b",
            re.I,
        ),
    ),
]


def redact(text: str) -> tuple[str, int]:
    """Replace phone numbers, emails and address-like text. Returns (clean text, number of removals).

    Best effort, not a guarantee: unusual address wording can slip through, so the page also asks people
    not to type personal details.
    """
    count = 0
    for _kind, pattern in _PII_PATTERNS:
        text, n = pattern.subn(_REDACTED, text)
        count += n
    return text, count


# ---------------------------------------------------------------- grounding table
def load_cycles(path: Path = CYCLES_PATH) -> dict:
    """Typical service ranges the owner has filled in. Empty for now; the AI may not add to it."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    services = data.get("services") if isinstance(data, dict) else None
    return services if isinstance(services, dict) else {}


# ---------------------------------------------------------------- prompt and tool schema
def build_system_prompt(today: date, cycles: dict) -> str:
    known = (
        "\n".join(
            f'- "{key}": {v.get("label", key)}, typical range {v.get("typical_range_days")} days'
            for key, v in cycles.items()
        )
        or "(none yet: there are NO known typical ranges)"
    )
    return f"""You are a need-timing advisor for household services (cleaning, AC servicing, repairs, pest control, salon at home). A person types a short, possibly messy note (English, Hindi or Hinglish) about services they have had and things coming up. You split it into separate needs and decide, for each, whether a reminder would help and when.

Today's date is {today.isoformat()} ({today:%A}). Resolve phrases like "last summer", "in two weeks" or "September" against this date. Write every date as YYYY-MM-DD.

For each need give:
- need: a short plain name.
- service_key: one of the known keys below, or null. Never invent a key.
- type: "cycle" (a service that repeats on a schedule), "occasion" (tied to an event such as guests, a festival or moving) or "reactive" (something broken or urgent that the person already knows about).
- decision: "nudge_now" (remind them now), "nudge_later" (remind them on nudge_date), "skip" (a reminder adds nothing) or "ask_followup" (you need one more fact).
- nudge_date: YYYY-MM-DD when decision is nudge_later, else null.
- followup_question: one short question when decision is ask_followup, else null.
- reason: ONE short plain sentence on why.
- confidence: "low", "medium" or "high".
- last_service_date: the date of the last service if the note gives it (or clearly implies it), else null.
- next_need_date: when the person will next need it, only if the note says so (an occasion date, a due date) or a known typical range below lets you work it out, else null.
- date_from_note: true only if next_need_date or nudge_date comes from what the person wrote, false if you worked it out.

Known typical ranges (the ONLY ones you may use):
{known}

Rules you must follow:
1. Never invent a service cycle or a typical interval. If a cycle service has no known range above, do not estimate when it is next due. Use ask_followup, or say so in the reason.
2. A reactive need (something broken or urgent) is always "skip": the person already knows, so a reminder adds nothing.
3. You never book anything, never contact anyone, and never take any action. You only advise.
4. Never repeat phone numbers, emails, addresses or names from the note.
5. If the note has no home-service needs, set off_topic to true and return no needs.
6. Report your answer only by calling the report_needs tool."""


TOOL = {
    "name": "report_needs",
    "description": "Report the separate needs found in the note and the decision for each.",
    "input_schema": {
        "type": "object",
        "properties": {
            "off_topic": {"type": "boolean"},
            "needs": {
                "type": "array",
                "maxItems": MAX_NEEDS,
                "items": {
                    "type": "object",
                    "properties": {
                        "need": {"type": "string"},
                        "service_key": {"type": ["string", "null"]},
                        "type": {"type": "string", "enum": list(TYPES)},
                        "decision": {"type": "string", "enum": list(DECISIONS)},
                        "nudge_date": {"type": ["string", "null"]},
                        "followup_question": {"type": ["string", "null"]},
                        "reason": {"type": "string"},
                        "confidence": {"type": "string", "enum": list(CONFIDENCE)},
                        "last_service_date": {"type": ["string", "null"]},
                        "next_need_date": {"type": ["string", "null"]},
                        "date_from_note": {"type": "boolean"},
                    },
                    "required": ["need", "type", "decision", "reason", "confidence"],
                },
            },
        },
        "required": ["off_topic", "needs"],
    },
}


class ModelError(Exception):
    """Raised with a key into MESSAGES when the AI call cannot produce an answer."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


def call_model(note: str, today: date, cycles: dict) -> dict:
    """The one AI call. Reads the key from the environment. Returns the tool input (a dict)."""
    key = os.environ.get("CLAUDE_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ModelError("no_key")
    try:
        from anthropic import Anthropic

        client = Anthropic(api_key=key, timeout=30.0, max_retries=1)
        response = client.messages.create(
            model=MODEL,
            max_tokens=1500,
            system=build_system_prompt(today, cycles),
            tools=[TOOL],
            tool_choice={"type": "tool", "name": TOOL["name"]},
            messages=[{"role": "user", "content": note}],
        )
        for block in response.content:
            if getattr(block, "type", "") == "tool_use":
                return dict(block.input)
    except ModelError:
        raise
    except Exception as exc:  # network, rate limit, bad key, server error: one plain message
        raise ModelError("error") from exc
    raise ModelError("bad_output")


# ---------------------------------------------------------------- parsing and rules
@dataclass
class Need:
    need: str
    type: str
    decision: str
    reason: str
    confidence: str
    nudge_date: date | None = None
    followup_question: str | None = None
    last_service_date: date | None = None
    next_need_date: date | None = None
    service_key: str | None = None
    cycle_note: str | None = None
    window_note: str = ""


@dataclass
class Result:
    status: str  # ok, empty, too_long, off_topic, limit, no_key, error, bad_output
    message: str = ""
    needs: list[Need] = field(default_factory=list)
    removed_personal_details: bool = False


def _date(value) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _clean(value, limit: int = 300) -> str:
    text = value.strip() if isinstance(value, str) else ""
    text, _ = redact(text)  # the AI must not echo personal details back
    return text[:limit]


def parse_plan(raw, today: date, cycles: dict) -> tuple[bool, list[Need]]:
    """Turn the AI's JSON (a dict or a JSON string) into needs, then apply the code-side rules.

    Returns (off_topic, needs). Raises ValueError if the answer is not usable.
    """
    if isinstance(raw, (str, bytes)):
        raw = json.loads(raw)
    if not isinstance(raw, dict) or not isinstance(raw.get("needs", []), list):
        raise ValueError("unexpected shape")
    needs: list[Need] = []
    for item in raw.get("needs", [])[:MAX_NEEDS]:
        if not isinstance(item, dict):
            continue
        name = _clean(item.get("need"), 120)
        ntype = str(item.get("type", "")).lower()
        decision = str(item.get("decision", "")).lower()
        if not name or ntype not in TYPES or decision not in DECISIONS:
            continue
        confidence = str(item.get("confidence", "")).lower()
        key = item.get("service_key")
        need = Need(
            need=name,
            type=ntype,
            decision=decision,
            reason=_clean(item.get("reason")),
            confidence=confidence if confidence in CONFIDENCE else "low",
            nudge_date=_date(item.get("nudge_date")),
            followup_question=_clean(item.get("followup_question")) or None,
            last_service_date=_date(item.get("last_service_date")),
            next_need_date=_date(item.get("next_need_date")),
            service_key=key if isinstance(key, str) and key in cycles else None,
        )
        _apply_rules(need, bool(item.get("date_from_note")), today, cycles)
        needs.append(need)
    return bool(raw.get("off_topic")), needs


def _apply_rules(need: Need, date_from_note: bool, today: date, cycles: dict) -> None:
    # Rule: a reactive need is always skipped. The person already knows about it.
    if need.type == "reactive" and need.decision != "skip":
        need.decision = "skip"
        need.nudge_date = None
        need.followup_question = None
        need.reason = "Something here is already broken or urgent, so you know about it and a reminder adds nothing."
    if need.type == "reactive":
        need.nudge_date = None

    # Rule: never invent a service cycle. Without an entry in services_cycles.json, no date may be guessed.
    if need.type == "cycle":
        entry = cycles.get(need.service_key) if need.service_key else None
        if entry:
            low_high = entry.get("typical_range_days")
            need.cycle_note = f"Typical range: {low_high[0]}–{low_high[1]} days." if _is_range(low_high) else None
        else:
            need.cycle_note = NO_RANGE.capitalize()
            if not date_from_note:
                need.next_need_date = None
                if need.decision == "nudge_later":
                    need.decision = "ask_followup"
                    need.nudge_date = None
                    need.followup_question = need.followup_question or "When is it next due, or how often do you usually have it done?"

    # A date for "nudge_later" must be real and in the future.
    if need.decision == "nudge_later":
        if need.nudge_date is None:
            need.decision = "ask_followup"
            need.followup_question = need.followup_question or "When would you like to be reminded?"
        elif need.nudge_date <= today:
            need.decision = "nudge_now"
            need.nudge_date = None
    else:
        need.nudge_date = None
    if need.decision == "ask_followup" and not need.followup_question:
        need.followup_question = "Can you tell me a little more about this one?"
    if need.decision != "ask_followup":
        need.followup_question = None

    need.window_note = window_note(need.last_service_date, need.next_need_date)


def _is_range(value) -> bool:
    return isinstance(value, list) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value)


def window_note(last: date | None, nxt: date | None) -> str:
    """Does the next need fall inside 90 days of the last service?"""
    if last is None or nxt is None:
        return "Window check: can't tell, because the note doesn't give both the last service and the next need."
    days = (nxt - last).days
    if days < 0:
        return "Window check: can't tell, because the dates in the note don't line up."
    inside = "inside" if days <= WINDOW_DAYS else "outside"
    return f"Window check: the next need falls {days} days after the last service, {inside} the {WINDOW_DAYS}-day window."


# ---------------------------------------------------------------- daily cap and logging
class DailyLimit:
    """A simple per-day request counter kept in a small file, so it survives a restart."""

    def __init__(self, path: Path | None = None, limit: int | None = None):
        self.path = Path(path) if path else LOG_DIR / "daily_count.json"
        self.limit = limit if limit is not None else int(os.environ.get("MVP_DAILY_LIMIT", DEFAULT_DAILY_LIMIT))
        self._lock = threading.Lock()

    def take(self, today: date) -> bool:
        """Count one request. Returns False (and counts nothing) if today's cap is already reached."""
        with self._lock:
            try:
                state = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
            count = state.get("count", 0) if state.get("date") == today.isoformat() else 0
            if count >= self.limit:
                return False
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"date": today.isoformat(), "count": count + 1}), encoding="utf-8")
            return True


def log_request(log_dir: Path, status: str, input_length: int, needs: list[Need], removed: bool) -> None:
    """One line per request. Never the note text, and never the AI's wording."""
    line = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "input_length": input_length,
        "needs_found": len(needs),
        "decisions": [n.decision for n in needs],
        "types": [n.type for n in needs],
        "tools": ["report_needs"] if status in ("ok", "off_topic", "bad_output") else [],
        "personal_details_removed": removed,
    }
    try:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        with open(Path(log_dir) / "requests.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")
    except OSError:
        pass  # logging must never break the page


_default_limit = DailyLimit()


def make_plan(
    note: str,
    today: date | None = None,
    caller=call_model,
    limiter: DailyLimit | None = None,
    log_dir: Path | None = None,
    cycles: dict | None = None,
) -> Result:
    """Validate the note, remove personal details, make the one AI call, apply the rules, log the request."""
    today = today or date.today()
    log_dir = Path(log_dir) if log_dir else LOG_DIR
    limiter = limiter or _default_limit
    cycles = load_cycles() if cycles is None else cycles
    raw_note = note or ""
    length = len(raw_note)

    def finish(status: str, needs: list[Need] | None = None, removed: bool = False) -> Result:
        needs = needs or []
        log_request(log_dir, status, length, needs, removed)
        return Result(status, MESSAGES.get(status, ""), needs, removed)

    if not raw_note.strip():
        return finish("empty")
    if length > MAX_INPUT_CHARS:
        return finish("too_long")
    clean, n_removed = redact(raw_note.strip())
    removed = n_removed > 0
    if not limiter.take(today):
        return finish("limit", removed=removed)
    try:
        raw = caller(clean, today, cycles)
    except ModelError as exc:
        return finish(exc.kind if exc.kind in MESSAGES else "error", removed=removed)
    except Exception:
        return finish("error", removed=removed)
    try:
        off_topic, needs = parse_plan(raw, today, cycles)
    except (ValueError, TypeError):
        return finish("bad_output", removed=removed)
    if off_topic or not needs:
        return finish("off_topic", removed=removed)
    return finish("ok", needs, removed)
