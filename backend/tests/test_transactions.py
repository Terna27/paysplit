from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.transactions import router
from app.api.auth import confirmed_user
from datetime import datetime, timezone
import csv
from io import StringIO
from app.models import SplitAllocation, HePaidReceipt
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
        assert client.get("/transactions").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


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
        db.add(HePaidReceipt(payment_id=pay.id, gross_kobo=1020, fee_kobo=20, outcome="split_recorded"))
        execute_split(db, owner=uid, payment_id=pay.id, trigger="automatic")
        db.commit()
    return sample


def test_empty(sample):
    c = sample[0]
    assert c.get("/transactions").json() == []
    assert c.get("/transactions?start=2026-02-02&end=2026-01-01").status_code == 422
    assert c.get("/transactions?limit=101").status_code == 422


def test_filters(funded):
    c = funded[0]
    res = c.get("/transactions")
    assert res.headers["cache-control"] == "no-store"
    assert len(res.json()) == 3 and "0123456789" not in res.text
    assert len(c.get("/transactions?offset=1&limit=1").json()) == 1
    for kind in ("beneficiary", "wallet"):
        row, = c.get("/transactions?kind=" + kind).json()
        key = row["destination"].split(":")[1]
        assert c.get(f"/transactions?{kind}_id={key}").json() == [row]
        assert c.get("/transactions?search=" + row["reference"]).json() == [row]
    assert c.get("/transactions?search=RENT").json()[0]["kind"] == "wallet"
    assert c.get("/transactions?search=DEMO").json()[0]["kind"] == "salary"
    assert c.get("/transactions?search=%25").json() == []


@pytest.mark.parametrize("kind", ["wallet", "salary"])
def test_pdf(funded, kind):
    c = funded[0]
    row, = c.get("/transactions?kind=" + kind).json()
    path = "/transactions/" + row["id"]
    assert c.get(path).json() == row
    pdf = c.get(path + "/receipt")
    assert pdf.content.startswith(b"%PDF") and pdf.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("state", ["failed", "pending", "retrying", "reversed"])
def test_no_receipt(funded, state):
    c, _, engine = funded
    with Session(engine) as db:
        db.query(SplitAllocation).filter_by(status="pending").one().status = state
        db.commit()
    row, = c.get("/transactions?status=" + state).json()
    assert not row["receipt_available"]
    assert c.get("/transactions/" + row["id"] + "/receipt").status_code == 409


def test_statement(funded):
    c, _, engine = funded
    with Session(engine) as db:
        db.query(SplitAllocation).filter_by(status="pending").one().rule_name = "=SUM(A1)"
        db.commit()
    result = c.get("/transactions/statement?start=2000-01-01&end=2100-12-31")
    assert result.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(StringIO(result.text)))
    assert len(rows) == 6 and "'=SUM(A1)" in result.text
    assert {r["kind"]: (r["amount_kobo"], r["fee_kobo"]) for r in rows
            if r["row_type"] == "subtotal"} == {
                "salary": ("1000", "20"), "wallet": ("400", "0"), "beneficiary": ("250", "0")}


def test_lagos_dates(funded):
    c, _, engine = funded
    with Session(engine) as db:
        db.query(SalaryPayment).one().recorded_at = datetime(2026, 1, 31, 23, tzinfo=timezone.utc)
        db.commit()
    assert c.get("/transactions?kind=salary&end=2026-01-31").json() == []
    assert len(c.get("/transactions?kind=salary&start=2026-02-01&end=2026-02-01").json()) == 1


def test_private(funded):
    c, _, engine = funded
    path = "/transactions/" + c.get("/transactions?kind=salary").json()[0]["id"]
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.commit()
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    assert c.get("/transactions").json() == []
    assert c.get(path).status_code == c.get(path + "/receipt").status_code == 404
    assert len(c.get("/transactions/statement?start=2000-01-01&end=2100-12-31").text.splitlines()) == 1


def test_payout_labels_and_completed_totals(funded):
    from app.api.beneficiaries import router as recipients
    c, _, engine = funded
    c.app.include_router(recipients)
    assert c.get("/transactions?kind=wallet").json()[0]["destination_label"] == "Rent"
    for state in ("pending", "completed", "reversed"):
        with Session(engine) as db:
            line = db.query(SplitAllocation).filter_by(rule_name="Family").one()
            line.status = state
            amount = line.allocated_kobo
            db.commit()
        b, = c.get("/beneficiaries").json()
        assert b["total_sent_kobo"] == (amount if state == "completed" else 0)
        row, = c.get("/transactions?kind=beneficiary").json()
        assert row["destination_label"] == "Demo"
        if state == "completed":
            pdf = c.get("/transactions/" + row["id"] + "/receipt")
            assert pdf.content.startswith(b"%PDF")
