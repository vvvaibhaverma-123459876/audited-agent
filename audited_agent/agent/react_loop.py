"""ReAct loop: Thought → Action → Observation → repeat → Answer."""
from __future__ import annotations

import datetime
import textwrap
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy.orm import Session

from ..audit.log import AuditLogger
from ..audit.models import Run
from ..llm.base import BaseLLM, Message
from ..tools.base import BaseTool
from .parser import parse_llm_output

_SYSTEM_PROMPT_TEMPLATE = """\
You are a helpful reasoning agent that answers questions step by step.

You have access to the following tools:
{tool_descriptions}

To use a tool, respond with EXACTLY this format (no deviations):
Thought: <your reasoning>
Action: <tool name>
Action Input: <tool input>

When you have enough information to answer, respond with:
Thought: <your reasoning>
Final Answer: <your final answer>

Always start with a Thought. Be concise. Do not invent tool outputs.
Available tool names: {tool_names}
"""


@dataclass
class AgentResult:
    run_id: int
    query: str
    answer: str
    steps: int
    success: bool
    error: str | None = None


class ReactAgent:
    """Drives the ReAct loop, logging every step to the audit trail."""

    def __init__(
        self,
        llm: BaseLLM,
        tools: list[BaseTool],
        session: Session,
        max_steps: int = 15,
    ):
        self.llm = llm
        self.tools = {t.name: t for t in tools}
        self.session = session
        self.max_steps = max_steps

    def _build_system_prompt(self) -> str:
        descriptions = "\n".join(
            f"- {t.name}: {t.description}" for t in self.tools.values()
        )
        names = ", ".join(self.tools.keys())
        return _SYSTEM_PROMPT_TEMPLATE.format(
            tool_descriptions=descriptions, tool_names=names
        )

    def run(self, query: str) -> AgentResult:
        """Execute the full ReAct loop for a query. Returns AgentResult."""
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        db_run = Run(query=query, status="running", created_at=now)
        self.session.add(db_run)
        self.session.commit()
        run_id: int = db_run.id  # type: ignore[assignment]

        logger = AuditLogger(self.session, run_id)
        messages: list[Message] = [
            Message(role="system", content=self._build_system_prompt()),
            Message(role="user", content=query),
        ]
        conversation_context = f"Question: {query}\n"

        steps = 0
        answer = ""
        success = True
        error_msg = None

        try:
            for step in range(self.max_steps):
                steps = step + 1
                llm_response = self.llm.complete(
                    messages,
                    stop=["Observation:"],
                )
                raw = llm_response.content
                parsed = parse_llm_output(raw)

                # Log thought
                if parsed.thought:
                    logger.log_thought(
                        parsed.thought,
                        token_count=llm_response.total_tokens,
                    )

                if parsed.is_final:
                    answer = parsed.final_answer or ""
                    logger.log_answer(answer, token_count=llm_response.total_tokens)
                    conversation_context += f"{raw}\n"
                    break

                if parsed.action:
                    tool_name = parsed.action.strip().lower()
                    tool_input = parsed.action_input or ""

                    logger.log_action(
                        tool_name=tool_name,
                        tool_input=tool_input,
                        token_count=llm_response.total_tokens,
                    )

                    tool = self.tools.get(tool_name)
                    if tool is None:
                        obs_text = f"Error: unknown tool '{tool_name}'. Available: {list(self.tools.keys())}"
                        logger.log_observation(tool_name, obs_text)
                    else:
                        result = tool.run(tool_input)
                        obs_text = result.output if result.success else f"Error: {result.error}"
                        logger.log_observation(tool_name, obs_text)

                    # Append assistant message and observation to conversation
                    messages.append(Message(role="assistant", content=raw))
                    observation_msg = f"Observation: {obs_text}"
                    messages.append(Message(role="user", content=observation_msg))
                    conversation_context += f"{raw}\n{observation_msg}\n"
                else:
                    # No action and no final answer — treat as a thought and ask again
                    messages.append(Message(role="assistant", content=raw))
                    messages.append(
                        Message(
                            role="user",
                            content="Please continue. Use Action/Action Input or provide a Final Answer.",
                        )
                    )

            else:
                # Hit max steps
                answer = "Agent reached maximum steps without a final answer."
                logger.log_error(f"Max steps ({self.max_steps}) exceeded")
                success = False

        except Exception as exc:
            error_msg = str(exc)
            logger.log_error(f"Agent error: {error_msg}")
            success = False
            answer = f"Agent encountered an error: {error_msg}"

        # Update run record
        db_run.answer = answer
        db_run.status = "success" if success else "error"
        db_run.finished_at = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        self.session.commit()

        return AgentResult(
            run_id=run_id,
            query=query,
            answer=answer,
            steps=steps,
            success=success,
            error=error_msg,
        )
