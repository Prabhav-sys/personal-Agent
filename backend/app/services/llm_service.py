"""Provider-agnostic LLM service.

Supports OpenAI-compatible providers (Groq, OpenAI, Gemini) and Anthropic's
native Messages API. Agents call ``complete_json`` to get validated structured
output; raw ``chat`` is available for the dashboard copilot.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Sequence

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when the LLM provider is unreachable or returns unusable output."""


def _extract_json_object(text: str) -> dict[str, Any]:
    """Extract the first balanced JSON object from an LLM response.

    Handles markdown code fences and surrounding prose.
    """

    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    start = cleaned.find("{")
    if start == -1:
        raise LLMError("LLM response did not contain a JSON object")

    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(cleaned)):
        char = cleaned[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return json.loads(cleaned[start : index + 1])

    raise LLMError("LLM response contained an unbalanced JSON object")


class LLMService:
    """Chat and structured-JSON completion for any configured provider."""

    def __init__(self, config: Settings = settings) -> None:
        self.config = config

    @property
    def is_configured(self) -> bool:
        if self.config.llm_provider == "anthropic":
            return bool(self.config.anthropic_api_key.get_secret_value())
        key = self._openai_compatible_key()
        return bool(key)

    def _openai_compatible_key(self) -> str | None:
        if self.config.llm_provider == "groq":
            return self.config.groq_api_key.get_secret_value()
        if self.config.llm_provider == "openai":
            return self.config.openai_api_key.get_secret_value()
        if self.config.llm_provider == "gemini":
            return self.config.gemini_api_key.get_secret_value()
        return None

    def _openai_compatible_base_url(self) -> str:
        if self.config.llm_provider == "groq":
            return self.config.groq_base_url
        if self.config.llm_provider == "gemini":
            return "https://generativelanguage.googleapis.com/v1beta/openai/"
        return self.config.openai_base_url

    def _client(self) -> AsyncOpenAI:
        key = self._openai_compatible_key()
        if not key:
            raise LLMError(
                f"No API key configured for provider '{self.config.llm_provider}'"
            )
        return AsyncOpenAI(
            api_key=key,
            base_url=self._openai_compatible_base_url(),
        )

    async def chat(
        self,
        messages: Sequence[dict[str, str]],
        temperature: float = 0.4,
        max_tokens: int | None = None,
    ) -> str:
        if not self.is_configured:
            raise LLMError(
                "LLM provider is not configured; set the API key in the backend .env"
            )

        if self.config.llm_provider == "anthropic":
            return await self._chat_anthropic(messages, temperature, max_tokens)

        client = self._client()
        try:
            response = await client.chat.completions.create(
                model=self.config.llm_model,
                messages=list(messages),
                temperature=temperature,
                max_tokens=max_tokens or 4096,
            )
        except Exception as error:  # pragma: no cover - provider transport errors
            raise LLMError(f"LLM request failed: {error}") from error

        content = response.choices[0].message.content
        if not content:
            raise LLMError("LLM returned an empty response")
        return content

    async def _chat_anthropic(
        self,
        messages: Sequence[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
    ) -> str:
        import httpx

        api_key = self.config.anthropic_api_key.get_secret_value()
        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        user_parts = [m for m in messages if m["role"] != "system"]

        payload: dict[str, Any] = {
            "model": self.config.llm_model,
            "max_tokens": max_tokens or 4096,
            "temperature": temperature,
            "messages": [
                {"role": m["role"], "content": m["content"]} for m in user_parts
            ],
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)

        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        blocks = data.get("content") or []
        text = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
        if not text:
            raise LLMError("Anthropic returned an empty response")
        return text

    async def complete_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema_cls: type[BaseModel],
        temperature: float = 0.3,
    ) -> BaseModel:
        """Run a chat completion and validate the JSON against ``schema_cls``."""

        raw = await self.chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
        )

        try:
            payload = _extract_json_object(raw)
        except (LLMError, json.JSONDecodeError) as error:
            raise LLMError(f"LLM output was not valid JSON: {error}") from error

        try:
            return schema_cls.model_validate(payload)
        except ValidationError as error:
            raise LLMError(f"LLM JSON did not satisfy the schema: {error}") from error


def default_llm() -> LLMService:
    return LLMService()
