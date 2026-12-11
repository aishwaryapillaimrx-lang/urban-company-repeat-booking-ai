"""Need-timing advisor, stage 1: text in, one AI call, one card per need.
Enforced in code: no booking or contact, no invented cycles, and the note is never logged."""
# Hard rules (also in the prompt, but enforced here so the AI cannot break them):
# - It never books anything and never contacts anyone. This module imports no network, email or
#   messaging code. The only outbound call is the single AI request in `call_model`.
# - It never invents a service cycle. Typical ranges come only from `services_cycles.json`.
# - Personal details (phone, email, address-like text) are removed before the AI sees the note,
#   scrubbed from the AI's answer, and never logged. The note itself is never stored.

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from mvp.logic import rules
from mvp.logic.timewords import TimeRef, resolve_time_phrases, resolved_block

DEFAULT_MODEL = "claude-haiku-5-5"
MODEL = DEFAULT_MODEL  # kept for older references; the call uses model_name()


def model_name() -> str:
    """The model to use: the MVP_MODEL environment variable if it is set, else the default. Read at
    call time."""
    return (os.environ.get("MVP_MODEL") or "").strip() or DEFAULT_MODEL

TEMPERATURE = 0
# A long, mixed-language note with many needs can run past 1500 tokens and be cut off mid-JSON,
# so the limit is generous for every model. It costs nothing unless the model uses it.
MAX_TOKENS = 4096
_DROPPED_PARAMS: dict = {}  # model name -> request parameters that model refused, learned while running
# Words in a 400 message that name a refused parameter, and the parameter to drop.
_PARAM_WORDS = {"temperature": ("temperature",), "tool_choice": ("tool_choice", "tool choice", "forced tool")}
MAX_TOKENS_RETRY = 8192  # used once when an answer was cut off at MAX_TOKENS
TOOL_ONLY_NOTE = " Answer only by calling the report_needs tool. Do not reply in plain text."
TOOL_CHOICE_AUTO_NOTE = " Always give your answer by calling the report_needs tool, exactly once."
# From the API docs: these models reject a non-default temperature and a forced tool_choice,
# so they are not sent. The default model is not listed, so its request is unchanged.
_NO_SAMPLING_NO_FORCED_TOOL = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-fable-5", "claude-mythos-5")
_local = threading.local()


def _unsupported_by_docs(model: str) -> set:
    return {"temperature", "tool_choice"} if model.startswith(_NO_SAMPLING_NO_FORCED_TOOL) else set()


def _param_drops() -> list:
    if not hasattr(_local, "drops"):
        _local.drops = []
    return _local.drops


_STOP_REASONS = ("end_turn", "max_tokens", "tool_use", "stop_sequence", "pause_turn", "refusal")


def _remember_response(response, tool_input=None) -> None:
    """Keep, for this thread, the class-level facts about the last answer: why it stopped, whether a
    tool call was present, and whether its JSON came through as an object. Names and yes/no only,
    never any response text."""
    stop = getattr(response, "stop_reason", None)
    blocks = [b for b in (getattr(response, "content", None) or []) if getattr(b, "type", "") == "tool_use"]
    _local.info = {
        "stop_reason": stop if stop in _STOP_REASONS else ("none" if stop is None else "other"),
        "tool_call": "yes" if blocks else "no",
        "json_parsed": ("yes" if isinstance(getattr(blocks[0], "input", None), dict) else "no") if blocks else "no",
    }


def response_info() -> str:
    """'stop_reason=max_tokens tool_call=yes json_parsed=yes' for the last answer in this thread, or
    ''."""
    info = getattr(_local, "info", None)
    return " ".join(f"{k}={v}" for k, v in info.items()) if info else ""


def _model_retries() -> list:
    if not hasattr(_local, "retries"):
        _local.retries = []
    return _local.retries


def take_model_retries() -> list:
    """The reasons this thread's last call(s) were repeated (class names only), then forgotten."""
    out, _local.retries = list(_model_retries()), []
    return out


def take_param_drops() -> list:
    """The parameters dropped during this thread's last call(s), then forgotten. Names only."""
    out, _local.drops = list(_param_drops()), []
    return out
MAX_INPUT_CHARS = 800
MAX_NEEDS = 8
WINDOW_DAYS = 90
DEFAULT_DAILY_LIMIT = 100

MVP_DIR = Path(__file__).resolve().parents[1]
CYCLES_PATH = MVP_DIR / "services_cycles.json"
LOG_DIR = MVP_DIR / "logs"

TYPES = ("cycle", "occasion", "reactive", "one_off", "repair")
DECISIONS = ("nudge_now", "nudge_later", "skip", "ask_followup")
CONFIDENCE = ("low", "medium", "high")

EXAMPLE_NOTE = "Sofa deep clean in September, AC serviced last summer, guests coming in two weeks, the tap is dripping."

NO_RANGE = "no typical range known"
DISCLAIMER = "An independent prototype, not affiliated with Urban Company"

MESSAGES = {
    "empty": "Please type a short note about the home services you've had or need. For example: " + EXAMPLE_NOTE,
    "too_long": f"That note is too long. Please keep it to {MAX_INPUT_CHARS} characters or fewer.",
    "off_topic": (
        "I can only help with home-service timing, and I couldn't find any home-service needs in that note. Try describing services like cleaning, AC servicing, "
        "repairs, pest control or salon visits, and when you last had them."
    ),
    "limit": "This prototype has reached its limit for today. Please try again tomorrow.",
    "no_key": "The AI part isn't set up on this server yet (no API key found), so I can't make a plan right now.",
    "error": "Something went wrong while making your plan. Please try again in a minute.",
    "bad_output": "Something went wrong, please try again.",
    "busy": "The AI is busy, please try again in a minute.",
    "timeout": "The AI is busy, please try again in a minute.",
    "quota": "This demo has reached its limit for now.",
}
UPDATE_FAILED = "I couldn't update the plan, please try again."
FAILED_STATUSES = ("error", "bad_output")  # other failures have their own plain message, used as it is
RETRY_WAIT_SECONDS = 3.0
CALL_TIMEOUT_SECONDS = 25.0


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
    """Replace phone numbers, emails and address-like text. Returns (clean text, number of
    removals).

    Best effort, not a guarantee: unusual address wording can slip through, so the page also asks
    people not to type personal details.
    """
    count = 0
    for _kind, pattern in _PII_PATTERNS:
        text, n = pattern.subn(_REDACTED, text)
        count += n
    return text, count


# ---------------------------------------------------------------- grounding table
def load_cycles(path: Path = CYCLES_PATH) -> dict:
    """Typical service ranges, from the public page named in each entry's source_url. The AI may not
    add to them."""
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
- type: "cycle" (a service that repeats on a schedule), "occasion" (tied to an event such as guests, a festival or moving) "repair" (something broken or faulty that is not an emergency, such as a rattling fan, a door off its hinge, a slow drain or a flickering light), "reactive" (an emergency: water leaking, sparking, a gas smell, no power, something not working at all) or "one_off" (something the person wants done once that does not repeat, such as organising help).
- decision: "nudge_now" (remind them now), "nudge_later" (remind them on nudge_date), "skip" (a reminder adds nothing) or "ask_followup" (you need one more fact).
- nudge_date: YYYY-MM-DD when decision is nudge_later, else null.
- followup_question: one short question when decision is ask_followup, else null.
- time_phrase: the exact words from the note that say when it was last done or when it is needed (for example "last summer" or "in two weeks"), else null. The app resolves such words itself; use the meanings listed after the note.
- answer_changes_plan: when you ask a question, true only if different answers would lead to a different decision. If the plan would be the same either way, do not ask: decide instead.
- assumed_decision, assumed_date, assumption: when decision is ask_followup, ALWAYS also give a best-effort plan in case the person does not answer: assumed_decision ("nudge_now", "nudge_later" or "skip"), assumed_date (only for nudge_later, else null) and assumption (ONE plain sentence starting "Assuming ..."). Otherwise null.
- before_occasion, occasion_name, do_by: see rule 6.
- reason: ONE short plain sentence on why.
- confidence: "low", "medium" or "high".
- last_service_date: the date of the last service if the note gives it (or clearly implies it), else null.
- last_service_earliest, last_service_latest: if the note gives the last service only roughly (a month, a season, "last year"), the earliest and latest dates it could have been (for "September 2026": 2026-09-01 and 2026-09-30); else null. Fill these instead of asking for an exact date.
- next_need_date: when the person will next need it, only if the note says so (an occasion date, a due date) or a known typical range below lets you work it out, else null.
- date_from_note: true only if next_need_date or nudge_date comes from what the person wrote, false if you worked it out.

Known typical ranges (the ONLY ones you may use):
{known}

Rules you must follow:
1. Never invent a service cycle or a typical interval. If a cycle service has no known range above, do not estimate when it is next due. Use ask_followup, or say so in the reason.
2. For a "repair" or "reactive" need, set already_arranged to true ONLY if the note says someone is already booked or coming to deal with it, and set urgent to true only for emergency wording. The app decides the rest; do not write that a repair is "already happening" or "already booked" unless the note says so.
3. You never book anything, never contact anyone, and never take any action. You only advise.
4. Never repeat phone numbers, emails, addresses or names from the note.
5. off_topic is only for a note that has nothing to do with the home or home services (weather, news, chit-chat, general knowledge): set off_topic to true and return no needs. A general question about planning, scheduling or maintaining the home ("should I plan anything?") is not off topic: return an empty needs list and leave off_topic false.
6. Link services to occasions. If the note names an occasion with a date (guests, a festival, a move) and also names repeating services, say which of those services are worth doing before the occasion: set before_occasion to true, occasion_name to the occasion's name, and do_by to a date on or before the occasion date, using only the occasion's date. This needs no typical interval, so do not use or invent one. Only link a service that really matters for that occasion; leave the rest unlinked.
7. The app, not you, works out reminder dates and whether a reminder is "now" or "later": it uses the service history you report and the known typical ranges. Do not judge "now" or "later" from your own sense of urgency. Report the service history as accurately as the note allows.
   Do not end with only questions. If you ask a question, also give the best-effort plan and state the assumption plainly (assumed_decision, assumption). Ask a question only if the possible answers would lead to a different decision or a noticeably different date (more than about a month apart); otherwise decide and state the assumption. A rough last-service date ("in September") is not worth a question.
8. List in household_factors every household fact the note states anywhere (small children, pets, smokers, a large family, heavy daily use, a dusty area, an older building, a ground floor, drains nearby, heavy cooking, a recent move, a renovation), even if it is in a different sentence from the service. The app uses them to shorten cycles. The note may end with "Follow-up answers": these are facts from the person. Use them and do not ask the same thing again.
9. Every occasion in the note (guests, a festival, a move) gets its own card of type "occasion". Never fold an occasion into another need's reason.
10. Do not put dates or month names in a reason unless they are the reminder date. Never call something overdue unless the decision is nudge_now.
11. A one-off want is never given a cycle or a typical interval. If the note ties it to an occasion or a deadline date, set before_occasion, occasion_name and do_by as in rule 6 (or next_need_date with date_from_note true for a stated date); otherwise leave them empty. The app decides the rest.
12c. List every separate service, repair or occasion the person mentions, one entry each. Do not merge two services into one entry. Do not leave a service out because another one is more urgent. An occasion (guests, a festival, a party, a visit) is always its own entry, in addition to any services.
12b. For every occasion, also give "occasion_label": a short noun phrase of two to four words with no dates and no brackets, such as "the festival", "your guests' visit" or "the New Year party". The app builds its questions from this label. If the note says a service is wanted before an occasion but gives no date for it, still report the occasion (next_need_date null) and link the service with before_occasion true.
12a. Every need and every occasion needs "evidence": the exact words from the person's note that support it, copied letter for letter in the note's own language and script (Hindi stays in Devanagari, Hinglish stays Hinglish), short, at most about 12 words. Never translate it, never paraphrase it, never write evidence for something the note does not say. If the note says a service was done but not when ("had a deep clean sometime this year"), still report the need, with last_service_date null and last_done_unclear true.
12. Create a need only for something the note names. "Pest control did the kitchen and bathrooms" is one pest-control need, not three. Occasions (guests, a festival, a move) are cards of their own: never give an occasion a reminder of its own.
12b. If the person says how often they have a service done ("every two weeks", "monthly", "har do hafte", "हर महीने"), quote those exact words in own_cycle_phrase for that need and report last_service_date as usual. Do not work out the next date yourself. On an occasion's card, "suggested_services" may list up to three useful services that the note did NOT mention (for example a deep clean before guests). Never list a service the note already mentions. Otherwise leave it empty.
13. Follow-up answers can change a plan. If an answer says a need can wait ("not this week", "after the guests"), set defer_until to the date it should wait until (for "after the guests", the day after the occasion) and give the need a later decision. If an answer says it cannot wait, keep the plan.
14. Report your answer only by calling the report_needs tool."""


TOOL = {
    "name": "report_needs",
    "description": "Report the separate needs found in the note and the decision for each.",
    "input_schema": {
        "type": "object",
        "properties": {
            "off_topic": {"type": "boolean"},
            "household_factors": {
                "type": "array",
                "items": {"type": "string", "enum": list(rules.FACTOR_PATTERNS)},
            },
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
                        "time_phrase": {"type": ["string", "null"]},
                        "last_service_earliest": {"type": ["string", "null"]},
                        "last_service_latest": {"type": ["string", "null"]},
                        "answer_changes_plan": {"type": "boolean"},
                        "assumed_decision": {"type": ["string", "null"], "enum": ["nudge_now", "nudge_later", "skip", None]},
                        "assumed_date": {"type": ["string", "null"]},
                        "assumption": {"type": ["string", "null"]},
                        "before_occasion": {"type": "boolean"},
                        "occasion_name": {"type": ["string", "null"]},
                        "occasion_label": {"type": ["string", "null"]},
                        "do_by": {"type": ["string", "null"]},
                        "suggested_services": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
                        "defer_until": {"type": ["string", "null"]},
                        "own_cycle_phrase": {"type": ["string", "null"]},
                        "evidence": {"type": "string"},
                        "last_done_unclear": {"type": "boolean"},
                        "urgent": {"type": "boolean"},
                        "already_arranged": {"type": "boolean"},
                    },
                    "required": ["need", "type", "decision", "reason", "confidence", "evidence"],
                },
            },
        },
        "required": ["off_topic", "needs"],
    },
}


class ModelError(Exception):
    """Raised with a key into MESSAGES when the AI call cannot produce an answer."""

    def __init__(self, kind: str, detail: str = ""):
        super().__init__(kind)
        self.kind = kind
        self.detail = detail  # the error class name and HTTP status code only, for the log. Never a message.


def describe_error(exc: BaseException) -> str:
    """'RateLimitError 429' or 'APITimeoutError': the class name and the status code, nothing
    else."""
    status = getattr(exc, "status_code", None)
    name = exc.__class__.__name__
    return f"{name} {status}" if isinstance(status, int) else name


def api_message(exc: BaseException) -> str:
    """The API's own description of what is wrong with a request (the "message" of the error body),
    such as 'temperature is not supported for this model'. It describes the problem, not the
    request. Personal details are removed and it is cut to 200 characters."""
    body = getattr(exc, "body", None)
    text = ""
    if isinstance(body, dict):
        err = body.get("error", body)
        text = err.get("message", "") if isinstance(err, dict) else ""
    if not text and isinstance(getattr(exc, "message", None), str) and getattr(exc, "status_code", None):
        text = exc.message
    text, _ = redact(" ".join(str(text).split()))
    return text[:200]


def error_detail(exc: BaseException) -> str:
    """What the log and the eval CSV keep for a failed call: the class and status, then the API's
    message, at most 200 characters in all. Never the note, the prompt or any response content."""
    base = describe_error(exc)
    msg = api_message(exc)
    return f"{base}: {msg}"[:200] if msg else base


def classify_error(exc: BaseException) -> str:
    """busy (retry), timeout (retry), quota (a limit or billing problem) or error (anything else, no
    retry)."""
    name, status = exc.__class__.__name__, getattr(exc, "status_code", None)
    if name in ("APITimeoutError", "TimeoutError", "ReadTimeout"):
        return "timeout"
    if status in (429, 503, 529) or name in ("RateLimitError", "OverloadedError"):
        return "busy"
    # A billing or credit problem arrives as 402, or as a 400/403 about credit or billing.
    # Only used to choose a message here; the text itself is never logged or shown.
    if status == 402 or (status in (400, 403) and re.search(r"credit|billing|quota|spend limit", str(exc), re.I)):
        return "quota"
    return "error"


def call_model(note: str, today: date, cycles: dict) -> dict:
    """The one AI call. Retries once, after a short wait, for a busy, rate-limit or timeout error
    only."""
    try:
        return _call_once(note, today, cycles)
    except ModelError as exc:
        if exc.kind not in ("busy", "timeout"):
            raise
    time.sleep(RETRY_WAIT_SECONDS)
    return _call_once(note, today, cycles)


def _call_once(note: str, today: date, cycles: dict) -> dict:
    """A single attempt. Reads the key from the environment. Returns the tool input (a dict)."""
    key = os.environ.get("CLAUDE_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ModelError("no_key")
    try:
        from anthropic import Anthropic

        import anthropic

        # One attempt, a hard time limit: a slow call ends in a visible message, never a silent hang.
        client = Anthropic(api_key=key, timeout=CALL_TIMEOUT_SECONDS, max_retries=0)
        model = model_name()
        dropped = set(_DROPPED_PARAMS.get(model, set())) | _unsupported_by_docs(model)
        def ask_model(max_tokens: int, tool_only: bool):
            """One request. A parameter the model refuses is dropped once and the request
            repeated."""
            for _attempt in range(3):
                system = build_system_prompt(today, cycles)
                if "tool_choice" in dropped:
                    system += TOOL_CHOICE_AUTO_NOTE
                if tool_only:
                    system += TOOL_ONLY_NOTE
                args = dict(
                    model=model,
                    max_tokens=max_tokens,
                    system=system,
                    tools=[TOOL],
                    tool_choice={"type": "auto"} if "tool_choice" in dropped else {"type": "tool", "name": TOOL["name"]},
                    messages=[{"role": "user", "content": note}],
                )
                extra = {} if "temperature" in dropped else {"extra_body": {"temperature": TEMPERATURE}}
                try:
                    # The SDK has no temperature argument, so it is sent in the request body.
                    return client.messages.create(**extra, **args)
                except anthropic.BadRequestError as exc:
                    said = api_message(exc).lower() + " " + str(exc).lower()
                    new_drop = next((name for name, words in _PARAM_WORDS.items()
                                     if name not in dropped and any(w in said for w in words)), None)
                    if new_drop is None:
                        raise  # a 400 about anything else is not retried
                    dropped.add(new_drop)
                    _DROPPED_PARAMS.setdefault(model, set()).add(new_drop)  # remembered, so later calls skip it
                    _param_drops().append(new_drop)
            raise ModelError("error", "BadRequestError 400")

        def tool_input(resp):
            return next((dict(b.input) for b in resp.content if getattr(b, "type", "") == "tool_use"), None)

        response = ask_model(MAX_TOKENS, False)
        _remember_response(response)
        if getattr(response, "stop_reason", None) == "max_tokens":
            # Cut off: the JSON is probably incomplete. Once more, with more room.
            _model_retries().append("max_tokens")
            response = ask_model(MAX_TOKENS_RETRY, False)
            _remember_response(response)
        elif tool_input(response) is None:
            # Text with no tool call (possible when the tool choice is "auto"): once more, tool only.
            _model_retries().append("no_tool_call")
            response = ask_model(MAX_TOKENS, True)
            _remember_response(response)
        found = tool_input(response)
        if found is not None:
            return found
    except ModelError:
        raise
    except Exception as exc:  # network, rate limit, bad key, server error: one plain message
        raise ModelError(classify_error(exc), error_detail(exc)) from exc
    raise ModelError("bad_output", response_info())  # no tool call: the reason class goes to the log


# ---------------------------------------------------------------- parsing and rules
LAST_UNKNOWN_REASON = "I don't know when this was last done, so I can't tell yet whether it is due."
# Wording for a service done just now. A model-written reason may use it only if the date supports
# it.
_RECENT = re.compile(r"\b(?:just|only)\s+(?:been\s+|was\s+|got\s+)?(?:done|cleaned|serviced|deep[\s-]cleaned|completed|finished|fixed)\b"
                     r"|\bwas\s+just\b|\bjust\s+(?:had|did|finished)\b|\brecent(?:ly)?\b", re.I)
RECENT_DAYS = 14
REPAIR_SOON_REASON = "Book it soon."
REPAIR_URGENT_REASON = "This looks urgent, so book it now."
REPAIR_ARRANGED_REASON = "Already booked or arranged, so there is nothing more to schedule."
ONE_OFF_NO_DEADLINE_REASON = "No repeat cycle. Book it when you're ready."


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
    # A best-effort plan, shown as "assumed". Beside a question, it is the fallback if unanswered.
    assumed: bool = False
    assumption: str | None = None
    assumed_decision: str | None = None
    assumed_date: date | None = None
    # A link to an occasion named in the same note ("worth doing before it, by roughly this date").
    occasion: str | None = None
    # A short noun phrase for the occasion ("the festival"), used in questions and reasons
    occasion_label: str | None = None
    occasion_date: date | None = None
    do_by: date | None = None
    # Services the note did not mention, offered on an occasion's card;
    # and a "can this wait?" question on a linked need.
    suggested_services: list = field(default_factory=list)
    can_wait_question: str | None = None
    deferred: bool = False
    # How a relative time word was read, for example 'Assuming "last summer" means summer 2026.'
    time_note: str | None = None
    # The reminder date behind the badge (kept even when the badge is "now").
    due_on: date | None = None
    # What a computed date rests on (assumed last service, cycles entry), so a rebuilt reason has
    # context.
    basis: dict | None = None
    # Urgent safety wording (a leak, sparks, no power). Set by code, shown as a badge.
    urgent: bool = False
    # True when the code wrote the reason, so the "does it contradict the badge" check leaves it alone.
    reason_locked: bool = False


@dataclass
class Result:
    status: str  # ok, empty, too_long, off_topic, limit, no_key, error, bad_output
    message: str = ""
    needs: list[Need] = field(default_factory=list)
    removed_personal_details: bool = False
    answers_used: int = 0
    # Counts only, never any text: needs_from_model, needs_kept, needs_dropped_by_check, drop_classes.
    diagnostics: dict = field(default_factory=dict)
    error: str = ""  # the error or reason class for a failed run (class names only), for the log and the eval CSV


_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%d %B, %Y")


def _date(value) -> date | None:
    """A date from the model, whatever its spelling, as a date: '2027-03-01', '1 March 2027',
    '01/03/2027'."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    for candidate in (text[:10], text):
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    return None


def _clean(value, limit: int = 300) -> str:
    text = value.strip() if isinstance(value, str) else ""
    text, _ = redact(text)  # the AI must not echo personal details back
    return text[:limit]


def parse_plan(
    raw, today: date, cycles: dict, refs: list[TimeRef] | None = None, answers: list | None = None, note: str = "",
    stats: dict | None = None, counts: dict | None = None, removed: dict | None = None,
) -> tuple[bool, list[Need]]:
    """Turn the AI's JSON (a dict or a JSON string) into needs, then apply the code-side rules.

    Returns (off_topic, needs). Raises ValueError if the answer is not usable.
    """
    if isinstance(raw, (str, bytes)):
        raw = json.loads(raw)
    if not isinstance(raw, dict) or not isinstance(raw.get("needs", []), list):
        raise ValueError("unexpected shape")
    parsed: list[tuple[Need, dict]] = []
    factors = rules.household_factors(note, raw.get("household_factors"))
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
        if isinstance(key, str):  # "Sofa Deep Clean" and "sofa-deep-clean" are the same key
            key = key.strip().lower().replace(" ", "_").replace("-", "_")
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
        extra = {
            "date_from_note": bool(item.get("date_from_note")),
            "before_occasion": bool(item.get("before_occasion")),
            "occasion_name": _clean(item.get("occasion_name"), 120) or None,
            "do_by": _date(item.get("do_by")),
            "defer_until": _date(item.get("defer_until")),
            "urgent": item.get("urgent") is True,
            "already_arranged": item.get("already_arranged") is True,
            "note": note,
            "factors": factors,
            "own_cycle_phrase": _clean(item.get("own_cycle_phrase"), 80),
            "evidence": rules.trim_evidence(item.get("evidence") if isinstance(item.get("evidence"), str) else "", 14),
            "last_unclear": item.get("last_done_unclear") is True,
            "time_phrase": _clean(item.get("time_phrase"), 80).lower(),
            "last_early": _date(item.get("last_service_earliest")),
            "last_late": _date(item.get("last_service_latest")),
            "answer_changes_plan": item.get("answer_changes_plan") is not False,  # missing means "keep the question"
            "assumed_decision": str(item.get("assumed_decision") or "").lower(),
            "assumed_date": _date(item.get("assumed_date")),
            "assumption": _clean(item.get("assumption")),
        }
        if need.type == "occasion":
            need.occasion_label = rules.tidy_label(_clean(item.get("occasion_label"), 60)) or None
        raw_extras = item.get("suggested_services")
        if need.type == "occasion" and isinstance(raw_extras, list):
            tidy = [rules.tidy_service(_clean(s, 60)) for s in raw_extras[:6] if isinstance(s, str)]
            need.suggested_services = [t for t in tidy if t]
        parsed.append((need, extra))
    # Off topic from the model, but the note has home words: a valid empty answer, not off topic.
    off_topic = bool(raw.get("off_topic")) and not rules.has_home_words(note)
    given = raw.get("needs")
    if given is None and raw.get("off_topic"):
        given = []
    if not off_topic and (not isinstance(given, list) or (given and not parsed)):
        # A failure: the "needs" list is missing, or has entries but none is usable. make_plan retries once.
        # A valid, empty list is not a failure: it becomes one question below.
        raise ValueError("invalid structure")
    stats = stats if stats is not None else {}
    counts = counts if counts is not None else {}
    counts["from_model"] = len(parsed)
    removed = removed if removed is not None else {}  # needs removed by a later rule, by class name only
    # a need with no evidence in the note is dropped
    parsed = _keep_evidenced(parsed, note, cycles, stats, counts, removed)
    parsed, forgetful = _drop_habits(parsed, removed)  # habits and feelings are not repairs
    parsed, vague = _drop_vague(parsed, removed)  # a vague request is a question, not a "now" card
    for need, extra in parsed:
        _distrust_invented_dates(need, extra, note, refs or [])
        _fix_years(need, extra, note, today)
    for need, extra in parsed:  # relative time words are resolved first, so dates are final before linking
        _apply_time_ref(need, extra, refs or [], cycles.get(need.service_key) if need.service_key else None, today)
    occasions = [n for n, _ in parsed if n.type == "occasion" and n.next_need_date and n.next_need_date >= today]
    needs = []
    for need, extra in parsed:
        _apply_rules(need, extra, occasions, today, cycles)
        needs.append(need)
    for (need, extra) in parsed:
        _apply_wait_answers(need, extra, answers or [], occasions, today)
    _finish_occasions(needs, cycles, note)
    situation = _situation_card(needs, note, removed)
    if not situation:
        _ask_occasion_date(needs, parsed, today)
    if forgetful:
        needs.append(_forgetful_card())
    if vague:
        needs.append(_help_kind_card())
    if not needs and not off_topic:
        # Never an empty plan, and never "off topic" unless the model said so
        needs.append(_which_service_card() if given else _nothing_to_schedule_card(note))
    for n in needs:
        n.confidence = _confidence(n)
    # One fixed order, so a note gives the same cards every run: services, repairs, one-offs, occasions.
    needs.sort(key=lambda n: (_TYPE_RANK.get(n.type, 5), n.need.lower()))
    if off_topic and not situation:
        return True, []
    return False, needs


def _canonical(name: str) -> str:
    """Same wording, same name: single spaces, no trailing full stop, first letter capital."""
    name = " ".join((name or "").split()).strip(" .")
    return name[:1].upper() + name[1:]


_TYPE_RANK = {"cycle": 0, "repair": 1, "reactive": 2, "one_off": 3, "occasion": 9}


def _confidence(need: Need) -> str:
    """Confidence comes from how the plan was made, not from the model's own mood, so it is the same
    on every run."""
    if need.decision == "ask_followup":
        return "low"
    if need.assumed or (need.basis and need.basis.get("lo") != need.basis.get("hi")):
        return "medium"
    if need.basis or need.type in ("repair", "reactive", "one_off", "occasion"):
        return "high"
    return need.confidence


def _situation_card(needs: list[Need], note: str, removed: dict | None = None) -> bool:
    """A note that says I have just moved in, or just finished a renovation, and names nothing to
    schedule gets one question about my priorities instead of a skip. Returns True if the card was
    made."""
    kind = rules.situation(note)
    if not kind:
        return False
    others = [n for n in needs if n.type != "occasion"]
    # A one-off that is only skipped ("nothing to schedule") does not outrank a clear need for
    # priorities.
    if any(not (n.type == "one_off" and n.decision == "skip") for n in others):
        return False
    for n in others:
        needs.remove(n)
        if removed is not None:
            removed["situation_replaced"] = removed.get("situation_replaced", 0) + 1
    card = next((n for n in needs if n.type == "occasion"), None)
    if card is None:
        card = Need(need=rules.SITUATION_NAMES[kind], type="occasion", decision="ask_followup", reason="", confidence="low")
        needs.append(card)
    card.decision, card.nudge_date, card.reason_locked = "ask_followup", None, True
    card.need = card.need or rules.SITUATION_NAMES[kind]
    card.reason = rules.SITUATION_REASONS[kind]
    card.followup_question = rules.SITUATION_QUESTION[kind]
    card.assumed, card.assumed_decision, card.assumed_date = True, "skip", None
    card.assumption = "Assuming nothing is urgent until you tell me what matters most."
    card.suggested_services = []
    return True


def _alias_key(name: str, cycles: dict) -> str | None:
    """The one table service whose alias the name contains, if exactly one does."""
    hits = [k for k, e in cycles.items() if e.get("aliases") and rules.alias_positions(name, e["aliases"])]
    return hits[0] if len(hits) == 1 else None


def _keep_evidenced(parsed: list, note: str, cycles: dict, stats: dict, counts: dict | None = None,
                    removed: dict | None = None) -> list:
    """Keep a need only if the words it quotes from the note are really in the note.

    The evidence is compared after normalising (Unicode NFC, lower case, punctuation and spaces), as
    a substring or a close fuzzy match (ratio 0.85 on the best window of the note), so it works in
    English, Hinglish and Hindi alike. A need with no evidence, or evidence the note does not
    contain, is dropped, and only the reason class is counted in `stats` (never any text). If that
    would drop every need, the best matches are kept instead, so a real note is never shown as
    empty. The alias lists are only an aid: they name a known service and merge duplicates.
    """
    if not (note or "").strip():
        if counts is not None:
            counts["kept_by_check"] = len(parsed)
        return parsed
    scored = [(rules.evidence_score(note, x["evidence"]), need, x) for need, x in parsed]
    kept = [(n, x) for s, n, x in scored if s >= rules.EVIDENCE_MIN_RATIO]
    for s, _n, x in scored:
        if s < rules.EVIDENCE_MIN_RATIO:
            reason = "no_evidence" if not x["evidence"] else "evidence_not_in_note"
            stats[reason] = stats.get(reason, 0) + 1
    if not kept and scored:
        best = max(s for s, _, _ in scored)
        if best >= rules.EVIDENCE_FALLBACK_RATIO:
            kept = [(n, x) for s, n, x in scored if s >= best - 0.05]
            stats["kept_best_match"] = len(kept)
    if counts is not None:
        counts["kept_by_check"] = len(kept)
    result, seen = [], set()
    for need, x in kept:
        if need.type == "cycle" and not need.service_key:
            # The service is known by its own name only. Its quote may name another service ("our
            # sofa and carpets get dirty"), and a key taken from the quote would merge two services
            # into one.
            need.service_key = _alias_key(need.need, cycles)
        entry = cycles.get(need.service_key) if need.service_key else None
        if need.type == "cycle" and entry and entry.get("card_name"):
            need.need = entry["card_name"]  # one canonical name per service, whatever the model called it
        else:
            need.need = _canonical(need.need)
        ident = ("key", need.service_key) if need.service_key and need.type == "cycle" else (need.type, need.need.lower())
        if ident in seen:
            if removed is not None:
                removed["duplicate_merged"] = removed.get("duplicate_merged", 0) + 1
            continue
        seen.add(ident)
        result.append((need, x))
    return result


def _distrust_invented_dates(need: Need, x: dict, note: str, refs: list) -> None:
    """A past service with no month, date or concrete span in the note ("sometime this year", "a
    while ago") has an unknown last-done date, whatever date the model wrote. The model must not
    invent one: it is dropped and the card asks when."""
    if need.type != "cycle" or _match_ref(x.get("time_phrase", ""), refs) is not None:
        return  # a time word the code itself resolved ("last summer") is not the model's guess
    given = [d for d in (need.last_service_date, x["last_early"], x["last_late"]) if d is not None]
    if given and (note or "").strip() and not rules.date_supported(note, given):
        need.last_service_date, x["last_early"], x["last_late"] = None, None, None
        x["last_unclear"] = True


def _fix_years(need: Need, x: dict, note: str, today: date) -> None:
    """A date the note gives as day and month only ("5 Dec", "20 दिसंबर") has no year, and the model
    may guess a wrong one. When the model's date has the same day and month, the year is chosen
    here: a last-done date is the most recent such date on or before today, a date for something
    still to come is the next one on or after today."""
    seen = rules.yearless_dates(note)
    if not seen:
        return

    def fix(d: date | None, future: bool) -> date | None:
        if d is not None and (d.month, d.day) in seen:
            return rules.pick_year(d.month, d.day, today, future) or d
        return d

    need.last_service_date = fix(need.last_service_date, False)
    x["last_early"], x["last_late"] = fix(x["last_early"], False), fix(x["last_late"], False)
    need.next_need_date, need.nudge_date = fix(need.next_need_date, True), fix(need.nudge_date, True)
    x["do_by"], x["defer_until"] = fix(x["do_by"], True), fix(x["defer_until"], True)


MAX_LAST_DONE_DAYS = 3 * 365


def _last_done_is_odd(need: Need, x: dict, today: date) -> bool:
    """A last-done date in the future, or more than three years back, is not believed: it is asked
    about instead."""
    dates = [d for d in (need.last_service_date, x["last_early"], x["last_late"]) if d is not None]
    return any(d > today or (today - d).days > MAX_LAST_DONE_DAYS for d in dates)


def _date_question(occ: Need) -> str:
    """A general or unnamed occasion: "When is the festival?". A named one with a widely known date
    (Diwali, Holi, Eid, Christmas, New Year...): ask about the service's own deadline instead, never
    "When is Diwali?"."""
    if rules.known_date_occasion(occ.occasion_label or occ.need):
        return "When do you want this done by?"
    return f"When is {_phrase(occ.need, occ.occasion_label)}?"


def _ask_occasion_date(needs: list[Need], parsed: list, today: date) -> None:
    """A service wanted before an occasion the note gives no date for cannot be timed yet. One
    question, on the occasion's card. The occasion may be a card of its own, or only the words in
    the service's name or quote ("deep clean before the festival"), which count as an occasion with
    no date. The services tied to it wait, with no question of their own."""
    dated = any(n.type == "occasion" and n.next_need_date and n.next_need_date >= today for n in needs)
    undated = [n for n in needs if n.type == "occasion" and not (n.next_need_date and n.next_need_date >= today)]
    asked = set()
    for need, x in parsed:
        if need.type not in ("cycle", "one_off") or need.occasion:
            continue
        in_name = rules.occasion_in_service_name(need.need)
        tail = in_name or rules.occasion_in_service_name(x["evidence"])
        if x["before_occasion"]:
            label = tail  # an occasion is never made up from the model's say-so alone
        elif tail and not dated and not need.next_need_date and not x["do_by"]:
            label = tail
        else:
            continue
        if in_name:
            need.need = rules.tidy_service(need.need) or need.need
        wanted = (x["occasion_name"] or label or "").lower()
        occ = next((o for o in undated if wanted and (wanted in o.need.lower() or o.need.lower() in wanted
                                                      or wanted in (o.occasion_label or "").lower())), None)
        if occ is None and undated and not label:
            occ = undated[0]
        if occ is None and label:
            tidy = rules.tidy_label(label)
            occ = Need(need=tidy[:1].upper() + tidy[1:], type="occasion", decision="ask_followup", reason="", confidence="low",
                       occasion_label=tidy)
            needs.append(occ)
            undated.append(occ)
        if occ is None:
            continue
        phrase = _phrase(occ.need, occ.occasion_label)
        need.decision, need.nudge_date, need.due_on, need.next_need_date, need.do_by = "ask_followup", None, None, None, None
        need.followup_question, need.can_wait_question, need.reason_locked = None, None, True
        need.occasion, need.occasion_label, need.occasion_date = occ.need, occ.occasion_label, None
        need.reason = f"The timing depends on when {phrase} is, which your note doesn't say."
        need.assumed, need.assumed_decision, need.assumed_date, need.assumption = False, None, None, None
        asked.add(id(occ))
    for occ in undated:
        if id(occ) not in asked:
            continue
        occ.decision, occ.nudge_date, occ.due_on, occ.reason_locked = "ask_followup", None, None, True
        occ.followup_question = _date_question(occ)
        occ.reason = "I need the date to time the services you want done before it."
        occ.assumed, occ.assumed_decision, occ.assumed_date = True, "skip", None
        occ.assumption = "Assuming nothing is urgent until you tell me when it is."
        occ.suggested_services = []


HELP_KIND_QUESTION = "What kind of help do you want: cleaning, pest control, a repair, organising, or something else?"


def _drop_vague(parsed: list, stats: dict) -> tuple[list, bool]:
    """A request with no named service ("someone to help organise the house", "get the house
    sorted") is not a service or a fault, so it never becomes a "now" or "book soon" card, even with
    a deadline. It becomes one question: what kind of help?"""
    kept, vague = [], False
    for need, x in parsed:
        if (need.type in ("cycle", "one_off", "repair") and not need.service_key
                and (rules.is_vague_request(x["evidence"]) or rules.is_vague_request(need.need))
                and not rules.names_a_fault(x["evidence"])):
            vague = True
            stats["vague_request"] = stats.get("vague_request", 0) + 1
            continue
        kept.append((need, x))
    return kept, vague


def _help_kind_card() -> Need:
    return Need(
        need="What kind of help", type="unclear", decision="ask_followup", reason_locked=True, confidence="low",
        reason="Your note doesn't name a particular service, so I can't suggest a time yet.",
        followup_question=HELP_KIND_QUESTION, assumed=True, assumed_decision="skip",
        assumption="Assuming nothing is due until you tell me what kind of help you want.",
    )


def _drop_habits(parsed: list, stats: dict) -> tuple[list, bool]:
    """A repair, a breakdown or an urgent card needs a concrete fault or object in its evidence
    (broken, leaking, noisy, stuck, not working...). A habit or a feeling ("I never remember to book
    things", "I am always late") is not a fault: it makes no repair card. Returns the cards that
    stay and whether a "what do you forget" question is needed."""
    kept, forgetful = [], False
    for need, x in parsed:
        quoted = f"{x['evidence']} {need.need}"
        if need.type in ("repair", "reactive", "one_off") and not rules.names_a_fault(x["evidence"]):
            if rules.is_habit(quoted) or need.type != "one_off":
                if rules.is_habit(quoted):
                    forgetful = True
                    stats["habit_not_a_fault"] = stats.get("habit_not_a_fault", 0) + 1
                    continue
                need.type = "one_off"  # no concrete fault is named, so it is not a repair
        kept.append((need, x))
    return kept, forgetful


def _forgetful_card() -> Need:
    return Need(
        need="Services you forget to book", type="unclear", decision="ask_followup", reason_locked=True, confidence="low",
        reason="You said you often forget or put off booking.",
        followup_question="Which services do you most often forget to book?",
        assumed=True, assumed_decision="skip", assumption="Assuming nothing is due until you tell me which ones.",
    )


_ASK_NOTHING = {
    "en": "Which home services are you thinking about, and when were they last done?",
    "hinglish": "Aap kin home services ke baare mein soch rahe hain, aur woh aakhri baar kab hui thi?",
    "hi": "आप किन होम सर्विस के बारे में सोच रहे हैं, और वे आखिरी बार कब हुई थीं?",
}


def _nothing_to_schedule_card(note: str) -> Need:
    """A valid answer with no needs, not marked off topic ("all fine at home, should I plan
    anything?"): nothing failed, so one question in the person's language, not an error and not a
    retry."""
    q = _ASK_NOTHING[rules.note_language(note)]
    return Need(
        need="What to plan", type="unclear", decision="ask_followup", reason_locked=True, confidence="low",
        reason="Your note doesn't mention a particular service, so there is nothing to schedule yet.",
        followup_question=q, assumed=True, assumed_decision="skip",
        assumption="Assuming nothing needs scheduling until you tell me which services.",
    )


def _which_service_card() -> Need:
    """When the model's needs cannot be matched to the note, one question instead of an empty plan
    or a guess."""
    return Need(
        need="Which service do you mean?", type="unclear", decision="ask_followup", reason_locked=True, confidence="low",
        reason="I couldn't tell which service you mean.",
        followup_question="Which home service do you mean? For example cleaning, AC servicing, pest control or a repair.",
        assumed=True, assumed_decision="skip", assumption="Assuming nothing needs scheduling until I know which service you mean.",
    )


def _finish_occasions(needs: list[Need], cycles: dict, note: str) -> None:
    """An occasion is not a service, so its card never carries a "now" badge. It is skipped
    ("covered by the services above") and lists the related needs that have their own cards.
    Questions on it are only about services the note did not mention, in friendly words."""
    for occ in (n for n in needs if n.type == "occasion"):
        out = []
        plan_keys = {n.service_key for n in needs if n.service_key}
        for raw_name in occ.suggested_services:
            text = raw_name.replace("_", " ").strip()
            guess = raw_name if raw_name in cycles else raw_name.strip().lower().replace(" ", "_")
            key = guess if guess in cycles else _alias_key(text, cycles)
            entry = cycles.get(key) if key else None
            if key and key in plan_keys:
                continue
            if entry and entry.get("aliases") and rules.alias_positions(note, entry["aliases"]):
                continue  # the note mentioned it
            if _in_plan(text, needs) or (entry and _in_plan(entry.get("card_name") or "", needs)):
                continue
            if not entry and rules.name_positions(note, text):
                continue  # the note already mentions it
            ask = (entry or {}).get("ask_name") or rules.with_article(text)
            if ask and ask not in out:
                out.append(ask)
        occ.suggested_services = out[:3]
        related = [n.need for n in needs if n.occasion == occ.need and n is not occ]
        occ.decision, occ.nudge_date, occ.due_on, occ.reason_locked = "skip", None, None, True
        occ.followup_question, occ.assumed, occ.assumption = None, False, None
        occ.reason = (
            "Related needs, each with its own card above: " + ", ".join(related) + "."
            if related else "No related service was named in your note, so there is nothing to schedule for it."
        )


def _match_ref(phrase: str, refs: list[TimeRef]) -> TimeRef | None:
    """The resolved meaning of the phrase the AI says it used, if the app recognised that phrase."""
    phrase = " ".join((phrase or "").lower().split())
    if len(phrase) < 4:
        return None
    for ref in refs:
        if ref.phrase == phrase or ref.phrase in phrase or phrase in ref.phrase:
            return ref
    return None


def _apply_time_ref(need: Need, x: dict, refs: list[TimeRef], entry: dict | None, today: date) -> None:
    """Override the AI's dates with the app's reading of a relative time word ("last summer", "in
    two weeks").

    An unqualified month ("in September") has two readings. The question "which one?" is asked only
    when the two readings lead to different badges for a service with a known range; otherwise the
    first is used.
    """
    ref = _match_ref(x.get("time_phrase", ""), refs)
    if ref is None or need.type in ("reactive", "repair"):
        return
    if need.type == "occasion":
        reading = ref if ref.kind == "future" else ref.alt
        if reading is None:
            return
        need.next_need_date, x["date_from_note"] = reading.start, True
        if need.nudge_date is not None and need.nudge_date > reading.start:
            need.nudge_date = None
            if need.decision == "nudge_later":
                need.decision = "nudge_now"
        need.time_note = f'Assuming "{ref.phrase}" means {reading.label}.'
        return
    if ref.kind == "future" and ref.alt is None:  # a repeating service planned for a date in the note
        need.next_need_date, need.nudge_date, x["date_from_note"] = ref.start, ref.start, True
        need.decision = "nudge_later" if need.decision not in ("nudge_now", "nudge_later") else need.decision
        need.time_note = f'Assuming "{ref.phrase}" means {ref.label}.'
        return
    x["last_early"], x["last_late"], need.last_service_date = ref.start, ref.end, None
    need.time_note = f'Assuming "{ref.phrase}" means {ref.label}.'
    if ref.alt is not None and entry:
        due = _due_date(entry, ref.start + (ref.end - ref.start) / 2, today)
        if due is not None and badge_for(due, today) != badge_for(ref.alt.start, today):
            need.decision = "ask_followup"  # the two readings lead to different plans, so ask one question
            need.followup_question = f"Do you mean {ref.label} or {ref.alt.label}?"
            x["answer_changes_plan"], x["keep_question"] = True, True
            x["assumed_decision"], x["assumed_date"] = badge_for(due, today), due
            x["assumption"] = f"Assuming {ref.label}."


_MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                "november", "december"]
_MONTH_TOKEN = re.compile(
    r"\b(?:(\d{1,2})(?:st|nd|rd|th)?\s+)?(january|february|march|april|may|june|july|august|september|october|november"
    r"|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)\b\.?(?:\s+(\d{4}))?",
    re.I,
)
_ISO_TOKEN = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_OVERDUE = re.compile(r"\boverdue\b|\bpast due\b", re.I)
# "due in March", "next in June", "remind me around October": wording that points to a later month
_FUTURE_CUE = re.compile(
    r"\b(?:due|next|again|remind\w*|scheduled|planned|aim\w*)\b[^.;]{0,25}?\b"
    r"(january|february|march|april|may|june|july|august|september|october|november|december)\b",
    re.I,
)


def _month_number(word: str) -> int:
    word = word.lower()
    return next(i for i, name in enumerate(_MONTH_NAMES, start=1) if name.startswith(word[:3]))


def _mentions(text: str) -> list[tuple[int, int | None, int | None]]:
    """(month, day, year) for each month or date the text states. Looks only at real date
    wording."""
    found = []
    for m in _MONTH_TOKEN.finditer(text):
        day, word, year = m.group(1), m.group(2), m.group(3)
        full = len(word) > 3 and word.lower() != "sept"
        before = text[: m.start()].rstrip().lower().split(" ")[-1:] or [""]
        if word.lower() == "may" and not (day or year or before[0] in ("in", "by", "around", "before", "until", "of", "from", "since", "mid", "early", "late")):
            continue  # "may" the verb
        if not full and not (day or year):
            continue  # "mar" or "dec" alone is not a date
        found.append((_month_number(word), int(day) if day else None, int(year) if year else None))
    for m in _ISO_TOKEN.finditer(text):
        found.append((int(m.group(2)), int(m.group(3)), int(m.group(1))))
    return found


def _consistent_reason(need: Need, today: date) -> str:
    """Keep the reason from contradicting the badge. Rebuild it from the badge date if it does.

    - "Remind you later": any other month, day or year in the reason is a mismatch.
    - "Remind you now": a month far from today (and not the date it fell due) is a mismatch.
    - "Overdue" is only allowed when the badge says "Remind you now".
    """
    reason = need.reason
    if need.decision != "nudge_now" and _OVERDUE.search(reason):
        return _rebuilt_reason(need, today)
    if need.decision == "nudge_later" and need.nudge_date:
        d = need.nudge_date
        for month, day, year in _mentions(reason):
            if month != d.month or (year is not None and year != d.year) or (day is not None and day != d.day):
                return _rebuilt_reason(need, today)
    elif need.decision == "nudge_now":
        # History ("serviced in June") is fine. A date that points to later is not: it contradicts "now".
        limit = today + timedelta(days=SOON_DAYS)
        near = {(today + timedelta(days=i)).month for i in range(SOON_DAYS + 1)}
        if need.due_on is not None:
            near.add(need.due_on.month)
        for month, day, year in _mentions(reason):
            if year is not None and date(year, month, min(day or 1, 28)) > limit:
                return _rebuilt_reason(need, today)
        for m in _FUTURE_CUE.finditer(reason):
            if _month_number(m.group(1)) not in near:
                return _rebuilt_reason(need, today)
    return reason


def approx_date(d: date) -> str:
    """'early February 2027', 'mid-March 2027' or 'late March 2027'."""
    if d.day <= 10:
        return f"early {d:%B %Y}"
    if d.day <= 20:
        return f"mid-{d:%B %Y}"
    return f"late {d:%B %Y}"


def _last_text(lo: date | None, hi: date | None) -> str | None:
    """The assumed last-service date in words: 'in September 2026', or 'around 15 Sep 2026' for a
    wide range."""
    if lo is None or hi is None:
        return None
    if (lo.year, lo.month) == (hi.year, hi.month):
        return f"in {lo:%B %Y}"
    return f"around {format_date(lo + (hi - lo) / 2)}"


def _basis_reason(need: Need, today: date) -> str:
    """A reason built from what the date rests on: the assumed last service, the typical range from
    the cycles file and, for a seasonal service, the seasonal reason."""
    basis = need.basis
    entry = basis["entry"]
    if entry.get("own_days"):
        return _own_cycle_reason(need, basis, today)
    rng = ((basis.get("factor") or {}).get("original")) or entry.get("typical_range_days")
    range_text = f"typical range {int(rng[0])} to {int(rng[1])} days" if _is_range(rng) else None
    last = _last_text(basis["lo"], basis["hi"])
    month = _seasonal_month(entry)
    anchor = None
    if month is not None:
        anchor = (entry.get("seasonal_anchor") or "").split(";")[0].strip() or f"before {_MONTH_NAMES[month - 1].capitalize()}"
        season_day = need.due_on + timedelta(days=SEASONAL_LEAD_DAYS) if need.due_on else None
        if not (season_day and season_day.day == 1 and season_day.month == month):
            anchor = None  # the date is the end of the shortest range, not the season: do not talk about the season
    if last:
        head = f"Last done {last}" + (f", {range_text}" if range_text else "")
    else:
        head = "No last service was mentioned, so I'm assuming it hasn't been serviced recently" + (
            f". {range_text.capitalize()}" if range_text else ""
        )
    factor = basis.get("factor")
    if factor:  # a household factor from the note shortened the cycle
        head += f". With {factor['text']} I'm using the shorter cycle (about every {factor['days']} days)"
    if need.decision == "nudge_later" and need.nudge_date:
        end = f"so the first useful reminder is {approx_date(need.nudge_date)}."
        if anchor:
            return f"{head}. It is best done {anchor}, {end}"
        return f"{head}, {end}"
    overdue = need.due_on is not None and need.due_on < today
    if anchor:  # a seasonal service is not "overdue" while its season is still ahead
        return f"{head}. It is best done {anchor}, which is close, so now is a good time."
    return f"{head}, so it is {'overdue' if overdue else 'due now'}."


def _own_cycle_reason(need: Need, basis: dict, today: date) -> str:
    """The reason for a date worked out from the person's own cycle. It always shows the real
    date."""
    lo, hi = basis["lo"], basis["hi"]
    every = rules.cycle_words(basis["entry"]["own_days"])
    head = f"You do this {every}"
    if lo and hi:
        head += ". Last done " + (f"on {format_date(lo)}" if lo == hi else _last_text(lo, hi))
    due = format_date(need.due_on)
    if need.decision == "nudge_later":
        return f"{head}, so the next one is due on {due}."
    if need.due_on < today:
        return f"{head}, so the next one was due on {due}, which has passed."
    return f"{head}, so the next one is due on {due}, which is very soon."


def _rebuilt_reason(need: Need, today: date) -> str:
    """Rebuild a reason that contradicted the badge, keeping the context the date rests on."""
    if need.decision in ("nudge_later", "nudge_now") and need.basis:
        return _basis_reason(need, today)
    if need.decision == "nudge_later" and need.nudge_date:
        d = format_date(need.nudge_date)
        if need.occasion and need.occasion_date:
            return f"Worth doing before {_phrase(need.occasion, need.occasion_label)} on {format_date(need.occasion_date)}, so the reminder is set for {d}."
        return f"Based on the date in your note, the reminder is set for {d}."
    if need.decision == "nudge_now":
        if need.due_on is not None and need.due_on < today:
            return "Overdue: the usual timing for this one has passed."
        return "Worth doing soon."
    if need.decision == "ask_followup":
        return "I need one more detail to time this one."
    return "Nothing to schedule for this one right now."


def _lower_first(text: str) -> str:
    first, _, rest = text.partition(" ")
    return text if first.isupper() and len(first) > 1 else first[:1].lower() + first[1:] + (" " + rest if rest else "")


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2}


def _in_plan(service: str, needs: list[Need]) -> bool:
    """True if a suggested service is already a need in the plan (same name, or the same key
    words)."""
    mine = _words(service)
    for n in needs:
        theirs = _words(n.need)
        if service.lower() in n.need.lower() or n.need.lower() in service.lower() or (mine and mine <= theirs):
            return True
    return False


def occasion_questions(occasion: Need, needs: list[Need]) -> list[str]:
    """Questions on an occasion's own card, only about services the note did NOT mention.

    A service that is already a need in the plan is never asked about: it has its own card.
    """
    return [
        f"Do you want {ask} before {_phrase(occasion.need, occasion.occasion_label)}?"
        for ask in occasion.suggested_services
        if not _in_plan(ask, needs)
    ]


def _phrase(name: str, label: str | None = None) -> str:
    """How an occasion reads in a sentence: built from its short label when the model gave one."""
    return rules.occasion_phrase(label or name)


def _wait_question(need: Need, phrase: str) -> str:
    return f"Can {_lower_first(need.need)} wait until after {phrase}?"


_NEXT_WEEK = re.compile(r"\bnot (?:this|the) week\b|\bnext week\b", re.I)
_NO = re.compile(r"^\s*(?:no|nope|nahi|nahin|not before|can'?t|cannot|don'?t)\b", re.I)
_AFTER = re.compile(r"\bafter\b|\bcan wait\b|^\s*(?:yes|yeah|yep|haan|ok|okay|sure)\b", re.I)


def wait_date(answer: str, occasion_date: date | None, ai_date: date | None, today: date) -> date | None:
    """The date a need is put off until, from the person's answer to 'Can this wait until after
    ...?'.

    "not this week" gives next Monday; "after the guests" (or a plain yes) gives the day after the
    occasion; a plain no gives nothing. Anything else uses the date the AI worked out. The date must
    be in the future.
    """
    text = (answer or "").strip()
    found = None
    if _NEXT_WEEK.search(text):
        found = today + timedelta(days=7 - today.weekday())  # the coming Monday
    elif _NO.search(text):
        return None
    elif _AFTER.search(text) and occasion_date is not None:
        found = occasion_date + timedelta(days=1)
    else:
        found = ai_date
    return found if found and today < found <= today + timedelta(days=400) else None


def _apply_wait_answers(need: Need, x: dict, answers: list, occasions: list[Need], today: date) -> None:
    """Put a need off when the person answered 'Can <it> wait until after <occasion>?' with a yes or
    a time."""
    if need.type in ("reactive", "occasion") or need.urgent:
        return
    mine = need.need.lower()
    for question, answer in answers:
        q = (question or "").lower()
        if not (q.startswith("can ") and "wait until after" in q and (mine in q or _lower_first(need.need).lower() in q)):
            continue
        tail = q.split("wait until after", 1)[1].strip(" ?")
        occ = next((o for o in occasions if tail and _phrase(o.need, o.occasion_label).lower() == tail), None)
        occ = occ or next((o for o in occasions if tail and (tail in o.need.lower() or o.need.lower() in tail)), None)
        occ_date = occ.next_need_date if occ else need.occasion_date
        when = wait_date(answer, occ_date, x.get("defer_until"), today)
        if when is None:
            continue
        need.decision, need.nudge_date, need.due_on, need.deferred = "nudge_later", when, when, True
        need.occasion = need.occasion_date = need.do_by = need.can_wait_question = None
        need.followup_question, need.window_note = None, ""
        need.reason = f"You said this can wait, so the reminder is set for {format_date(when)}."
        return


def _pick_occasion(name: str | None, occasions: list[Need]) -> Need | None:
    """The occasion a service is linked to: the one the AI named, else the soonest dated one."""
    if not occasions:
        return None
    if name:
        wanted = name.lower()
        for occ in occasions:
            if wanted in occ.need.lower() or occ.need.lower() in wanted:
                return occ
    return min(occasions, key=lambda o: o.next_need_date)


def _apply_rules(need: Need, x: dict, occasions: list[Need], today: date, cycles: dict) -> None:
    # A repair or breakdown: "now" unless the note says it is already arranged. See _apply_one_off.
    # A one-off want has no cycle (none is invented). With a deadline: book now; without one:
    # nothing to set.
    if need.type in ("reactive", "repair", "one_off"):
        _apply_one_off(need, x, occasions, today)
        return

    entry = cycles.get(need.service_key) if need.service_key else None
    # Household factors the note states (small children, pets, a large family...) shorten the cycle
    # for the services whose entry lists them. The reason says so in plain words.
    factor = None
    if entry and x["factors"]:
        entry, factor = rules.apply_factors(entry, x["factors"])

    # The person's own cycle ("every two weeks", "monthly", "har do hafte", "हर महीने") replaces the
    # table's range: next date = last done + their cycle. A service the table does not know can have
    # one too.
    own = None
    if need.type == "cycle":
        table = cycles.get(need.service_key) if need.service_key else None
        own = rules.own_cycle(x["note"], need.need, (table or {}).get("aliases"), x["own_cycle_phrase"])
    if own and not (x["before_occasion"] and occasions):
        factor = None
        entry = {"label": need.need, "typical_range_days": [own["days"], own["days"]], "own_days": own["days"], "own_text": own["text"]}
        if not (need.last_service_date or x["last_early"] or x["last_late"]):
            # Without the last date there is no next date: ask for it, and say what is assumed meanwhile.
            need.decision = "ask_followup"
            need.followup_question = "When did you last have it done?"
            need.reason, need.reason_locked = LAST_UNKNOWN_REASON, True
            x["answer_changes_plan"], x["assumed_decision"], x["assumed_date"] = True, "nudge_now", None
            x["assumption"] = "Assuming it was last done a while ago, so it is due now."

    # A service the note says was done, but not when ("had a deep clean sometime this year"): ask
    # when. Never skip it and never call the note off topic. The same for a service with no cycle in
    # the table and no last date in the note: ask, never remove or guess.
    no_cycle_no_date = entry is None and not (x["date_from_note"] and need.next_need_date)
    if (need.type == "cycle" and (x["last_unclear"] or no_cycle_no_date) and not own
            and not (need.last_service_date or x["last_early"] or x["last_late"])
            and not (x["before_occasion"] and occasions)):
        need.decision = "ask_followup"
        need.followup_question = "When was it last done?"
        need.reason, need.reason_locked = LAST_UNKNOWN_REASON, True  # no claim that it was done recently
        x["answer_changes_plan"], x["assumed_decision"], x["assumed_date"] = True, "nudge_now", None
        x["assumption"] = "Assuming it was done a while ago, so it is due now."

    if need.type == "cycle" and _last_done_is_odd(need, x, today):
        need.last_service_date, x["last_early"], x["last_late"], need.time_note = None, None, None, None
        need.decision = "ask_followup"
        need.followup_question = "When was it last done? The date in your note doesn't look right."
        need.reason, need.reason_locked = LAST_UNKNOWN_REASON, True
        x["answer_changes_plan"], x["assumed_decision"], x["assumed_date"] = True, "nudge_now", None
        x["assumption"] = "Assuming it was done a while ago, so it is due now."

    # Cross-need link: a repeating service worth doing before an occasion named in the same note.
    # The date comes from the occasion, so no typical range is needed (and none is invented).
    linked = False
    if need.type == "cycle" and x["before_occasion"]:
        occ = _pick_occasion(x["occasion_name"], occasions)
        if occ is not None:
            linked = True
            need.occasion, need.occasion_date, need.occasion_label = occ.need, occ.next_need_date, occ.occasion_label
            by = x["do_by"]
            need.do_by = by if by and today <= by <= occ.next_need_date else occ.next_need_date
            keep_date = need.decision == "nudge_later" and need.nudge_date and today < need.nudge_date <= need.do_by
            if not keep_date:
                need.decision, need.nudge_date = "nudge_now", None
            need.followup_question = None  # the plan does not depend on a cycle, so there is nothing to ask
            last = need.last_service_date or x["last_late"]
            own_due = _due_date(entry, last, today) if entry and last else None
            if own_due is not None and own_due > today:
                # Done recently, inside its cycle, so it is not due: the occasion alone is no reason
                # to repeat it. It is planned from its own cycle ("later", with the cycle date), not
                # as a "now" card for the occasion.
                linked = False
                need.occasion = need.occasion_label = need.occasion_date = need.do_by = need.can_wait_question = None
            elif own_due is None:
                need.can_wait_question = _wait_question(need, _phrase(occ.need, occ.occasion_label))

    # Rule: never invent a service cycle. Without an entry in services_cycles.json, no date is guessed.
    if need.type == "cycle":
        if entry:
            low_high = (factor or {}).get("original") or entry.get("typical_range_days")
            need.cycle_note = f"Typical range: {low_high[0]}–{low_high[1]} days." if _is_range(low_high) else None
            if entry.get("own_days"):
                need.cycle_note = f"Your own cycle: {rules.cycle_words(entry['own_days'])}."
            if need.cycle_note and factor:
                need.cycle_note += f" With {factor['text']}: about every {factor['days']} days."
        else:
            need.cycle_note = NO_RANGE.capitalize() + (
                "; this timing comes from the occasion date, not from a service cycle." if linked else "."
            )
            if not x["date_from_note"]:
                need.next_need_date = None
                if need.decision == "nudge_later" and not linked:
                    need.decision, need.nudge_date = "ask_followup", None
                    need.followup_question = need.followup_question or "When is it next due, or how often do you usually have it done?"

    # A repeating service with a known typical range: the reminder date is computed here, from the
    # service history and the range (and the target month for a seasonal service), not from the AI.
    if need.type == "cycle" and entry and not linked:
        _plan_from_range(need, x, entry, today)
        if need.basis is not None:
            need.basis["factor"] = factor

    # The badge comes from the reminder date, never from the AI's wording: "now" if the date is today or
    # within 14 days, "later" (with the date) if it is further away.
    if need.decision in ("nudge_now", "nudge_later") and need.nudge_date is not None:
        need.due_on = need.nudge_date
        need.decision = badge_for(need.nudge_date, today)
    elif need.decision == "nudge_later":  # "later" with no date is not allowed
        need.decision = "ask_followup"
        need.followup_question = need.followup_question or "When would you like to be reminded?"
    if need.decision != "nudge_later":
        need.nudge_date = None

    if need.decision == "ask_followup":
        _resolve_question(need, x, today, entry is not None)
    else:
        need.followup_question = None

    # The 90-day window line is only for repeating needs with enough dates.
    need.window_note = window_note(need.last_service_date, need.next_need_date) if need.type == "cycle" else ""

    # A date the code computed gets a reason the code writes (last service, range, season), so it always
    # matches the badge and is the same every run. Other reasons may not contradict the badge: no other
    # date or month, and "overdue" only for "now".
    if need.basis and need.decision in ("nudge_now", "nudge_later") and need.due_on is not None:
        need.reason, need.reason_locked = _basis_reason(need, today), True
    elif linked and need.occasion and need.occasion_date and need.decision in ("nudge_now", "nudge_later"):
        # A service tied to an occasion: the reason says so, in the code's words.
        phrase, day = _phrase(need.occasion, need.occasion_label), format_date(need.occasion_date)
        need.reason_locked = True
        need.reason = (f"Worth doing before {phrase} on {day}, so the reminder is set for {format_date(need.nudge_date)}."
                       if need.decision == "nudge_later" and need.nudge_date else f"Worth doing before {phrase} on {day}, so book soon.")
    else:
        need.reason = _consistent_reason(need, today)
    _no_false_recent(need, x, today)


def _no_false_recent(need: Need, x: dict, today: date) -> None:
    """A reason may say a service was "just done" or "recent" only if its last-done date is within
    14 days. With no date it must say the date is unknown; with an older date the claim is replaced
    by a neutral reason built from the plan."""
    if need.reason_locked or not _RECENT.search(need.reason or ""):
        return
    last = need.last_service_date or x["last_late"]
    if last is None:
        need.reason = LAST_UNKNOWN_REASON
    elif (today - last).days > RECENT_DAYS:
        need.reason = _rebuilt_reason(need, today)


def _apply_one_off(need: Need, x: dict, occasions: list[Need], today: date) -> None:
    """One-off wants, repairs and breakdowns. None of them has a cycle, and none is given one.

    - A repair or breakdown the note says is already arranged: skip.
    - Urgent safety wording (a leak, sparks, no power, not working at all): now, flagged urgent.
    - A repair with no deadline: now, "Book it soon." It is never described as "already happening".
    - A one-off want with a deadline (an occasion or a date): now. Without one: nothing to schedule.
    """
    need.service_key, need.cycle_note, need.window_note, need.followup_question = None, None, "", None
    need.nudge_date, need.last_service_date = None, None
    need.reason_locked = True
    repairish = need.type in ("repair", "reactive")
    if repairish:
        # The model may say "already arranged" only if the note has wording that says so.
        if x["already_arranged"] and rules.arranged_in_note(x["note"]):
            need.decision, need.reason, need.urgent = "skip", REPAIR_ARRANGED_REASON, False
            return
        # Urgent only for a concrete fault with emergency wording, never for the type alone.
        fault = rules.names_a_fault(x["evidence"]) or rules.names_a_fault(need.need)
        need.urgent = fault and (x["urgent"] or rules.is_urgent(need.need) or rules.is_urgent(x["evidence"]))
        if need.urgent:
            need.decision, need.reason = "nudge_now", REPAIR_URGENT_REASON
            return
    occ = _pick_occasion(x["occasion_name"], occasions) if x["before_occasion"] else None
    stated = need.next_need_date if x["date_from_note"] and need.next_need_date and need.next_need_date >= today else None
    if occ is not None:
        need.occasion, need.occasion_date, need.occasion_label = occ.need, occ.next_need_date, occ.occasion_label
        by = x["do_by"]
        need.do_by = by if by and today <= by <= occ.next_need_date else occ.next_need_date
        need.decision = "nudge_now"
        need.can_wait_question = _wait_question(need, _phrase(occ.need, occ.occasion_label))
        need.reason = f"You want this done before {_phrase(occ.need, occ.occasion_label)} on {format_date(occ.next_need_date)}, so book soon."
    elif stated is not None or (x["do_by"] and x["do_by"] >= today):
        by = stated or x["do_by"]
        need.next_need_date, need.do_by, need.decision = by, by, "nudge_now"
        need.reason = f"You want this done by {format_date(by)}, so book soon."
    elif repairish:
        need.next_need_date, need.decision, need.reason = None, "nudge_now", REPAIR_SOON_REASON
    else:
        need.next_need_date, need.decision, need.reason = None, "skip", ONE_OFF_NO_DEADLINE_REASON


SOON_DAYS = 14  # a reminder date this close counts as "now"
SEASONAL_LEAD_DAYS = 28  # a seasonal service is reminded about four weeks before the first day of its month
MATERIAL_DAYS = 31  # answers that land within about a month of each other lead to the same plan


def format_date(d: date) -> str:
    """Human date for the page, such as '1 Feb 2027'. Never ISO."""
    return f"{d.day} {d:%b %Y}"


def badge_for(when: date, today: date) -> str:
    return "nudge_now" if (when - today).days <= SOON_DAYS else "nudge_later"


def _seasonal_month(entry: dict) -> int | None:
    month = entry.get("seasonal_target_month")
    return month if isinstance(month, int) and not isinstance(month, bool) and 1 <= month <= 12 else None


def cycle_bounds(entry: dict, last: date | None) -> tuple[date, date] | None:
    """(earliest_due, latest_due) for a service last done on `last`: last + shortest and last +
    longest range."""
    rng = entry.get("typical_range_days")
    if last is None or not _is_range(rng):
        return None
    return last + timedelta(days=int(rng[0])), last + timedelta(days=int(max(rng)))


def seasonal_dates(month: int, first: date, last: date) -> list[date]:
    """Every reminder date for a seasonal month (four weeks before its first day) from `first` to
    `last`."""
    found = []
    for year in range(first.year - 1, last.year + 2):
        d = date(year, month, 1) - timedelta(days=SEASONAL_LEAD_DAYS)
        if first <= d <= last:
            found.append(d)
    return sorted(found)


def _due_date(entry: dict, last: date | None, today: date) -> date | None:
    """The reminder date for a service with a known range, or None if it cannot be worked out.

    With a known last service the date always lies inside [earliest_due, latest_due]. Here
    earliest_due is last + the shortest typical range and latest_due is last + the longest:
    - an ordinary service is reminded on earliest_due;
    - a seasonal service is reminded on the seasonal date (four weeks before its target month) that
      falls inside that window; if none does (the nearest is before earliest_due, or the window
      misses the season), it is reminded on earliest_due. It never jumps a year past latest_due.
    With no known last service, a seasonal service is reminded at the next seasonal date after
    today.
    A date in the past means the service is already due, which the badge shows as "now".
    """
    rng = entry.get("typical_range_days")
    month = _seasonal_month(entry)
    if last is None:
        if month is None:
            return None
        target = date(today.year, month, 1)
        while target <= today:
            target = date(target.year + 1, month, 1)
        return target - timedelta(days=SEASONAL_LEAD_DAYS)
    bounds = cycle_bounds(entry, last)
    if bounds is None:
        return None
    earliest, latest = bounds
    if month is None:
        return earliest
    inside = seasonal_dates(month, earliest, latest)
    return clamp_to_bounds(inside[0] if inside else earliest, bounds)


def clamp_to_bounds(due: date, bounds: tuple[date, date] | None) -> date:
    """Keep a reminder date inside [earliest_due, latest_due]."""
    if bounds is None:
        return due
    earliest, latest = bounds
    return min(max(due, earliest), latest)


def _set_plan(need: Need, due: date, today: date, bounds: tuple[date, date] | None = None, floor: date | None = None) -> None:
    due = clamp_to_bounds(due, bounds)  # a "later" date may never fall outside the service's own range
    if floor is not None and due < floor:
        due = floor  # a service can never be due before it was last done
    need.due_on = due
    need.decision = badge_for(due, today)
    need.nudge_date = due if need.decision == "nudge_later" else None
    need.followup_question = None


def _plan_from_range(need: Need, x: dict, entry: dict, today: date) -> None:
    """Compute the reminder date and badge, and keep a question only if the answers would change the
    plan."""
    if need.decision == "ask_followup" and x.get("keep_question"):
        return  # an unqualified month could mean two different years that lead to different plans: ask
    lo, hi = x["last_early"], x["last_late"]
    if lo is None and hi is None:
        lo = hi = need.last_service_date
    elif lo is None:
        lo = hi
    elif hi is None:
        hi = lo
    if lo and hi and lo > hi:
        lo, hi = hi, lo
    asked = need.decision == "ask_followup"

    if lo is None:
        if _seasonal_month(entry) is None or need.decision == "skip" or asked:
            return  # nothing to compute, or the answer would change the plan: keep the AI's decision or question
        due = _due_date(entry, None, today)
        if due is not None:
            _set_plan(need, due, today)
            need.basis = {"lo": None, "hi": None, "entry": entry}
            need.assumed, need.assumption = True, "Assuming it hasn't been serviced recently."
        return

    due_lo, due_hi = _due_date(entry, lo, today), _due_date(entry, hi, today)
    if due_lo is None or due_hi is None:
        return
    mid = lo + (hi - lo) / 2
    due_mid = _due_date(entry, mid, today)
    same_badge = badge_for(due_lo, today) == badge_for(due_hi, today)
    # Two "now" outcomes are the same plan whatever their dates; two "later" outcomes need dates
    # within a month.
    same_plan = same_badge and (badge_for(due_lo, today) == "nudge_now" or abs((due_hi - due_lo).days) <= MATERIAL_DAYS)
    note = f"Assuming the last service was around {format_date(mid)}."
    if asked and not same_plan:
        # Different answers would lead to a different badge or date, so the question is worth asking.
        if not x["assumption"]:
            x["assumed_decision"], x["assumed_date"], x["assumption"] = badge_for(due_mid, today), due_mid, note
        return
    _set_plan(need, due_mid, today, cycle_bounds(entry, mid), floor=mid)
    need.basis = {"lo": lo, "hi": hi, "entry": entry}
    if (asked or lo != hi) and not need.time_note:  # the history was rough, so say what the plan assumes
        need.assumed, need.assumption = True, note


def _resolve_question(need: Need, x: dict, today: date, has_range: bool) -> None:
    """Attach the best-effort (assumed) plan to a question, and drop questions that would not change
    the plan."""
    decision, when, text = x["assumed_decision"], x["assumed_date"], x["assumption"]
    if decision not in ("nudge_now", "nudge_later", "skip"):
        decision, when = None, None
    # Never guess a cycle: without a known range, an assumed reminder date is not allowed.
    if decision == "nudge_later" and need.type == "cycle" and not has_range and not x["date_from_note"]:
        decision, when = "skip", None
        text = "Assuming it isn't due yet, because no typical range is known for this service."
    if decision in ("nudge_now", "nudge_later") and when is not None:
        decision = badge_for(when, today)  # the assumed plan's badge also comes from its date
    elif decision == "nudge_later":  # "later" with no date is not allowed
        decision = None
    if decision != "nudge_later":
        when = None
    if not text:
        decision = None  # an assumed plan must state its assumption plainly
    if decision:
        need.assumed_decision, need.assumed_date, need.assumption = decision, when, text

    if not x["answer_changes_plan"]:
        # Rule: do not ask a question whose answer would not change the plan. Decide instead.
        need.followup_question = None
        if decision:
            need.decision, need.nudge_date, need.assumed = decision, when, True
            need.assumed_decision = need.assumed_date = None
        else:
            need.decision = "skip"
        return
    if need.followup_question is None:
        need.followup_question = "Can you tell me a little more about this one?"
    need.assumed = decision is not None


def _is_range(value) -> bool:
    return isinstance(value, list) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value)


def window_note(last: date | None, nxt: date | None) -> str:
    """For a repeating need: does the next need fall inside 90 days of the last service? Empty if
    unknown."""
    if last is None or nxt is None or nxt < last:
        return ""
    days = (nxt - last).days
    inside = "inside" if days <= WINDOW_DAYS else "outside"
    return f"Window check: the next need falls {days} days after the last service, {inside} the {WINDOW_DAYS}-day window."


def occasion_groups(needs: list[Need]) -> list[tuple[str, date, list[Need]]]:
    """Services linked to each occasion, soonest occasion first, for the 'before the occasion'
    summary."""
    groups: dict[tuple[str, date], list[Need]] = {}
    for n in needs:
        if n.occasion and n.occasion_date:
            groups.setdefault((n.occasion, n.occasion_date), []).append(n)
    return [(name, d, items) for (name, d), items in sorted(groups.items(), key=lambda kv: kv[0][1])]


# ---------------------------------------------------------------- daily cap and logging
class DailyLimit:
    """A simple per-day request counter kept in a small file, so it survives a restart."""

    def __init__(self, path: Path | None = None, limit: int | None = None):
        self.path = Path(path) if path else LOG_DIR / "daily_count.json"
        self.limit = limit if limit is not None else int(os.environ.get("MVP_DAILY_LIMIT", DEFAULT_DAILY_LIMIT))
        self._lock = threading.Lock()

    def take(self, today: date) -> bool:
        """Count one request. Returns False (and counts nothing) if today's cap is already
        reached."""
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

    def give_back(self, today: date) -> None:
        """Undo one count, for a call that failed or timed out: a failed call does not use up the
        day's cap."""
        with self._lock:
            try:
                state = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return
            if state.get("date") == today.isoformat() and state.get("count", 0) > 0:
                state["count"] -= 1
                try:
                    self.path.write_text(json.dumps(state), encoding="utf-8")
                except OSError:
                    pass


def log_request(
    log_dir: Path, status: str, input_length: int, needs: list[Need], removed: bool, answers_used: int = 0,
    error: str = "", dropped: dict | None = None, retried: dict | None = None, param_dropped: list | None = None,
    model_retries: list | None = None,
) -> None:
    """One line per request. Never the note text, the answers, or the AI's wording."""
    line = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": status,
        "input_length": input_length,
        "needs_found": len(needs),
        "decisions": [n.decision for n in needs],
        "types": [n.type for n in needs],
        "tools": ["report_needs"] if status in ("ok", "off_topic", "bad_output") else [],
        "personal_details_removed": removed,
        "answers_used": answers_used,
        "model": model_name()[:60],
    }
    if error:  # a failed call: the error class and HTTP status only, such as "RateLimitError 429"
        line["error"] = error[:200]
    if model_retries:  # the call was repeated once because the answer was cut off or had no tool call: the class only
        line["model_retries"] = [str(x)[:30] for x in model_retries]
    if param_dropped:  # a refused request parameter was left out and the call retried: the parameter names only
        line["param_dropped"] = [str(x)[:30] for x in param_dropped]
    if retried and retried.get("n"):  # the answer had an invalid structure once: how often, and the error class only
        line["invalid_retries"] = int(retried["n"])
        line["retry_reason"] = str(retried.get("why", ""))[:40]
    if dropped:  # needs the evidence check dropped: reason classes and counts, never any text
        line["dropped"] = {str(k)[:30]: int(v) for k, v in dropped.items()}
    try:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        with open(Path(log_dir) / "requests.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")
    except OSError:
        pass  # logging must never break the page


_default_limit = DailyLimit()

MAX_ANSWER_CHARS = 200
MAX_ANSWERS = 6


def _with_answers(note: str, answers: list[tuple[str, str]] | None) -> tuple[str, int, int]:
    """Add the person's follow-up answers to the note. Returns (text, answers used, answer
    characters)."""
    lines = []
    chars = 0
    for question, answer in (answers or [])[:MAX_ANSWERS]:
        answer = (answer or "").strip()[:MAX_ANSWER_CHARS]
        if answer:
            chars += len(answer)
            lines.append(f"- Q: {(question or '').strip()[:MAX_ANSWER_CHARS]} A: {answer}")
    if not lines:
        return note, 0, 0
    return note + "\n\nFollow-up answers (the person's own words):\n" + "\n".join(lines), len(lines), chars


def make_plan(
    note: str,
    today: date | None = None,
    caller=None,
    limiter: DailyLimit | None = None,
    log_dir: Path | None = None,
    cycles: dict | None = None,
    answers: list[tuple[str, str]] | None = None,
) -> Result:
    """Validate the note, remove personal details, make the one AI call, apply the rules, log the
    request.

    `answers` are the person's replies to earlier follow-up questions; they are added to the note
    (and cleaned of personal details) so the plan can be re-run.
    """
    today = today or date.today()
    caller = caller or call_model  # looked up at call time, so tests can swap it
    log_dir = Path(log_dir) if log_dir else LOG_DIR
    limiter = limiter or _default_limit
    cycles = load_cycles() if cycles is None else cycles
    raw_note = note or ""
    length = len(raw_note)
    used = 0
    dropped: dict = {}  # how many needs the evidence check dropped, by reason class only
    removed_after: dict = {}  # needs a later rule removed after the check kept them, by class name only
    counts: dict = {}  # how many needs the model gave and the check kept (numbers only)
    retried: dict = {"n": 0, "why": ""}  # invalid-structure retries, by error class only

    def finish(status: str, needs: list[Need] | None = None, removed: bool = False, error: str = "") -> Result:
        needs = needs or []
        log_request(log_dir, status, length, needs, removed, used, error, dropped, retried, take_param_drops(), take_model_retries())
        message = UPDATE_FAILED if used and status in FAILED_STATUSES else MESSAGES.get(status, "")
        n_in, n_kept = counts.get("from_model", 0), counts.get("kept_by_check", 0)
        diag = {"needs_from_model": n_in, "needs_kept": n_kept, "needs_dropped_by_check": max(0, n_in - n_kept),
                "drop_classes": {k: v for k, v in dropped.items() if k in ("no_evidence", "evidence_not_in_note")},
                "n_removed_after_check": sum(removed_after.values()), "removed_classes": dict(removed_after)}
        return Result(status, message, needs, removed, used, diag, error)

    if not raw_note.strip():
        return finish("empty")
    if length > MAX_INPUT_CHARS:  # the cap applies to the note itself; answers have their own small cap
        return finish("too_long")
    text, used, answer_chars = _with_answers(raw_note.strip(), answers)
    length += answer_chars
    clean, n_removed = redact(text)
    removed = n_removed > 0
    refs = resolve_time_phrases(clean, today)  # relative time words are resolved here, not by the AI
    for_model = clean + resolved_block(refs)
    if not limiter.take(today):
        return finish("limit", removed=removed)
    # An answer with an invalid structure gets one automatic retry, not counted against the cap
    for attempt in range(2):
        _local.info = None
        try:
            raw = caller(for_model, today, cycles)
        except ModelError as exc:
            limiter.give_back(today)  # a failed call is not counted against the daily cap
            return finish(exc.kind if exc.kind in MESSAGES else "error", removed=removed, error=exc.detail)
        except Exception as exc:
            limiter.give_back(today)
            return finish(classify_error(exc), removed=removed, error=error_detail(exc))
        try:
            dropped.clear()
            counts.clear()
            removed_after.clear()
            off_topic, needs = parse_plan(raw, today, cycles, refs, answers=list(answers or []), note=clean, stats=dropped, counts=counts, removed=removed_after)
            break
        except (ValueError, TypeError) as exc:
            why = "JSONDecodeError" if isinstance(exc, json.JSONDecodeError) else "InvalidStructure"
            if attempt == 0:
                retried["n"], retried["why"] = 1, why
                continue
            limiter.give_back(today)
            return finish("bad_output", removed=removed, error=(why + " " + response_info()).strip())
    if off_topic:
        return finish("off_topic", removed=removed)
    return finish("ok", needs, removed)
