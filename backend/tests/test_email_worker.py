import smtplib
from unittest.mock import Mock
from uuid import uuid4
from datetime import datetime, timezone
import pytest
from app import email_worker as worker
from test_transactions import sample, funded


def queue(path):
    db = worker.open_queue(path, "user", "recipient", "start")
    worker.enqueue(db, [("1", "salary_received"), ("1", "salary_received"), ("2", "unknown")])
    return db


def test_restart_and_duplicate(tmp_path):
    path = tmp_path / "jobs.db"
    db = queue(path)
    other = queue(path)
    def check_claim(kind):
        assert worker.process_one(other, Mock(), 1) is None
    send = Mock(side_effect=check_claim)
    assert worker.process_one(db, send, 0) == "accepted"
    other.close()
    db.close()
    assert worker.process_one(queue(path), send, 100) is None
    send.assert_called_once_with("salary_received")
    with pytest.raises(ValueError):
        worker.open_queue(path, "different", "recipient", "start")


def test_backoff():
    db = queue(":memory:")
    send = Mock(side_effect=smtplib.SMTPDataError(451, b"retry"))
    results = [worker.process_one(db, send, t) for t in (0,59,60,180,420,1000)]
    assert results == ["queued", None, "queued", "queued", "failed", None]


@pytest.mark.parametrize("error,state", [
    (smtplib.SMTPAuthenticationError(535, b"invalid"), "failed"),
    (smtplib.SMTPRecipientsRefused({"test": (550, b"refused")}), "failed"),
    (smtplib.SMTPServerDisconnected(), "review"),
    (TimeoutError(), "review"),
])
def test_no_unsafe_retries(error, state):
    db = queue(":memory:")
    send = Mock(side_effect=error)
    assert worker.process_one(db, send, 0) == state
    assert worker.process_one(db, send, 1000) is None


def test_read_only_source(funded, monkeypatch):
    from app.core import database
    from sqlalchemy.orm import sessionmaker
    _, uid, engine = funded
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=engine))
    start = datetime(2000,1,1,tzinfo=timezone.utc)
    assert worker.notifications(uuid4(), start) == []
    assert worker.notifications(uid, datetime(2100,1,1,tzinfo=timezone.utc)) == []
    row, = worker.notifications(uid, start)
    assert row.kind == "split_pending"


def test_quit_after_acceptance(monkeypatch):
    from app.providers import zeptomail
    for key, value in {"TEST": "enabled", "FROM": "demo@talentnation.ai",
                       "TEST_TO": "tester@example.org", "PASSWORD": "fixture", "PORT": "587"}.items():
        monkeypatch.setenv("PAYSPLIT_SMTP_" + key, value)
    from unittest.mock import MagicMock
    connection = MagicMock()
    connection.__exit__.side_effect = smtplib.SMTPResponseException(421, b"closed")
    monkeypatch.setattr(smtplib, "SMTP", Mock(return_value=connection))
    assert worker.process_one(queue(":memory:"), zeptomail.send_test, 0) == "accepted"
    connection.__enter__.return_value.send_message.assert_called_once()
