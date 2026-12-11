"""Shared pre-LLM collector schema (section 4.2 of docs/engine_build_plan.md)."""

from __future__ import annotations

import hashlib
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_SOURCE_TYPES = {
    "play_store",
    "app_store",
    "reddit",
    "youtube",
    "nse_filing",
    "complaint_forum",
    "web_forum",
    "primary_research",
    "fixture_synthetic",
    "other",
}


def _text_hash(url: str, text: str) -> str:
    normalized = f"{url.strip().lower()}\x1f{' '.join(text.lower().split())}"
    return hashlib.sha1(normalized.encode("utf-8")).hexdigest()


class SourceRecord(BaseModel):
    """One public item before LLM extraction.

    `author` is retained for internal traceability only; it must never be
    copied into public evidence logs.
    """

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    source_type: str
    source_name: str
    url: str
    text: str
    review_id: str | None = None
    author: str | None = None
    date: str | None = None
    rating: float | None = Field(default=None, ge=0, le=5)
    title: str | None = None
    country: str = "IN"
    language: str | None = None
    service_category: str | None = None
    city: str | None = None
    scraped_at: str | None = None
    collected_at: str | None = None
    access_method: str | None = None
    theme_tags: list[str] = Field(default_factory=list)
    fixture: bool = False

    @field_validator("source_type")
    @classmethod
    def _known_source_type(cls, value: str) -> str:
        if value not in VALID_SOURCE_TYPES:
            raise ValueError(f"unknown source_type {value!r}")
        return value

    @field_validator("text")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        if len(value) < 5:
            raise ValueError("text is too short to be a usable item")
        return value

    @property
    def record_id(self) -> str:
        return self.review_id or _text_hash(self.url, self.text)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
