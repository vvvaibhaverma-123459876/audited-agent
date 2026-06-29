"""Mock LLM for testing — no API key needed.

The mock drives a scripted ReAct conversation so tests can exercise the full
agent loop (thought → action → observation → answer) deterministically.
"""
from __future__ import annotations

from typing import Iterator

from .base import BaseLLM, LLMResponse, Message


class MockLLM(BaseLLM):
    """Returns pre-scripted responses in order.

    Usage::

        llm = MockLLM([
            "Thought: I should calculate 2**32\\nAction: calculator\\nAction Input: 2**32",
            "Thought: I have the answer\\nFinal Answer: 4294967296",
        ])
    """

    def __init__(self, responses: list[str], model: str = "mock-model"):
        self._responses = list(responses)
        self._idx = 0
        self.model = model
        self.calls: list[list[Message]] = []  # recorded for assertions

    def complete(self, messages: list[Message], stop: list[str] | None = None) -> LLMResponse:
        self.calls.append(list(messages))
        if self._idx >= len(self._responses):
            # Fallback: return a Final Answer so the loop terminates
            content = "Final Answer: (no more mock responses)"
        else:
            content = self._responses[self._idx]
        self._idx += 1
        return LLMResponse(
            content=content,
            model=self.model,
            prompt_tokens=len(" ".join(m.content for m in messages)) // 4,
            completion_tokens=len(content) // 4,
        )

    def reset(self) -> None:
        self._idx = 0
        self.calls.clear()
