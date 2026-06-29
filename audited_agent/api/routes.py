"""FastAPI route definitions."""
from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from ..audit.chain import verify_chain
from ..audit.models import AuditEntry, Run
from ..agent.react_loop import ReactAgent
from ..llm.openai_llm import OpenAILLM
from ..llm.mock_llm import MockLLM
from ..tools import DEFAULT_TOOLS


class RunRequest(BaseModel):
    query: str


class RunResponse(BaseModel):
    run_id: int
    query: str
    answer: str
    steps: int
    success: bool


def build_router(session_factory: sessionmaker) -> APIRouter:
    router = APIRouter()

    def get_db() -> Session:  # type: ignore[return]
        session: Session = session_factory()
        try:
            yield session
        finally:
            session.close()

    def get_llm():
        api_key = os.environ.get("OPENAI_API_KEY", "")
        if api_key:
            return OpenAILLM(api_key=api_key)
        # Fall back to mock in dev/test environments
        return MockLLM(
            responses=[
                "Thought: I need to answer the question.\nFinal Answer: (No OPENAI_API_KEY set — using mock LLM)"
            ]
        )

    @router.post("/run", response_model=RunResponse, summary="Run the agent on a query")
    def run_agent(body: RunRequest, db: Session = Depends(get_db)) -> RunResponse:
        llm = get_llm()
        agent = ReactAgent(llm=llm, tools=list(DEFAULT_TOOLS), session=db)
        result = agent.run(body.query)
        return RunResponse(
            run_id=result.run_id,
            query=result.query,
            answer=result.answer,
            steps=result.steps,
            success=result.success,
        )

    @router.get("/runs", summary="List all agent runs")
    def list_runs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
        runs = db.query(Run).order_by(Run.id.desc()).all()
        return [r.to_dict() for r in runs]

    @router.get("/runs/{run_id}/audit", summary="Get audit trail for a run")
    def get_audit(run_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
        run = db.query(Run).filter(Run.id == run_id).first()
        if not run:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
        entries = (
            db.query(AuditEntry)
            .filter(AuditEntry.run_id == run_id)
            .order_by(AuditEntry.seq)
            .all()
        )
        verification = verify_chain(db, run_id)
        return {
            "run": run.to_dict(),
            "chain_valid": verification.valid,
            "chain_message": str(verification),
            "entries": [e.to_dict() for e in entries],
        }

    @router.get("/runs/{run_id}/verify", summary="Verify hash chain integrity for a run")
    def verify_run_chain(run_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
        run = db.query(Run).filter(Run.id == run_id).first()
        if not run:
            raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
        result = verify_chain(db, run_id)
        return {
            "run_id": run_id,
            "valid": result.valid,
            "total_entries": result.total_entries,
            "message": str(result),
        }

    return router
