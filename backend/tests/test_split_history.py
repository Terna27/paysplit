from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.split_history import router
from app.api.auth import confirmed_user
from app.models import SplitExecution, SplitAllocation
from app.core.database import Base, get_db
from app.models import Profile, SalaryAccount, SalaryPayment

details = dict(first_name="Ada", last_name="Demo", phone_number="+2348000000000", country="NG")


@pytest.fixture
def sample():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    uid = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=uid, email="demo@example.org", is_active=True, **details))
        db.commit()

    def sessions():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = sessions
    with TestClient(app) as client:
        assert client.get("/split-history").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


@pytest.fixture
def recorded(sample):
    c, uid, engine = sample
    with Session(engine) as db:
        account = SalaryAccount(user_id=uid, provider="test", status="active")
        db.add(account)
        db.flush()
        pay = SalaryPayment(salary_account_id=account.id, provider="test",
                            payment_reference="demo", amount_kobo=10000, ledger_entry_id=uuid4())
        db.add(pay)
        db.flush()
        run = SplitExecution(payment_id=pay.id, trigger="automatic", remaining_kobo=3000)
        db.add(run)
        db.flush()
        for i, (kind, state, amount, before) in enumerate([
            ("wallet", "completed", 5000, 10000), ("beneficiary", "pending", 2000, 5000),
            ("wallet", "skipped_insufficient_funds", 0, 3000)], 1):
            db.add(SplitAllocation(execution_id=run.id, destination=f"{kind}:{uuid4()}",
                   priority=i, rule_name=f"Original {i}", requested_kobo=amount or 9000,
                   allocated_kobo=amount, available_before_kobo=before, status=state))
        rid = run.id
        db.commit()
    return c, engine, "/split-history/" + str(rid)


def test_empty(sample):
    c = sample[0]
    assert c.get("/split-history").json() == []
    assert c.get("/split-history?limit=101").status_code == 422


def test_pending_is_not_paid(recorded):
    c, _, path = recorded
    result = c.get("/split-history")
    assert result.headers["cache-control"] == "no-store"
    row, = result.json()
    assert row["status"] == "pending" and row["wallet_credited_kobo"] == 5000
    assert row["beneficiary_pending_kobo"] == 2000 and row["beneficiary_transferred_kobo"] == 0
    assert row["remaining_kobo"] == 3000
    assert c.get("/split-history?offset=1").json() == []
    detail = c.get(path).json()
    items = detail.pop("allocations")
    assert detail == row
    assert [a["priority"] for a in items] == [1, 2, 3]
    assert items[0]["rule_name"] == "Original 1"
    assert items[1]["transfer_url"].endswith(items[1]["id"])
    assert items[2]["skip_reason"] == "insufficient_funds"


def test_private(recorded):
    c, engine, path = recorded
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.commit()
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    assert c.get("/split-history").json() == []
    assert c.get(path).status_code == 404


@pytest.mark.parametrize("state,status,paid", [
    ("completed", "partial", 2000), ("failed", "requires_review", 0),
    ("reversed", "requires_review", 0)])
def test_changed_transfer_status(recorded, state, status, paid):
    c, engine, path = recorded
    with Session(engine) as db:
        db.query(SplitAllocation).filter_by(status="pending").one().status = state
        db.commit()
    data = c.get(path).json()
    assert data["status"] == status
    assert data["beneficiary_transferred_kobo"] == paid
    assert data["beneficiary_pending_kobo"] == 0
