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
def funding_engine():
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def peers(monkeypatch, funding_engine):
    engine = funding_engine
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


@pytest.mark.parametrize("provider", ["kora_sandbox", "hepaid"])
def test_salary_funding(peers, funding_engine, provider, monkeypatch):
    from app.services.ledger import post, balance
    from app.api.transactions import listing
    from sqlalchemy import select

    c, current, a, b, x, y = peers
    assert c.post("setup", json=dict(wallet_id=str(x), tag="peter",
                  password="test-password", pin="051384")).is_success
    payload = dict(tag="@peter", amount_kobo=1001)
    assert c.post("fund/preview", json=payload).status_code == 409
    with Session(funding_engine) as db, db.begin():
        salary = api.LedgerAccount(user_id=a, kind="salary")
        db.add_all([salary, api.SalaryAccount(user_id=a, provider=provider,
                    account_number="0000000000", status="active")])
        db.flush()
        source = salary.id
        clearing = db.scalar(select(api.LedgerAccount.id).where(
            api.LedgerAccount.user_id == a, api.LedgerAccount.kind == "clearing"))
        post(db, a, clearing, source, 1001, "fixture-deposit")
    if provider == "hepaid":
        from app.core.config import settings
        for name, value in dict(PRIMARY_ENABLED=True, SANDBOX_ENABLED=True,
                                SECRET_KEY="sk_test_demo", ACCOUNT_REFERENCE="demo",
                                DEMO_USER_ID=str(b)).items():
            monkeypatch.setattr(settings, "KORA_"+name, value)
        assert c.post("fund/preview", json=payload).status_code == 409
        monkeypatch.setattr(settings, "KORA_DEMO_USER_ID", str(a))
        monkeypatch.setattr(settings, "KORA_PRIMARY_ENABLED", False)
        assert c.post("fund/preview", json=payload).status_code == 409
        monkeypatch.setattr(settings, "KORA_PRIMARY_ENABLED", True)
    for amount in (0, True, 1.5, 1002):
        assert c.post("fund/preview", json=dict(payload, amount_kobo=amount)).status_code >= 400
    review = c.post("fund/preview", json=payload).json()
    assert review.pop("available_kobo") == 1001
    body = dict(**review, confirmed=True, pin="051384")
    path = "fund/status/"+review["request_id"]
    for change in (dict(amount_kobo=1), dict(confirmed=False), dict(tag="@john")):
        assert c.post("fund", json=dict(body, **change)).status_code == 409
    assert c.post("fund", json=dict(body, pin="999999")).status_code == 403
    assert c.get(path).json()["status"] == "unconfirmed"
    result = c.post("fund", json=body).json()
    assert result["status"] == "completed"
    assert result == c.post("fund", json=body).json() == c.get(path).json()
    assert c.get("state").json()["wallets"][0]["kobo"] == 2001
    with Session(funding_engine) as db:
        assert balance(db, a, source) == 0
        rows = listing(kind="wallet_funding", wallet_id=x, uid=a, db=db, limit=10, offset=0, search="")
        assert len(rows) == 1 and rows[0]["destination_label"] == "Main"
    current[0] = b
    assert c.get(path).json()["status"] == "unconfirmed"
