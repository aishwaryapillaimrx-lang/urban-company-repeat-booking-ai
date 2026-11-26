"""Fixed extraction schema shared by the LLM layer, storage, and evaluation."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from discovery_engine.ingest.theme_pretag import THEME_TAXONOMY


class Theme(str, Enum):
    cancellations = "cancellations"
    refunds = "refunds"
    professional_behaviour = "professional_behaviour"
    support = "support"
    pricing = "pricing"
    reminders = "reminders"
    quality = "quality"
    convenience = "convenience"
    expectations = "expectations"
    switching_local = "switching_local"
    trust = "trust"
    other = "other"


class Intent(str, Enum):
    yes = "yes"
    no = "no"
    unclear = "unclear"


class Emotion(str, Enum):
    positive = "positive"
    neutral = "neutral"
    negative = "negative"
    mixed = "mixed"


class JourneyStage(str, Enum):
    pre_booking = "pre_booking"
    booking = "booking"
    in_service = "in_service"
    post_service = "post_service"
    rebooking_decision = "rebooking_decision"
    unknown = "unknown"


class Tenure(str, Enum):
    first_time = "first_time"
    lt_3m = "lt_3m"
    m3_12 = "m3_12"
    gt_12m = "gt_12m"
    unknown = "unknown"


class ExtractionMode(str, Enum):
    llm = "llm"
    heuristic = "heuristic"


assert tuple(theme.value for theme in Theme) == THEME_TAXONOMY


class LLMItem(BaseModel):
    """What the model is allowed to return; provenance is injected by code."""

    model_config = ConfigDict(extra="forbid")

    city: str | None = None
    category: str | None = None
    tenure: Tenure = Tenure.unknown
    journey_stage: JourneyStage = JourneyStage.unknown
    stated_reason: str = ""
    behaviour: str = ""
    unmet_need: str = ""
    intent_to_rebook: Intent = Intent.unclear
    emotion: Emotion = Emotion.neutral
    theme_tags: list[Theme] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class LLMResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[LLMItem]


class ExtractionRecord(BaseModel):
    """Committed extraction row (data/processed/extractions.jsonl)."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    record_id: str
    source: str
    source_type: str
    url: str
    date: str | None = None
    city: str | None = None
    category: str | None = None
    tenure: Tenure = Tenure.unknown
    journey_stage: JourneyStage = JourneyStage.unknown
    stated_reason: str = ""
    behaviour: str = ""
    unmet_need: str = ""
    intent_to_rebook: Intent = Intent.unclear
    emotion: Emotion = Emotion.neutral
    verbatim: str
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    theme_tags: list[Theme] = Field(default_factory=list)
    rating: float | None = None
    fixture: bool = False

    prompt_version: str
    model: str
    extracted_at: str
    extraction_mode: ExtractionMode = ExtractionMode.heuristic


def _harden(node: Any) -> None:
    """Make pydantic JSON schema acceptable to strict structured outputs."""
    if isinstance(node, dict):
        node.pop("title", None)
        node.pop("default", None)
        if node.get("type") == "object" and "properties" in node:
            node["additionalProperties"] = False
            node["required"] = list(node["properties"].keys())
        for value in node.values():
            _harden(value)
    elif isinstance(node, list):
        for value in node:
            _harden(value)


def strict_json_schema(model: type[BaseModel] = LLMItem) -> dict[str, Any]:
    item_schema = model.model_json_schema()
    defs = item_schema.pop("$defs", {})
    _harden(item_schema)
    for definition in defs.values():
        _harden(definition)
    wrapper: dict[str, Any] = {
        "type": "object",
        "properties": {"items": {"type": "array", "items": item_schema}},
        "required": ["items"],
        "additionalProperties": False,
    }
    if defs:
        wrapper["$defs"] = defs
    return wrapper
