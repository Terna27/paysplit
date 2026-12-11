from uuid import uuid4
import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models import LedgerAccount, LedgerEntry, SalaryAccount, SalaryPayment, SplitRule
from app.services.ledger import balance
from app.services.salary import record_confirmed_salary


@pytest.fixture
def setup():
    engine = create_engine("sqlite://")
    @event.listens_for(engine, "connect")
    def foreign_keys(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
    owner = uuid4()
    with engine.begin() as conn:
        for name in ("profiles", "wallets", "beneficiaries"):
            conn.exec_driver_sql(f"CREATE TABLE {name} (id CHAR(32) PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO profiles VALUES (?)", (owner.hex,))
        for model in (SalaryAccount, LedgerAccount, LedgerEntry, SalaryPayment, SplitRule):
            model.__table__.create(conn)
    with Session(engine) as db:
        db.add(SalaryAccount(user_id=owner, provider="sandbox", provider_reference="collection-1",
                             status="active", currency="NGN"))
        db.commit()
        yield db, owner
    engine.dispose()


def deposit(db, **overrides):
    values = dict(provider="sandbox", collection_reference="collection-1",
                  payment_reference="salary-001", amount_kobo=60000000, currency="NGN")
    return record_confirmed_salary(db, **(values | overrides))


def test_replay_after_commit(setup):
    db, owner = setup
    original = deposit(db).id
    db.commit()
    assert deposit(db).id == original
    salary = db.scalar(select(LedgerAccount.id).where(LedgerAccount.kind == "salary"))
    assert balance(db, owner, salary) == 60000000
    assert db.query(LedgerEntry).count() == db.query(SalaryPayment).count() == 1


def test_conflicting_amount(setup):
    db, _ = setup
    deposit(db)
    with pytest.raises(ValueError, match="Conflicting"):
        deposit(db, amount_kobo=1)


def test_rollback(setup):
    db, _ = setup
    deposit(db)
    db.rollback()
    assert db.query(SalaryPayment).count() == db.query(LedgerEntry).count() == 0


@pytest.mark.parametrize("change", [{"currency":"USD"}, {"amount_kobo":0},
                                   {"collection_reference":"unknown"}])
def test_invalid_payment(setup, change):
    db, _ = setup
    with pytest.raises(ValueError):
        deposit(db, **change)
    assert db.query(LedgerEntry).count() == 0


def test_rule_needs_destination(setup):
    db, _ = setup
    db.add(SplitRule(name="Rent", priority=1, fixed_kobo=100))
    with pytest.raises(IntegrityError):
        db.flush()
