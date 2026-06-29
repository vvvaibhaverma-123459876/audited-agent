"""OpenAI-backed LLM implementation."""
from __future__ import annotations

import os
from typing import Optional

from .base import BaseLLM, LLMResponse, Message


class OpenAILLM(BaseLLM):
    """Calls OpenAI chat completions API."""

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        api_key: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY", "")

        try:
            import openai
            self._openai = openai
        except ImportError as exc:
            raise ImportError(
                "openai package is required for OpenAILLM. "
                "Install with: pip install openai"
            ) from exc

    def complete(self, messages: list[Message], stop: list[str] | None = None) -> LLMResponse:
        client = self._openai.OpenAI(api_key=self._api_key)
        oai_messages = [{"role": m.role, "content": m.content} for m in messages]
        kwargs: dict = {
            "model": self.model,
            "messages": oai_messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if stop:
            kwargs["stop"] = stop

        response = client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        usage = response.usage

        return LLMResponse(
            content=choice.message.content or "",
            model=response.model,
            prompt_tokens=usage.prompt_tokens if usage else 0,
            completion_tokens=usage.completion_tokens if usage else 0,
        )
