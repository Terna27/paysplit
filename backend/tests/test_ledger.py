from uuid import uuid4
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from app.models import LedgerAccount, LedgerEntry
from app.services.ledger import balance, post


@pytest.fixture
def accounts():
    engine = create_engine("sqlite://")
    @event.listens_for(engine, "connect")
    def enable_fks(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
    owner = uuid4()
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE profiles (id CHAR(32) PRIMARY KEY)")
        conn.exec_driver_sql("CREATE TABLE wallets (id CHAR(32) PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO profiles VALUES (?)", (owner.hex,))
        LedgerAccount.__table__.create(conn)
        LedgerEntry.__table__.create(conn)
    with Session(engine) as db:
        a, b = [LedgerAccount(user_id=owner, kind=k) for k in ("clearing", "salary")]
        db.add_all([a, b])
        db.flush()
        yield db, owner, a.id, b.id
    engine.dispose()


def test_balanced_replay(accounts):
    db, owner, clearing, salary = accounts
    args = (db, owner, clearing, salary, 60000000, "sandbox:deposit:1")
    assert post(*args).id == post(*args).id
    assert balance(db, owner, salary) == 60000000
    assert balance(db, owner, clearing) == -60000000
    assert db.query(LedgerEntry).count() == 1


def test_conflicting_retry(accounts):
    db, owner, a, b = accounts
    post(db, owner, a, b, 123, "demo:1")
    with pytest.raises(ValueError, match="different posting"):
        post(db, owner, a, b, 124, "demo:1")


def test_insufficient_funds(accounts):
    db, owner, a, b = accounts
    with pytest.raises(ValueError, match="Insufficient funds"):
        post(db, owner, b, a, 1, "demo:2")
    assert db.query(LedgerEntry).count() == 0


def test_invalid_account(accounts):
    db, owner, a, b = accounts
    with pytest.raises(ValueError, match="belong"):
        post(db, owner, a, uuid4(), 1, "demo:3")
