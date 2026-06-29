"""Hash-chain utilities for tamper-evident audit trail."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from .models import AuditEntry


def compute_entry_hash(
    prev_hash: str,
    run_id: int,
    seq: int,
    step_type: str,
    content: str,
    tool_name: str | None,
    tool_input: str | None,
    tool_output: str | None,
    timestamp_iso: str,
) -> str:
    """Deterministically hash an audit entry chained to the previous hash."""
    payload = json.dumps(
        {
            "prev_hash": prev_hash,
            "run_id": run_id,
            "seq": seq,
            "step_type": step_type,
            "content": content,
            "tool_name": tool_name,
            "tool_input": tool_input,
            "tool_output": tool_output,
            "timestamp": timestamp_iso,
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass
class VerificationResult:
    valid: bool
    total_entries: int
    first_bad_seq: int | None = None
    error: str | None = None

    def __str__(self) -> str:
        if self.valid:
            return f"Chain valid: {self.total_entries} entries verified."
        return (
            f"Chain INVALID at seq={self.first_bad_seq}: {self.error} "
            f"({self.total_entries} entries checked)"
        )


def verify_chain(session: Session, run_id: int) -> VerificationResult:
    """Verify the hash chain for all audit entries in a run.

    Returns a VerificationResult indicating whether the chain is intact.
    Any modification to content, order, or hash fields is detectable.
    """
    entries: list[AuditEntry] = (
        session.query(AuditEntry)
        .filter(AuditEntry.run_id == run_id)
        .order_by(AuditEntry.seq)
        .all()
    )

    if not entries:
        return VerificationResult(valid=True, total_entries=0)

    for i, entry in enumerate(entries):
        # Sequence must be contiguous starting at 0
        if entry.seq != i:
            return VerificationResult(
                valid=False,
                total_entries=i,
                first_bad_seq=entry.seq,
                error=f"Sequence gap: expected {i}, got {entry.seq}",
            )

        expected_prev = "0" * 64 if i == 0 else entries[i - 1].entry_hash
        if entry.prev_hash != expected_prev:
            return VerificationResult(
                valid=False,
                total_entries=i,
                first_bad_seq=entry.seq,
                error="prev_hash mismatch (chain broken)",
            )

        recomputed = compute_entry_hash(
            prev_hash=entry.prev_hash,
            run_id=entry.run_id,
            seq=entry.seq,
            step_type=entry.step_type,
            content=entry.content,
            tool_name=entry.tool_name,
            tool_input=entry.tool_input,
            tool_output=entry.tool_output,
            timestamp_iso=entry.timestamp.isoformat() if entry.timestamp else "",
        )
        if recomputed != entry.entry_hash:
            return VerificationResult(
                valid=False,
                total_entries=i,
                first_bad_seq=entry.seq,
                error="entry_hash mismatch (content tampered)",
            )

    return VerificationResult(valid=True, total_entries=len(entries))
