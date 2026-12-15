from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import (KYCVerification, LedgerAccount, LedgerEntry, Notification, Profile,
                        SalaryPayment, SplitExecution, Wallet)
from app.services import personal_money as money
from app.services.ledger import balance


@pytest.fixture
def pair():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def setup(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.isolation_level = None

    @event.listens_for(engine, "begin")
    def begin(conn):
        conn.exec_driver_sql("BEGIN")

    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        def add_user():
            uid = uuid4()
            db.add(Profile(id=uid, email=f"{uid}@example.test"))
            db.flush()
            w = Wallet(user_id=uid, name="Everyday", currency="NGN")
            db.add_all([w, KYCVerification(user_id=uid, provider="test",
                        verification_type="identity", status="approved", liveness_verified=True)])
            db.flush()
            return uid, w.id
        a, x = add_user()
        b, y = add_user()
        funding = dict(user=a, wallet=x, event=uuid4(), amount_kobo=30_000_000)
        money.sandbox_credit(db, **funding)
        yield db, funding, dict(sender=a, source=x, recipient=b, destination=y,
                                request=uuid4(), amount_kobo=5_000_000)
    engine.dispose()


def funds(db, uid, wid):
    aid = db.scalar(select(LedgerAccount.id).where(LedgerAccount.wallet_id == wid))
    return balance(db, uid, aid) if aid else 0


def test_personal_payday_isolation(pair):
    db, funding, p = pair
    money.sandbox_credit(db, **funding)
    with pytest.raises(ValueError):
        money.sandbox_credit(db, **dict(funding, amount_kobo=200))
    sent = money.transfer(db, **p)
    assert sent == money.transfer(db, **p)
    assert db.query(LedgerEntry).count() == 3
    assert funds(db, p["sender"], p["source"]) == 25_000_000
    assert funds(db, p["recipient"], p["destination"]) == 5_000_000
    assert db.query(SalaryPayment).count() == db.query(SplitExecution).count() == 0
    assert {(n.user_id, n.kind) for n in db.query(Notification)} == {
        (p["sender"], "peer_sent"), (p["recipient"], "peer_received")}
    assert db.query(Notification).count() == 2
    print("NGN 300,000 funded | 50,000 sent | 250,000 remaining | 0 salary splits")


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "500", 2**63, 30_000_001])
def test_invalid_transfer(pair, bad):
    db, _, p = pair
    with pytest.raises(ValueError):
        money.transfer(db, **dict(p, amount_kobo=bad))
    assert db.query(LedgerEntry).count() == 1


def test_conflicting_retry(pair):
    db, _, p = pair
    money.transfer(db, **p)
    second = Wallet(user_id=p["recipient"], name="Other")
    db.add(second)
    db.flush()
    for change in (dict(amount_kobo=1), dict(destination=second.id)):
        with pytest.raises(ValueError):
            money.transfer(db, **dict(p, **change))
    assert db.query(LedgerEntry).count() == 3


def test_restrictions(pair):
    db, _, p = pair
    for change in (dict(recipient=p["sender"]), dict(destination=p["source"]),
                   dict(source=p["destination"]), dict(request=None)):
        with pytest.raises(ValueError):
            money.transfer(db, **dict(p, **change))
    db.query(KYCVerification).filter_by(user_id=p["recipient"]).update({"liveness_verified": False})
    with pytest.raises(ValueError, match="Verification"):
        money.transfer(db, **p)
    db.query(KYCVerification).update({"liveness_verified": True})
    db.query(Profile).filter_by(id=p["sender"]).update({"is_active": False})
    with pytest.raises(ValueError, match="unavailable"):
        money.transfer(db, **p)
    assert db.query(LedgerEntry).count() == 1


def test_second_post_failure_rolls_back_debit(pair, monkeypatch):
    db, _, p = pair
    original = money.post

    def interrupt(*args):
        if args[-1].endswith(":in"):
            raise RuntimeError("simulated interruption")
        return original(*args)

    monkeypatch.setattr(money, "post", interrupt)
    with pytest.raises(RuntimeError, match="interruption"):
        money.transfer(db, **p)
    assert funds(db, p["sender"], p["source"]) == 30_000_000
    assert db.query(LedgerEntry).count() == 1
    assert db.query(Notification).count() == 0


def test_reverse_transfer_and_exact_kobo(pair):
    db, _, p = pair
    money.transfer(db, **p)
    money.transfer(db, sender=p["recipient"], recipient=p["sender"],
                   source=p["destination"], destination=p["source"],
                   amount_kobo=1, request=uuid4())
    assert funds(db, p["sender"], p["source"]) == 25_000_001
    assert funds(db, p["recipient"], p["destination"]) == 4_999_999
    assert db.query(Notification).filter(Notification.message.contains("0.01")).count() == 2


def test_outer_rollback(pair):
    db, _, p = pair
    transaction = db.begin_nested()
    money.transfer(db, **p)
    transaction.rollback()
    assert db.query(Notification).count() == 0
    assert db.query(LedgerEntry).count() == 1
