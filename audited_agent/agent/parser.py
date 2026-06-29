"""Parse ReAct-format LLM output into structured steps."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class ParsedStep:
    thought: str | None
    action: str | None          # tool name
    action_input: str | None    # tool input
    final_answer: str | None

    @property
    def is_final(self) -> bool:
        return self.final_answer is not None


_THOUGHT_RE = re.compile(r"Thought\s*:\s*(.*?)(?=\n(?:Action|Final Answer)\s*:|$)", re.S | re.I)
_ACTION_RE = re.compile(r"Action\s*:\s*(.+?)(?:\n|$)", re.I)
_ACTION_INPUT_RE = re.compile(r"Action\s*Input\s*:\s*(.*?)(?=\nObservation\s*:|$)", re.S | re.I)
_FINAL_ANSWER_RE = re.compile(r"Final\s*Answer\s*:\s*(.*)", re.S | re.I)


def parse_llm_output(text: str) -> ParsedStep:
    """Parse a single LLM output turn into a ParsedStep.

    Handles:
      Thought: ...
      Action: tool_name
      Action Input: ...

    Or:
      Thought: ...
      Final Answer: ...
    """
    text = text.strip()

    final_match = _FINAL_ANSWER_RE.search(text)
    if final_match:
        thought_match = _THOUGHT_RE.search(text)
        thought = thought_match.group(1).strip() if thought_match else None
        return ParsedStep(
            thought=thought,
            action=None,
            action_input=None,
            final_answer=final_match.group(1).strip(),
        )

    thought_match = _THOUGHT_RE.search(text)
    action_match = _ACTION_RE.search(text)
    action_input_match = _ACTION_INPUT_RE.search(text)

    thought = thought_match.group(1).strip() if thought_match else None
    action = action_match.group(1).strip() if action_match else None
    action_input = action_input_match.group(1).strip() if action_input_match else None

    if action is None and thought is None:
        # Treat the whole response as a thought
        thought = text

    return ParsedStep(
        thought=thought,
        action=action,
        action_input=action_input,
        final_answer=None,
    )
