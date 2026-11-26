"""Groq client (OpenAI-compatible) with retries and structured JSON output."""

from __future__ import annotations

import json
import random
import re
import time
from typing import Any

from discovery_engine.config import Settings, get_settings
from discovery_engine.llm.errors import LLMError


class GroqError(LLMError):
    """Raised when the provider cannot return a usable response."""


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


class GroqClient:
    def __init__(self, settings: Settings | None = None, client: Any | None = None) -> None:
        self.settings = settings or get_settings()
        if client is not None:
            self._client = client
            return
        if not self.settings.has_llm:
            raise GroqError("GROQ_API_KEY is not set")
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover
            raise GroqError("openai package is not installed") from exc
        self._client = OpenAI(
            api_key=self.settings.groq_api_key,
            base_url=self.settings.groq_base_url,
            timeout=self.settings.llm_timeout_s,
        )

    def _status_code(self, exc: Exception) -> int | None:
        return getattr(exc, "status_code", None) or getattr(exc, "status", None)

    def _retryable(self, exc: Exception) -> bool:
        status = self._status_code(exc)
        if status is not None:
            return status in {408, 409, 425, 429} or status >= 500
        name = type(exc).__name__.lower()
        return any(token in name for token in ("connection", "timeout", "ratelimit"))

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

    def _call(
        self,
        *,
        model: str,
        system: str,
        user: str,
        schema_name: str,
        schema: dict[str, Any] | None,
        json_mode: bool,
        temperature: float,
        max_tokens: int,
    ) -> str:
        if schema is not None:
            response_format: dict[str, Any] | None = {
                "type": "json_schema",
                "json_schema": {"name": schema_name, "schema": schema, "strict": True},
            }
            system_with_schema = system
        elif json_mode:
            response_format = {"type": "json_object"}
            system_with_schema = system
        else:
            response_format = None
            system_with_schema = system

        last_error: Exception | None = None
        used_plain_json = False
        for attempt in range(self.settings.llm_max_retries):
            try:
                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_with_schema},
                        {"role": "user", "content": user},
                    ],
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
                if response_format is not None:
                    kwargs["response_format"] = response_format
                response = self._client.chat.completions.create(**kwargs)
                content = response.choices[0].message.content or ""
                return _strip_fences(content)
            except Exception as exc:  # provider errors vary by SDK version
                last_error = exc
                status = self._status_code(exc)
                if status == 400 and schema is not None and not used_plain_json:
                    used_plain_json = True
                    response_format = {"type": "json_object"}
                    system_with_schema = (
                        system
                        + "\n\nReturn ONLY a JSON object matching this schema:\n"
                        + json.dumps(schema, separators=(",", ":"))
                    )
                    continue
                if not self._retryable(exc) or attempt == self.settings.llm_max_retries - 1:
                    break
                wait = self._retry_after(exc)
                if wait is None:
                    wait = (1.8**attempt) + random.uniform(0, 0.75)
                time.sleep(min(120.0, wait + 1.0))
        raise GroqError(f"Groq call failed after retries: {last_error}") from last_error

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
        content = self._call(
            model=model or self.settings.extraction_model,
            system=system,
            user=user,
            schema_name=schema_name,
            schema=schema,
            json_mode=True,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise GroqError(f"Model returned non-JSON content: {content[:300]}") from exc
        if not isinstance(parsed, dict):
            raise GroqError(f"Expected a JSON object, got {type(parsed).__name__}")
        return parsed

    def text_completion(
        self,
        *,
        system: str,
        user: str,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> str:
        return self._call(
            model=model or self.settings.reasoning_model,
            system=system,
            user=user,
            schema_name="text",
            schema=None,
            json_mode=False,
            temperature=temperature,
            max_tokens=max_tokens,
        )
