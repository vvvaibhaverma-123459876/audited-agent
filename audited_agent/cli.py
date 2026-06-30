"""CLI entry point for audited_agent.

Usage:
    python -m audited_agent run "What is 2^32 and what year was Python created?"
    python -m audited_agent verify <run_id>
    python -m audited_agent audit <run_id>
    python -m audited_agent list
    python -m audited_agent serve
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def _get_session():
    from .db import create_db_engine, make_session_factory
    db_url = os.environ.get("DATABASE_URL", "sqlite:///./audited_agent.db")
    engine = create_db_engine(db_url)
    SessionLocal = make_session_factory(engine)
    return SessionLocal()


def _get_llm(query: str = ""):
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if api_key:
        from .llm.openai_llm import OpenAILLM
        return OpenAILLM(api_key=api_key)
    from .llm.mock_llm import MockLLM
    print("[WARNING] OPENAI_API_KEY not set — using mock LLM. Set OPENAI_API_KEY for real responses.", file=sys.stderr)
    q = query.lower()
    # Detect math expressions: digits + operators
    import re
    has_math = bool(re.search(r'\d[\d\s\+\-\*\/\^\%\(\)\.]*[\+\-\*\/\^\%]\s*\d', q)) or any(
        w in q for w in ("calculate", "compute", "factorial", "sqrt", "power", "modulo")
    )
    has_fact = any(w in q for w in (
        "who", "when", "where", "what is", "history", "invented", "born", "created",
        "founded", "discover", "capital", "president", "author", "wrote",
    ))
    if has_math:
        # Extract a plausible math expression from the query
        expr_match = re.search(r'(\d[\d\s\+\-\*\/\^\%\(\)\.]*[\+\-\*\/\^\%]\s*\d[\d\s\+\-\*\/\^\%\(\)\.]*)', query)
        expr = expr_match.group(1).strip().replace("^", "**") if expr_match else "1+1"
        try:
            answer = str(eval(expr, {"__builtins__": {}}))  # noqa: S307
        except Exception:
            answer = expr  # pass raw to calculator tool
        responses = [
            f"Thought: I need to calculate this expression.\nAction: calculator\nAction Input: {expr}",
            f"Thought: The calculator returned {answer}.\nFinal Answer: {answer}",
        ]
    elif has_fact:
        topic = re.sub(r'^(who|when|where|what is|tell me about)\s+', '', q).strip()
        responses = [
            f"Thought: I should look this up on Wikipedia.\nAction: wikipedia\nAction Input: {topic}",
            f"Thought: I found relevant information about {topic}.\nFinal Answer: Based on Wikipedia, {topic} is a notable topic. (Run with OPENAI_API_KEY for a real answer.)",
        ]
    else:
        responses = [
            f"Thought: I'll search for information about this query.\nAction: search\nAction Input: {query}",
            f"Thought: I have enough information to answer.\nFinal Answer: (Mock response — set OPENAI_API_KEY for a real answer to: {query})",
        ]
    return MockLLM(responses=responses)


def cmd_run(args: argparse.Namespace) -> None:
    from .agent.react_loop import ReactAgent
    from .tools import DEFAULT_TOOLS

    session = _get_session()
    llm = _get_llm(args.query)
    agent = ReactAgent(llm=llm, tools=list(DEFAULT_TOOLS), session=session)

    print(f"\n{'='*60}")
    print(f"Query: {args.query}")
    print(f"{'='*60}\n")

    result = agent.run(args.query)

    # Print audit trail
    from .audit.models import AuditEntry
    entries = (
        session.query(AuditEntry)
        .filter(AuditEntry.run_id == result.run_id)
        .order_by(AuditEntry.seq)
        .all()
    )
    for entry in entries:
        icon = {
            "thought": "💭",
            "action": "🔧",
            "observation": "👁️ ",
            "answer": "✅",
            "error": "❌",
        }.get(entry.step_type, "•")
        # Use plain ASCII for portability
        icon = {"thought": "[THOUGHT]", "action": "[ACTION]", "observation": "[OBS]",
                "answer": "[ANSWER]", "error": "[ERROR]"}.get(entry.step_type, "[STEP]")
        print(f"Step {entry.seq} {icon} {entry.step_type.upper()}")
        if entry.content:
            print(f"  {entry.content}")
        if entry.tool_name:
            print(f"  Tool: {entry.tool_name}")
        if entry.tool_input:
            print(f"  Input: {entry.tool_input}")
        if entry.tool_output:
            out = entry.tool_output[:200] + "..." if len(entry.tool_output) > 200 else entry.tool_output
            print(f"  Output: {out}")
        if entry.token_count:
            print(f"  Tokens: {entry.token_count}")
        print()

    print(f"{'='*60}")
    print(f"Run ID: {result.run_id}")
    print(f"Steps:  {result.steps}")
    print(f"Status: {'SUCCESS' if result.success else 'ERROR'}")
    print(f"\nAnswer: {result.answer}")
    print(f"{'='*60}\n")

    # Verify chain
    from .audit.chain import verify_chain
    verification = verify_chain(session, result.run_id)
    print(f"Audit chain: {verification}")
    session.close()


def cmd_verify(args: argparse.Namespace) -> None:
    from .audit.chain import verify_chain
    session = _get_session()
    result = verify_chain(session, args.run_id)
    print(result)
    session.close()
    sys.exit(0 if result.valid else 1)


def cmd_audit(args: argparse.Namespace) -> None:
    from .audit.models import AuditEntry, Run
    session = _get_session()
    run = session.query(Run).filter(Run.id == args.run_id).first()
    if not run:
        print(f"Run {args.run_id} not found", file=sys.stderr)
        sys.exit(1)
    entries = (
        session.query(AuditEntry)
        .filter(AuditEntry.run_id == args.run_id)
        .order_by(AuditEntry.seq)
        .all()
    )
    data = {"run": run.to_dict(), "entries": [e.to_dict() for e in entries]}
    print(json.dumps(data, indent=2))
    session.close()


def cmd_list(args: argparse.Namespace) -> None:
    from .audit.models import Run
    session = _get_session()
    runs = session.query(Run).order_by(Run.id.desc()).all()
    if not runs:
        print("No runs found.")
    for run in runs:
        print(f"  [{run.id}] {run.status:8s}  {run.created_at}  {run.query[:60]}")
    session.close()


def cmd_serve(args: argparse.Namespace) -> None:
    try:
        import uvicorn
    except ImportError:
        print("uvicorn is required to serve. Install with: pip install uvicorn", file=sys.stderr)
        sys.exit(1)
    from .api.app import create_app
    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="audited_agent",
        description="ReAct LLM agent with tamper-evident audit trail",
    )
    sub = parser.add_subparsers(dest="command")

    run_p = sub.add_parser("run", help="Run the agent on a query")
    run_p.add_argument("query", help="The question to answer")

    verify_p = sub.add_parser("verify", help="Verify hash chain for a run")
    verify_p.add_argument("run_id", type=int, help="Run ID to verify")

    audit_p = sub.add_parser("audit", help="Print full audit trail as JSON")
    audit_p.add_argument("run_id", type=int, help="Run ID")

    sub.add_parser("list", help="List all runs")

    serve_p = sub.add_parser("serve", help="Start FastAPI server")
    serve_p.add_argument("--host", default="0.0.0.0")
    serve_p.add_argument("--port", type=int, default=8000)

    args = parser.parse_args()
    if args.command == "run":
        cmd_run(args)
    elif args.command == "verify":
        cmd_verify(args)
    elif args.command == "audit":
        cmd_audit(args)
    elif args.command == "list":
        cmd_list(args)
    elif args.command == "serve":
        cmd_serve(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
