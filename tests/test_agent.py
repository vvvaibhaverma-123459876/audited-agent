"""Tests for the ReAct agent loop using MockLLM."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from audited_agent.audit.models import Base, AuditEntry
from audited_agent.audit.chain import verify_chain
from audited_agent.agent.react_loop import ReactAgent
from audited_agent.agent.parser import parse_llm_output, ParsedStep
from audited_agent.llm.mock_llm import MockLLM
from audited_agent.tools.calculator import CalculatorTool
from audited_agent.tools.python_repl import PythonReplTool


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    s = SessionLocal()
    yield s
    s.close()


class TestParser:
    def test_parse_final_answer(self):
        text = "Thought: I know the answer.\nFinal Answer: 42"
        step = parse_llm_output(text)
        assert step.is_final
        assert step.final_answer == "42"
        assert step.thought == "I know the answer."

    def test_parse_action(self):
        text = "Thought: I should calculate.\nAction: calculator\nAction Input: 2 ** 32"
        step = parse_llm_output(text)
        assert not step.is_final
        assert step.action == "calculator"
        assert step.action_input == "2 ** 32"
        assert step.thought == "I should calculate."

    def test_parse_no_thought(self):
        text = "Action: calculator\nAction Input: 1+1"
        step = parse_llm_output(text)
        assert step.action == "calculator"
        assert step.thought is None

    def test_parse_final_without_thought(self):
        text = "Final Answer: done"
        step = parse_llm_output(text)
        assert step.is_final
        assert step.final_answer == "done"


class TestReactAgent:
    def test_single_step_final_answer(self, session):
        llm = MockLLM(["Thought: I know.\nFinal Answer: 42"])
        agent = ReactAgent(llm=llm, tools=[CalculatorTool()], session=session)
        result = agent.run("What is 6*7?")
        assert result.success
        assert result.answer == "42"
        assert result.run_id is not None

    def test_tool_use_calculator(self, session):
        llm = MockLLM([
            "Thought: I need to calculate.\nAction: calculator\nAction Input: 2 ** 32",
            "Thought: Got the result.\nFinal Answer: 2^32 is 4294967296",
        ])
        agent = ReactAgent(llm=llm, tools=[CalculatorTool()], session=session)
        result = agent.run("What is 2^32?")
        assert result.success
        assert "4294967296" in result.answer

    def test_tool_use_python_repl(self, session):
        llm = MockLLM([
            "Thought: I will use Python.\nAction: python_repl\nAction Input: print(sum(range(10)))",
            "Thought: The sum is 45.\nFinal Answer: sum(0..9) = 45",
        ])
        agent = ReactAgent(llm=llm, tools=[PythonReplTool()], session=session)
        result = agent.run("What is sum(0..9)?")
        assert result.success
        assert "45" in result.answer

    def test_unknown_tool_continues(self, session):
        llm = MockLLM([
            "Thought: I'll use a fake tool.\nAction: nonexistent\nAction Input: whatever",
            "Thought: Tool unavailable.\nFinal Answer: Could not use that tool.",
        ])
        agent = ReactAgent(llm=llm, tools=[CalculatorTool()], session=session)
        result = agent.run("Use unknown tool")
        assert result.success  # Agent gracefully handles unknown tool

    def test_max_steps_exceeded(self, session):
        # LLM always responds with an action, never a final answer
        responses = [
            "Thought: still thinking.\nAction: calculator\nAction Input: 1+1"
        ] * 20
        llm = MockLLM(responses)
        agent = ReactAgent(llm=llm, tools=[CalculatorTool()], session=session, max_steps=3)
        result = agent.run("Infinite loop query")
        assert not result.success
        assert "maximum steps" in result.answer.lower()

    def test_audit_entries_created(self, session):
        llm = MockLLM([
            "Thought: Computing.\nAction: calculator\nAction Input: 10 * 10",
            "Thought: Got 100.\nFinal Answer: 100",
        ])
        agent = ReactAgent(llm=llm, tools=[CalculatorTool()], session=session)
        result = agent.run("What is 10*10?")
        entries = (
            session.query(AuditEntry)
            .filter(AuditEntry.run_id == result.run_id)
            .order_by(AuditEntry.seq)
            .all()
        )
        step_types = [e.step_type for e in entries]
        assert "thought" in step_types
        assert "action" in step_types
        assert "observation" in step_types
        assert "answer" in step_types

    def test_audit_chain_valid_after_run(self, session):
        llm = MockLLM([
            "Thought: I'll calc.\nAction: calculator\nAction Input: 5 ** 2",
            "Thought: 25.\nFinal Answer: 25",
        ])
        agent = ReactAgent(llm=llm, tools=[CalculatorTool()], session=session)
        result = agent.run("5 squared?")
        verification = verify_chain(session, result.run_id)
        assert verification.valid

    def test_observation_contains_tool_output(self, session):
        llm = MockLLM([
            "Thought: Calc.\nAction: calculator\nAction Input: 7 * 6",
            "Thought: Done.\nFinal Answer: 42",
        ])
        agent = ReactAgent(llm=llm, tools=[CalculatorTool()], session=session)
        result = agent.run("What is 7*6?")
        entries = (
            session.query(AuditEntry)
            .filter(AuditEntry.run_id == result.run_id, AuditEntry.step_type == "observation")
            .all()
        )
        assert len(entries) == 1
        assert "42" in entries[0].tool_output
