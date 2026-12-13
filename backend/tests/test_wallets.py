from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.wallets import router, confirmed_user
from app.core.database import Base, get_db
from app.models import Profile, Wallet, LedgerAccount

details = dict(first_name="Ada", last_name="Demo", phone_number="+2348000000000", country="NG")


@pytest.fixture
def sample():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    uid = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=uid, email="demo@example.org", is_active=True))
        db.commit()

    def sessions():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = sessions
    with TestClient(app) as client:
        assert client.get("/wallets").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


goal = {"name": "Rainy day", "category": "Emergency", "target_amount_kobo": 10000}


def test_manage(sample):
    c, uid, engine = sample
    created = c.post("/wallets", json=goal)
    assert created.status_code == 201
    w = created.json()
    assert w["balance_kobo"] == 0 and w["category"] == "Emergency"
    assert c.get("/wallets").json() == [w]
    assert c.post("/wallets", json={**goal, "name": " rainy DAY "}).status_code == 409
    path = "/wallets/" + w["id"]
    assert c.put(path, json={"name": "Rent", "category": "Rent"}).status_code == 200
    changed = c.get(path).json()
    assert changed["category"] == "Rent" and changed["progress_percent"] is None


@pytest.mark.parametrize("bad", [{"name": " "}, {"target_amount_kobo": -1}, {"target_amount_kobo": 1.2},
                                 {"balance_kobo": 123}, {"category": "Unknown"}])
def test_invalid(sample, bad):
    assert sample[0].post("/wallets", json={**goal, **bad}).status_code == 422


def test_private(sample):
    c, uid, engine = sample
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.flush()
        w = Wallet(user_id=other, name="Main", currency="NGN", is_active=True)
        db.add(w)
        db.flush()
        path = f"/wallets/{w.id}"
        db.commit()
    assert c.get("/wallets").json() == []
    assert c.get(path).status_code == c.get(path + "/activity").status_code == 404
    assert c.put(path, json=goal).status_code == 404


def test_balance(sample):
    from app.services.ledger import post
    from uuid import UUID
    c, uid, engine = sample
    wid = c.post("/wallets", json=goal).json()["id"]
    with Session(engine) as db:
        clearing = LedgerAccount(user_id=uid, kind="clearing")
        salary = LedgerAccount(user_id=uid, kind="salary")
        wallet = LedgerAccount(user_id=uid, kind="wallet", wallet_id=UUID(wid))
        db.add_all([clearing, salary, wallet])
        db.flush()
        post(db, uid, clearing.id, salary.id, 8000, "deposit")
        post(db, uid, salary.id, wallet.id, 6000, "transfer")
        post(db, uid, wallet.id, salary.id, 1000, "return")
        db.commit()
    path = "/wallets/" + wid
    w = c.get(path).json()
    assert w["balance_kobo"] == 5000 and w["progress_percent"] == 50
    assert w["allocated_kobo"] == 6000 and w["returned_to_salary_kobo"] == 1000
    assert sorted(x["direction"] for x in c.get(path + "/activity").json()) == ["credit", "debit"]
