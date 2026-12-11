from uuid import uuid4
from datetime import datetime, timezone
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.core.database import Base
from app.models import (Beneficiary, KYCVerification, LedgerAccount, LedgerEntry, Profile,
                        SalaryAccount, SplitAllocation, SplitExecution, SplitRule, Wallet)
from app.services.execution import execute_split
from app.services.ledger import balance
from app.services.salary import record_confirmed_salary


@pytest.fixture
def setup():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        owner = uuid4()
        db.add(Profile(id=owner, email="demo@example.org", is_active=True))
        db.flush()
        wallet = Wallet(user_id=owner, name="Rent", is_active=True, currency="NGN")
        beneficiary = Beneficiary(user_id=owner, account_name="Demo", account_number="0000000000",
                                  bank_name="Test", bank_code="000", is_active=True, is_verified=True)
        db.add_all([wallet, beneficiary, SalaryAccount(user_id=owner, currency="NGN", status="active",
                    provider="test", provider_reference="acct")])
        db.flush()
        db.add_all([SplitRule(wallet_id=wallet.id, name="Rent", priority=1, fixed_kobo=400),
                    SplitRule(beneficiary_id=beneficiary.id, name="Family", priority=2, basis_points=2500)])
        payment = record_confirmed_salary(db, provider="test", collection_reference="acct",
                                          payment_reference="deposit", amount_kobo=1000, currency="NGN")
        db.commit()
        yield db, owner, payment.id
    engine.dispose()


def approve(db, owner):
    db.add(KYCVerification(user_id=owner, provider="test", verification_type="nin",
                           status="approved", liveness_verified=True, created_at=datetime.now(timezone.utc)))
    db.flush()


def test_manual_replay_of_auto(setup):
    db, owner, payment = setup
    approve(db, owner)
    run = execute_split(db, owner=owner, payment_id=payment, trigger="automatic")
    run_id = run.id
    db.commit()
    replay = execute_split(db, owner=owner, payment_id=payment, trigger="manual")
    assert replay.id == run_id and replay.trigger == "automatic"
    assert replay.remaining_kobo == 350
    amounts = {line.status: line.allocated_kobo for line in db.scalars(select(SplitAllocation))}
    assert amounts == {"completed": 400, "pending": 250}
    balances = {a.kind: balance(db, owner, a.id) for a in db.scalars(select(LedgerAccount))}
    assert balances == {"clearing": -1000, "salary": 350, "wallet": 400, "pending": 250}
    assert db.query(LedgerEntry).count() == 3


def test_unverified_user(setup):
    db, owner, payment = setup
    with pytest.raises(ValueError, match="verified"):
        execute_split(db, owner=owner, payment_id=payment, trigger="automatic")
    assert db.query(SplitExecution).count() == 0
    assert db.query(LedgerEntry).count() == 1


def test_split_rollback(setup):
    db, owner, payment = setup
    approve(db, owner)
    execute_split(db, owner=owner, payment_id=payment, trigger="manual")
    db.rollback()
    assert db.query(SplitExecution).count() == db.query(SplitAllocation).count() == 0
    assert db.query(LedgerEntry).count() == 1
