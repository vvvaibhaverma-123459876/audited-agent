"""FastAPI application factory."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from ..db import create_db_engine, make_session_factory
from .routes import build_router


def create_app(db_url: str | None = None, session_factory: sessionmaker | None = None) -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        db_url: Override database URL (for testing).
        session_factory: Override session factory (for testing).
    """
    if session_factory is None:
        engine = create_db_engine(db_url or os.environ.get("DATABASE_URL", "sqlite:///./audited_agent.db"))
        session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        yield

    app = FastAPI(
        title="Audited Agent API",
        description="ReAct LLM agent with immutable tamper-evident audit trail",
        version="1.0.0",
        lifespan=lifespan,
    )
    router = build_router(session_factory)
    app.include_router(router)
    return app
