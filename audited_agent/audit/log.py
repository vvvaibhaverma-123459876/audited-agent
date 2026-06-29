"""Append-only audit log writer."""
from __future__ import annotations

import datetime
from typing import Optional

from sqlalchemy.orm import Session

from .chain import compute_entry_hash
from .models import AuditEntry, Run


class AuditLogger:
    """Appends immutable, chained audit records for a single run."""

    def __init__(self, session: Session, run_id: int):
        self._session = session
        self._run_id = run_id
        self._seq = self._next_seq()

    def _next_seq(self) -> int:
        count = (
            self._session.query(AuditEntry)
            .filter(AuditEntry.run_id == self._run_id)
            .count()
        )
        return count

    def _last_hash(self) -> str:
        last = (
            self._session.query(AuditEntry)
            .filter(AuditEntry.run_id == self._run_id)
            .order_by(AuditEntry.seq.desc())
            .first()
        )
        return last.entry_hash if last else "0" * 64

    def log(
        self,
        step_type: str,
        content: str = "",
        tool_name: str | None = None,
        tool_input: str | None = None,
        tool_output: str | None = None,
        token_count: int | None = None,
    ) -> AuditEntry:
        """Append a new audit entry. Never updates or deletes existing rows."""
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        prev_hash = self._last_hash()

        entry_hash = compute_entry_hash(
            prev_hash=prev_hash,
            run_id=self._run_id,
            seq=self._seq,
            step_type=step_type,
            content=content,
            tool_name=tool_name,
            tool_input=tool_input,
            tool_output=tool_output,
            timestamp_iso=now.isoformat(),
        )

        entry = AuditEntry(
            run_id=self._run_id,
            seq=self._seq,
            timestamp=now,
            step_type=step_type,
            content=content,
            tool_name=tool_name,
            tool_input=tool_input,
            tool_output=tool_output,
            token_count=token_count,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )
        self._session.add(entry)
        self._session.commit()
        self._seq += 1
        return entry

    def log_thought(self, thought: str, token_count: int | None = None) -> AuditEntry:
        return self.log("thought", content=thought, token_count=token_count)

    def log_action(
        self, tool_name: str, tool_input: str, token_count: int | None = None
    ) -> AuditEntry:
        return self.log(
            "action",
            content=f"Calling tool: {tool_name}",
            tool_name=tool_name,
            tool_input=tool_input,
            token_count=token_count,
        )

    def log_observation(self, tool_name: str, tool_output: str) -> AuditEntry:
        return self.log(
            "observation",
            content=f"Observation from {tool_name}",
            tool_name=tool_name,
            tool_output=tool_output,
        )

    def log_answer(self, answer: str, token_count: int | None = None) -> AuditEntry:
        return self.log("answer", content=answer, token_count=token_count)

    def log_error(self, error: str) -> AuditEntry:
        return self.log("error", content=error)
