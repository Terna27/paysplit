from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api import salary_account as api
from app.api.salary_account import router, confirmed_user
from app.models import SalaryAccount
from app.core.database import Base, get_db
from app.models import Profile, KYCVerification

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
        assert client.get("/salary-account").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


def approve(engine, uid, live=True):
    with Session(engine) as db:
        db.add(KYCVerification(user_id=uid, provider="dojah", verification_type="bvn",
                               status="approved", liveness_verified=live))
        db.commit()


def insert(engine, uid, status="active"):
    with Session(engine) as db:
        db.add(SalaryAccount(user_id=uid, provider="hepaid", provider_reference="private",
                             account_number="0000000000", currency="NGN", status=status))
        db.commit()


@pytest.mark.parametrize("method", ["get", "post"])
def test_requires_liveness(sample, method, monkeypatch):
    c, uid, engine = sample
    approve(engine, uid, False)
    monkeypatch.setattr(api, "provision", lambda *args: pytest.fail("Unexpected call"))
    assert getattr(c, method)("/salary-account").status_code == 403


def test_owner_only(sample):
    c, uid, engine = sample
    approve(engine, uid)
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="second@example.org", is_active=True))
        db.commit()
    insert(engine, other)
    result = c.get("/salary-account", params={"user_id": str(other)})
    assert result.json()["status"] == "not_created"
    assert result.json()["account_number"] is None


def test_create_once(sample, monkeypatch):
    monkeypatch.setattr("app.core.config.settings.KORA_PRIMARY_ENABLED", False)
    c, uid, engine = sample
    approve(engine, uid)
    calls = []
    def fake(owner, kind, number):
        calls.append(owner)
        insert(engine, owner)
    monkeypatch.setattr(api, "provision", fake)
    for method in (c.post, c.post, c.get):
        result = method("/salary-account")
        assert result.headers["cache-control"] == "no-store"
        assert result.json()["account_number"] == "0000000000"
        assert "provider_reference" not in result.json()
    assert calls == [uid]


def test_pending_hides_details(sample):
    c, uid, engine = sample
    approve(engine, uid)
    insert(engine, uid, "pending")
    result = c.get("/salary-account").json()
    assert result["status"] == "pending" and result["account_number"] is None
