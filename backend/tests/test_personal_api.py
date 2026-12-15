from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api import personal as api
from app.core.database import Base
from app.models import Profile, Wallet, KYCVerification
from app.services.personal_money import sandbox_credit


@pytest.fixture
def peers(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    a, b, x, y = [uuid4() for _ in range(4)]
    with Session(engine) as db, db.begin():
        for uid, wid, name in [(a, x, "Peter"), (b, y, "John")]:
            db.add(Profile(id=uid, email=name+"@example.test", first_name=name, last_name="Test"))
            db.flush()
            db.add_all([Wallet(id=wid, user_id=uid, name="Main"), KYCVerification(
                user_id=uid, status="approved", liveness_verified=True,
                provider="test", verification_type="identity")])
            db.flush()
        sandbox_credit(db, user=a, wallet=x, event=uuid4(), amount_kobo=1000)
    app = FastAPI()
    app.include_router(api.router)
    current = [a]

    def sessions():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[api.get_db] = sessions
    app.dependency_overrides[api.auth.confirmed_user] = lambda: (current[0], "test@example.test")
    monkeypatch.setenv("PERSONAL_SANDBOX_USERS", f"{a},{b}")
    monkeypatch.setenv("PERSONAL_PIN_KEY", "af"*32)

    def call(path, payload=None, token=None):
        if path == "user":
            return dict(id=str(current[0]), email="demo@example.test", email_confirmed_at="today")
        return dict(access_token="demo")

    monkeypatch.setattr(api.auth, "call", call)
    with TestClient(app, base_url="https://testserver/wallets/personal/") as client:
        yield client, current, a, b, x, y
    engine.dispose()


def test_restricted(peers, monkeypatch):
    c, current, *_ = peers
    assert c.get("state").json()["wallets"][0]["kobo"] == 1000
    monkeypatch.delenv("PERSONAL_PIN_KEY")
    assert c.get("state").status_code == 404
    assert c.post("preview", json={"tag": "john", "amount_kobo": 1}).status_code == 404


def test_redaction(peers):
    c = peers[0]
    r = c.post("setup", json={"pin": "hidden-value", "password": "sensitive-input"})
    assert r.status_code == 422 and "hidden-value" not in r.text and "sensitive-input" not in r.text


def test_signed_send(peers, monkeypatch):
    c, current, a, b, x, y = peers
    for uid, wid, name in [(b, y, "john"), (a, x, "peter")]:
        current[0] = uid
        result = c.post("setup", json=dict(wallet_id=str(wid), tag=name,
                        password="test-password", pin="051384"))
        assert result.json() == {"tag": "@"+name}
    p = c.post("preview", json=dict(tag="@john", amount_kobo=150)).json()
    assert p.pop("name") == "John T."
    path = "status/"+p["request_id"]
    body = dict(**p, confirmed=True, pin="051384")
    for change in (dict(amount_kobo=151), dict(confirmed=False), dict(request_id=str(uuid4()))):
        assert c.post("send", json=dict(body, **change)).status_code == 409
    assert c.post("send", json=dict(body, pin="999999")).status_code == 403
    assert c.get(path).json()["status"] == "unconfirmed"
    r = c.post("send", json=body)
    assert r.status_code == 200
    assert r.json() == c.post("send", json=body).json() == c.get(path).json()
    assert c.get("state").json()["wallets"][0]["kobo"] == 850
    current[0] = b
    assert c.get(path).json()["status"] == "unconfirmed"
    assert c.get("state").json()["wallets"][0]["kobo"] == 150
