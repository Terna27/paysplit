from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.rules import router
from app.api.auth import confirmed_user
from app.models import KYCVerification, SalaryAccount, Beneficiary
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
        db.add(Profile(id=uid, email="demo@example.org", is_active=True, **details))
        db.commit()

    def sessions():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = sessions
    with TestClient(app) as client:
        assert client.get("/split-rules").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


@pytest.fixture
def ready(sample):
    c, uid, engine = sample
    with Session(engine) as db:
        w = Wallet(user_id=uid, name="Emergency", currency="NGN", is_active=True)
        db.add(w)
        db.flush()
        body = dict(name="Save", wallet_id=str(w.id), priority=1, basis_points=2000)
        db.commit()
    return c, uid, engine, body


def approve(uid, engine):
    with Session(engine) as db:
        db.add(KYCVerification(user_id=uid, provider="dojah", status="approved",
                               verification_type="nin", liveness_verified=True))
        db.add(SalaryAccount(user_id=uid, provider="hepaid", status="active", currency="NGN"))
        db.commit()


base = "/split-rules"


def test_review(ready):
    c, uid, engine, body = ready
    result = c.post(base, json=body)
    assert result.status_code == 201 and not result.json()["active"]
    rid = result.json()["id"]
    path = base + "/" + rid
    assert c.post(base, json=body).status_code == 409
    assert c.post(path + "/activate", json=body).status_code == 409
    plan = c.post(base + "/preview", json=dict(salary_kobo=100000, include_inactive_rule_id=rid))
    assert plan.json()["remaining_kobo"] == 80000
    assert c.post(base + "/preview", json=dict(salary_kobo=100000)).json()["allocations"] == []
    approve(uid, engine)
    assert c.post(path + "/activate", json={**body, "priority": 3}).status_code == 409
    assert c.post(path + "/activate", json=body).json()["active"]
    assert c.delete(path).status_code == 409
    assert not c.put(path, json={**body, "priority": 4}).json()["active"]
    assert c.get(path).json()["priority"] == 4
    assert not c.post(path + "/pause").json()["active"]
    assert c.delete(path).status_code == 204
    assert c.get(base).json() == []


@pytest.mark.parametrize("change", [{"priority": 11}, {"fixed_kobo": 100}, {"basis_points": 10001},
                                     {"active": True}, {"beneficiary_id": str(uuid4())}])
def test_invalid(ready, change):
    c, _, _, body = ready
    assert c.post(base, json={**body, **change}).status_code == 422


def test_private(ready):
    c, uid, engine, body = ready
    rid = c.post(base, json=body).json()["id"]
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.commit()
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    assert c.get(base).json() == []
    assert c.post(base, json=body).status_code == 404
    assert c.get(base + "/" + rid).status_code == 404
    assert c.delete(base + "/" + rid).status_code == 404


def test_unverified(ready):
    c, uid, engine, _ = ready
    approve(uid, engine)
    with Session(engine) as db:
        b = Beneficiary(user_id=uid, account_name="Demo", account_number="0000000000",
                        bank_name="Demo", bank_code="000", is_active=True, is_verified=False)
        db.add(b)
        db.flush()
        body = dict(name="Rent", beneficiary_id=str(b.id), priority=2, fixed_kobo=5000)
        db.commit()
    rid = c.post(base, json=body).json()["id"]
    assert c.post(f"{base}/{rid}/activate", json=body).status_code == 409
