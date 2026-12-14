from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.dashboard import router, next_date, activity
from app.api.auth import confirmed_user
from datetime import date, datetime, timezone
from app.models import KYCVerification, Wallet, Beneficiary, SplitRule
from app.services.execution import execute_split
from app.services.salary import record_confirmed_salary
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
        assert client.get("/dashboard").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


def test_empty(sample):
    c, _, _ = sample
    response = c.get("/dashboard")
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert "complete_kyc" in data["prompts"]
    assert data["recent_transactions"] == data["recent_splits"] == []
    assert data["salary_balance_kobo"] == data["total_wallet_balance_kobo"] == 0
    assert data["next_expected_salary_date"] is None


@pytest.mark.parametrize("bad", [0, 32, True, "5"])
def test_invalid_day(sample, bad):
    assert sample[0].put("/settings/payday", json={"day": bad}).status_code == 422


def test_month_end():
    assert next_date(31, date(2028, 2, 1)) == date(2028, 2, 29)
    assert next_date(31, date(2027, 2, 28)) == date(2027, 2, 28)
    assert next_date(2, date(2026, 12, 3)) == date(2027, 1, 2)


def test_clear(sample):
    c, _, _ = sample
    assert c.put("/settings/payday", json={"day": 21}).status_code == 200
    assert c.get("/dashboard").json()["expected_salary_day"] == 21
    assert c.put("/settings/payday", json={"day": None}).status_code == 200
    assert c.get("/dashboard").json()["expected_salary_day"] is None


@pytest.fixture
def funded(sample):
    c, uid, engine = sample
    with Session(engine) as db:
        w = Wallet(user_id=uid, name="Rent")
        b = Beneficiary(user_id=uid, account_name="Demo", account_number="0000000000",
                        bank_name="Test", bank_code="000", is_verified=True)
        db.add_all([w, b, SalaryAccount(user_id=uid, provider="hepaid", provider_reference="test",
                    account_number="0123456789", status="active"),
                    KYCVerification(user_id=uid, provider="test", verification_type="nin",
                                    status="approved", liveness_verified=True)])
        db.flush()
        db.add_all([SplitRule(wallet_id=w.id, name="Rent", priority=1, fixed_kobo=400),
                    SplitRule(beneficiary_id=b.id, name="Family", priority=2, basis_points=2500)])
        pay = record_confirmed_salary(db, provider="hepaid", collection_reference="test",
                                      payment_reference="demo", amount_kobo=1000, currency="NGN")
        execute_split(db, owner=uid, payment_id=pay.id, trigger="automatic")
        db.commit()
    return sample


def test_balances(funded):
    c, _, _ = funded
    c.put("/settings/payday", json={"day": 31})
    result = c.get("/dashboard")
    assert "0123456789" not in result.text
    d = result.json()
    assert d["salary_account"]["account_number"] == "******6789"
    assert d["month_to_date"]["salary_received_kobo"] == 1000
    assert d["month_to_date"]["completed_allocations_kobo"] == 400
    assert d["month_to_date"]["pending_allocations_kobo"] == 250
    assert d["salary_balance_kobo"] == 350
    assert d["total_wallet_balance_kobo"] == 400
    assert d["next_expected_split_date"] == d["next_expected_salary_date"] is not None
    assert d["active_rule_count"] == 2
    assert len(d["recent_transactions"]) == 3
    assert d["recent_splits"][0]["status"] == "pending"


def test_owner(funded):
    c, _, engine = funded
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.commit()
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    data = c.get("/dashboard").json()
    assert data["month_to_date"]["salary_received_kobo"] == 0
    assert data["recent_transactions"] == data["recent_splits"] == data["wallets"] == []
    assert data["active_rule_count"] == data["salary_balance_kobo"] == 0


def test_period_boundary(funded):
    _, _, engine = funded
    with Session(engine) as db:
        pay = db.query(SalaryPayment).one()
        # Lagos midnight on March 1 is February 28 at 23:00 UTC.
        start = datetime(2027, 2, 28, 23, tzinfo=timezone.utc)
        end = datetime(2027, 3, 1, 1, tzinfo=timezone.utc)
        pay.recorded_at = start.replace(hour=22, minute=59)
        db.flush()
        assert activity(db, pay.salary_account_id, start, end)[0]["salary_received_kobo"] == 0
        pay.recorded_at = start
        db.flush()
        assert activity(db, pay.salary_account_id, start, end)[0]["salary_received_kobo"] == 1000
