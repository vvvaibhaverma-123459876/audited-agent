"""Tests for the audit log and hash chain."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from audited_agent.audit.models import Base, Run, AuditEntry
from audited_agent.audit.log import AuditLogger
from audited_agent.audit.chain import verify_chain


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


@pytest.fixture
def run_id(session):
    import datetime
    run = Run(query="test query", status="running", created_at=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))
    session.add(run)
    session.commit()
    return run.id


class TestAuditLogger:
    def test_append_only_increments_seq(self, session, run_id):
        logger = AuditLogger(session, run_id)
        e0 = logger.log_thought("first thought")
        e1 = logger.log_action("calculator", "2+2")
        e2 = logger.log_observation("calculator", "4")
        e3 = logger.log_answer("The answer is 4")
        assert e0.seq == 0
        assert e1.seq == 1
        assert e2.seq == 2
        assert e3.seq == 3

    def test_first_entry_prev_hash_is_zeros(self, session, run_id):
        logger = AuditLogger(session, run_id)
        e = logger.log_thought("test")
        assert e.prev_hash == "0" * 64

    def test_chain_links(self, session, run_id):
        logger = AuditLogger(session, run_id)
        e0 = logger.log_thought("step 0")
        e1 = logger.log_thought("step 1")
        assert e1.prev_hash == e0.entry_hash

    def test_entry_hash_not_empty(self, session, run_id):
        logger = AuditLogger(session, run_id)
        e = logger.log_thought("thought")
        assert len(e.entry_hash) == 64

    def test_different_content_different_hash(self, session, run_id):
        import datetime
        from audited_agent.audit.chain import compute_entry_hash
        prev = "0" * 64
        h1 = compute_entry_hash(prev, run_id, 0, "thought", "hello", None, None, None,
                                 datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat())
        h2 = compute_entry_hash(prev, run_id, 0, "thought", "world", None, None, None,
                                 datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None).isoformat())
        assert h1 != h2


class TestVerifyChain:
    def test_valid_chain(self, session, run_id):
        logger = AuditLogger(session, run_id)
        logger.log_thought("t1")
        logger.log_action("calc", "1+1")
        logger.log_observation("calc", "2")
        logger.log_answer("2")
        result = verify_chain(session, run_id)
        assert result.valid
        assert result.total_entries == 4

    def test_empty_run(self, session, run_id):
        result = verify_chain(session, run_id)
        assert result.valid
        assert result.total_entries == 0

    def test_tampered_content_detected(self, session, run_id):
        logger = AuditLogger(session, run_id)
        e = logger.log_thought("original thought")
        logger.log_answer("the answer")

        # Tamper with the first entry's content directly
        session.execute(
            AuditEntry.__table__.update()
            .where(AuditEntry.id == e.id)
            .values(content="TAMPERED CONTENT")
        )
        session.commit()

        result = verify_chain(session, run_id)
        assert not result.valid
        assert result.first_bad_seq == 0

    def test_tampered_hash_chain_detected(self, session, run_id):
        logger = AuditLogger(session, run_id)
        e0 = logger.log_thought("step 0")
        e1 = logger.log_thought("step 1")

        # Tamper: change e1's prev_hash to something wrong
        session.execute(
            AuditEntry.__table__.update()
            .where(AuditEntry.id == e1.id)
            .values(prev_hash="a" * 64)
        )
        session.commit()

        result = verify_chain(session, run_id)
        assert not result.valid

    def test_inserted_entry_detected(self, session, run_id):
        """Inserting a row mid-sequence breaks the chain."""
        import datetime
        from audited_agent.audit.chain import compute_entry_hash
        logger = AuditLogger(session, run_id)
        e0 = logger.log_thought("step 0")
        e1 = logger.log_thought("step 2")  # will be re-sequenced

        # Manually re-number e1 to seq=2 and insert a fake seq=1
        session.execute(
            AuditEntry.__table__.update()
            .where(AuditEntry.id == e1.id)
            .values(seq=2)
        )
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        fake_prev = e0.entry_hash
        fake_hash = compute_entry_hash(fake_prev, run_id, 1, "thought", "injected", None, None, None, now.isoformat())
        session.execute(
            AuditEntry.__table__.insert().values(
                run_id=run_id, seq=1, timestamp=now, step_type="thought",
                content="injected", prev_hash=fake_prev, entry_hash=fake_hash,
            )
        )
        session.commit()

        # The chain should now be broken because e1 (seq=2) doesn't chain from injected
        result = verify_chain(session, run_id)
        assert not result.valid
