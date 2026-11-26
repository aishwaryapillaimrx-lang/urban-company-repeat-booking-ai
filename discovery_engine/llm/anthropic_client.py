"""Anthropic Claude client with tool-forced structured JSON and retries."""

from __future__ import annotations

import copy
import json
import random
import re
import time
from typing import Any

from discovery_engine.config import Settings, get_settings
from discovery_engine.llm.errors import LLMError


def _inline_refs(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$defs/"):
            name = ref.split("/")[-1]
            target = copy.deepcopy(defs.get(name, {}))
            extra = {k: v for k, v in node.items() if k != "$ref"}
            if extra:
                target.update(extra)
            return _inline_refs(target, defs)
        return {key: _inline_refs(value, defs) for key, value in node.items()}
    if isinstance(node, list):
        return [_inline_refs(item, defs) for item in node]
    return node


def _prepare_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Claude tool schemas are happier without $ref/$defs indirection."""
    defs = schema.get("$defs") or {}
    resolved = _inline_refs(schema, defs)
    if isinstance(resolved, dict):
        resolved.pop("$defs", None)
    return resolved


class AnthropicClient:
    def __init__(self, settings: Settings | None = None, client: Any | None = None) -> None:
        self.settings = settings or get_settings()
        if client is not None:
            self._client = client
            return
        if not self.settings.has_llm:
            raise LLMError("CLAUDE_API_KEY is not set")
        try:
            from anthropic import Anthropic
        except ImportError as exc:  # pragma: no cover
            raise LLMError("anthropic package is not installed") from exc
        self._client = Anthropic(
            api_key=self.settings.anthropic_api_key,
            base_url=self.settings.anthropic_base_url,
            timeout=self.settings.llm_timeout_s,
            max_retries=0,
        )

    def _status_code(self, exc: Exception) -> int | None:
        return getattr(exc, "status_code", None) or getattr(exc, "status", None)

    def _retryable(self, exc: Exception) -> bool:
        status = self._status_code(exc)
        if status is not None:
            return status in {408, 409, 425, 429} or status >= 500
        name = type(exc).__name__.lower()
        return any(token in name for token in ("connection", "timeout", "ratelimit", "overloaded"))

    def _retry_after(self, exc: Exception) -> float | None:
        response = getattr(exc, "response", None)
        headers = getattr(response, "headers", None) or {}
        value = headers.get("retry-after") if hasattr(headers, "get") else None
        if value:
            try:
                return float(value)
            except (TypeError, ValueError):
                pass
        match = re.search(r"try again in ([0-9.]+)\s*s", str(exc))
        if match:
            return float(match.group(1))
        return None

    def _create(self, **kwargs: Any) -> Any:
        last_error: Exception | None = None
        for attempt in range(self.settings.llm_max_retries):
            try:
                return self._client.messages.create(**kwargs)
            except Exception as exc:  # provider errors vary by SDK version
                last_error = exc
                if not self._retryable(exc) or attempt == self.settings.llm_max_retries - 1:
                    break
                wait = self._retry_after(exc)
                if wait is None:
                    wait = (1.8**attempt) + random.uniform(0, 0.75)
                time.sleep(min(120.0, wait + 1.0))
        raise LLMError(f"Claude call failed after retries: {last_error}") from last_error

    def json_completion(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, Any] | None = None,
        schema_name: str = "response",
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> dict[str, Any]:
        if schema is None:
            raise LLMError("json_completion requires a schema")
        tool = {
            "name": schema_name,
            "description": "Return the structured result for this request.",
            "input_schema": _prepare_schema(schema),
        }
        try:
            response = self._create(
                model=model or self.settings.extraction_model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                tools=[tool],
                tool_choice={"type": "tool", "name": schema_name},
            )
        except LLMError as exc:
            if "tool_choice" not in str(exc):
                raise
            response = self._create(
                model=model or self.settings.extraction_model,
                max_tokens=max_tokens,
                system=(
                    system
                    + f"\n\nYou must call the `{schema_name}` tool with the structured result."
                ),
                messages=[{"role": "user", "content": user}],
                tools=[tool],
                tool_choice={"type": "auto"},
            )
        if getattr(response, "stop_reason", None) == "max_tokens":
            raise LLMError("Claude response truncated at max_tokens")
        for block in getattr(response, "content", []) or []:
            if getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == schema_name:
                value = getattr(block, "input", None)
                if isinstance(value, dict):
                    return value
                raise LLMError("Claude tool input was not an object")
        text = "".join(
            getattr(block, "text", "") for block in getattr(response, "content", []) or []
            if getattr(block, "type", None) == "text"
        ).strip()
        if text:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise LLMError(f"Claude returned non-JSON text: {text[:300]}") from exc
            if isinstance(parsed, dict):
                return parsed
        raise LLMError("Claude returned no tool output")

    def text_completion(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> str:
        response = self._create(
            model=model or self.settings.reasoning_model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(
            getattr(block, "text", "") for block in getattr(response, "content", []) or []
            if getattr(block, "type", None) == "text"
        ).strip()
