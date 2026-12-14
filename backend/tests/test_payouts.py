from dataclasses import replace
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy.orm import sessionmaker

from app.models import (Beneficiary, LedgerAccount, Notification, Payout,
                        PayoutAttempt, SplitAllocation)
from app.services.ledger import balance
from app.services.payouts import Result, process
from test_transactions import sample, funded


@pytest.fixture
def job(funded):
    client, uid, engine = funded
    sessions = sessionmaker(bind=engine, autoflush=False)
    with sessions() as db:
        payout = db.query(Payout).one()
        key = payout.allocation_id
        assert db.get(SplitAllocation, key).status == "pending"
        assert payout.state == "queued"
    return sessions, key, uid, client


def balances(sessions, uid):
    with sessions() as db:
        return {a.kind: balance(db, uid, a.id) for a in db.query(LedgerAccount)}


@pytest.mark.parametrize("state", ["completed", "failed", "reversed"])
def test_terminal(job, state):
    sessions, key, uid, client = job
    provider = Mock()
    provider.submit.side_effect = lambda i: Result(i, state)
    assert balances(sessions, uid)["pending"] == 250
    for _ in range(2):
        assert process(sessions, key, provider) == state
    assert provider.submit.call_count == 1
    amounts = balances(sessions, uid)
    assert sum(amounts.values()) == 0 and amounts["pending"] == 0
    assert amounts["salary"] == (350 if state == "completed" else 600)
    assert amounts["wallet"] == 400
    assert client.get(f"/transactions/{key}").json()["status"] == state
    assert len(client.get("/transactions?kind=transfer_refund").json()) == int(state != "completed")
    assert client.get("/transactions/statement.pdf?start=2000-01-01&end=2100-12-31").content.startswith(b"%PDF")
    with sessions() as db:
        assert db.query(Notification).filter_by(event_id=key).count() == 1


def test_uncertain(job):
    sessions, key, uid, _ = job
    provider = Mock()
    provider.submit.side_effect = TimeoutError()
    assert process(sessions, key, provider) == "reconcile"
    instruction = provider.submit.call_args.args[0]
    provider.lookup.side_effect = [None, Result(replace(instruction, amount_kobo=1), "completed"),
                                   Result(instruction, "pending"), Result(instruction, "completed")]
    for _ in range(3):
        assert process(sessions, key, provider) == "reconcile"
        assert balances(sessions, uid)["pending"] == 250
    assert process(sessions, key, provider) == "completed"
    assert provider.submit.call_count == 1
    provider.lookup.assert_called_with(instruction.reference)
    with sessions() as db:
        assert db.query(PayoutAttempt).count() == 5


def test_reversal(job):
    sessions, key, uid, _ = job
    provider = Mock()
    provider.submit.side_effect = lambda i: Result(i, "completed")
    assert process(sessions, key, provider) == "completed"
    provider.lookup.return_value = Result(provider.submit.call_args.args[0], "reversed")
    for _ in range(2):
        assert process(sessions, key, provider, check_completed=True) == "reversed"
    assert balances(sessions, uid)["salary"] == 600
    assert provider.lookup.call_count == 1


def test_retry_limit(job):
    sessions, key, uid, _ = job
    provider = Mock()
    provider.submit.side_effect = lambda i: Result(i, "declined_retryable")
    assert [process(sessions, key, provider) for _ in range(4)] == ["retry", "retry", "failed", "failed"]
    assert len({call.args[0].reference for call in provider.submit.call_args_list}) == 1
    assert provider.submit.call_count == 3
    assert balances(sessions, uid)["pending"] == 0
    assert balances(sessions, uid)["salary"] == 600


def test_unverified(job):
    sessions, key, uid, _ = job
    with sessions.begin() as db:
        db.query(Beneficiary).one().is_verified = False
    provider = Mock()
    assert process(sessions, key, provider) == "blocked"
    provider.submit.assert_not_called()


def test_interrupted(job):
    sessions, key, uid, _ = job
    provider = Mock()
    provider.submit.side_effect = RuntimeError("interrupted")
    with pytest.raises(RuntimeError):
        process(sessions, key, provider)
    assert process(sessions, key, provider) == "busy"
    with sessions.begin() as db:
        db.query(PayoutAttempt).one().created_at = datetime.now(timezone.utc) - timedelta(minutes=6)
    provider.lookup.return_value = None
    assert process(sessions, key, provider) == "reconcile"
    assert provider.submit.call_count == provider.lookup.call_count == 1
    assert balances(sessions, uid)["pending"] == 250
