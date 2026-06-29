"""SQLAlchemy models for the audit trail."""
from __future__ import annotations

import datetime
from typing import Optional

from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    String,
    Text,
    func,
    CheckConstraint,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Run(Base):
    """Represents a single agent invocation."""

    __tablename__ = "runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    query = Column(Text, nullable=False)
    answer = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="running")
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))
    finished_at = Column(DateTime, nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "query": self.query,
            "answer": self.answer,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
        }


class AuditEntry(Base):
    """One immutable audit record within a run."""

    __tablename__ = "audit_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(Integer, nullable=False, index=True)
    seq = Column(Integer, nullable=False)  # sequence within the run
    timestamp = Column(DateTime, nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))
    step_type = Column(
        String(32),
        nullable=False,
        # thought | action | observation | answer | error
    )
    content = Column(Text, nullable=False, default="")
    tool_name = Column(String(64), nullable=True)
    tool_input = Column(Text, nullable=True)
    tool_output = Column(Text, nullable=True)
    token_count = Column(Integer, nullable=True)
    prev_hash = Column(String(64), nullable=False, default="0" * 64)
    entry_hash = Column(String(64), nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "run_id": self.run_id,
            "seq": self.seq,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "step_type": self.step_type,
            "content": self.content,
            "tool_name": self.tool_name,
            "tool_input": self.tool_input,
            "tool_output": self.tool_output,
            "token_count": self.token_count,
            "prev_hash": self.prev_hash,
            "entry_hash": self.entry_hash,
        }
