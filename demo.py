"""Demo: ReAct agent with tamper-evident audit trail."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from audited_agent.audit.models import Base, AuditEntry
from audited_agent.llm.mock_llm import MockLLM
from audited_agent.tools.calculator import CalculatorTool
from audited_agent.tools.python_repl import PythonReplTool
from audited_agent.agent.react_loop import ReactAgent
from audited_agent.audit.chain import verify_chain

print("=== Audited ReAct Agent Demo ===\n")
engine = create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)

responses = [
    "Thought: I need to calculate 144 / 12 first.\nAction: calculator\nAction Input: 144 / 12",
    "Thought: Got 12. Now square it.\nAction: calculator\nAction Input: 12 ** 2",
    "Thought: Done.\nFinal Answer: 144 / 12 = 12, and 12 squared = 144.",
]
llm = MockLLM(responses=responses)

with Session() as session:
    agent = ReactAgent(llm=llm, tools=[CalculatorTool(), PythonReplTool()], session=session)
    result = agent.run("What is 144 divided by 12, then squared?")
    print(f"Answer: {result.answer}")
    print(f"Steps:  {result.steps}\n")
    entries = session.query(AuditEntry).filter_by(run_id=result.run_id).order_by(AuditEntry.seq).all()
    print(f"  {'Seq':<5} {'Type':<22} Hash")
    print("  " + "-" * 50)
    for e in entries:
        print(f"  {e.seq:<5} {e.step_type:<22} {e.entry_hash[:14]}...")
    verification = verify_chain(session, result.run_id)
    print(f"\nChain: {'✓ VALID' if verification.valid else '✗ TAMPERED'}")
print("\nDemo complete.")
