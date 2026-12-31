"""Base class for the editorial AI agents."""

from __future__ import annotations

from pydantic import BaseModel

from app.services.llm_service import LLMService, default_llm


class Agent:
    """An agent wraps a system prompt and returns validated structured output."""

    name: str = "agent"
    system_prompt: str = ""

    def __init__(self, llm: LLMService | None = None) -> None:
        self.llm = llm or default_llm()

    async def run_json(
        self,
        user_prompt: str,
        schema_cls: type[BaseModel],
        temperature: float = 0.3,
    ) -> BaseModel:
        return await self.llm.complete_json(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            schema_cls=schema_cls,
            temperature=temperature,
        )

    async def run_text(
        self,
        user_prompt: str,
        temperature: float = 0.5,
        max_tokens: int | None = None,
    ) -> str:
        return await self.llm.chat(
            [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
