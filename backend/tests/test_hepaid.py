import hashlib
import hmac
import json
import time
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.api.hepaid import book, router
from app.core.config import settings
from app.core.database import get_db
from app.models import HePaidReceipt, SalaryAccount, SalaryPayment, SplitExecution
from app.providers.hepaid import Deposit
from test_execution import setup, approve

SECRET = "whsec_fixture_only"


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: None
    monkeypatch.setattr(settings, "HEPAID_TEST_WEBHOOK_SECRET", SECRET)
    return TestClient(app)


def deliver(client, event, age=0, key=SECRET):
    raw = json.dumps(event).encode()
    t = str(int(time.time()) - age)
    signature = hmac.new(key.encode(), t.encode()+b"."+raw, hashlib.sha256).hexdigest()
    return client.post("/webhooks/hepaid", content=raw, headers={"HePaid-Signature": f"t={t},v1={signature}"})


def test_signed_ping(client):
    assert deliver(client, {"type":"ping","mode":"Test","id":"1"}).status_code == 200


@pytest.mark.parametrize("age,key", [(301, SECRET), (0, "wrong")])
def test_reject_signature(client, age, key):
    assert deliver(client, {}, age, key).status_code == 401


def test_reject_live(client):
    assert deliver(client, {"type":"ping","id":"1","mode":"Live"}).status_code == 400


def test_credit_event(client, monkeypatch):
    from app.api import hepaid
    def capture(db, deposit):
        assert deposit == Deposit("txn", "acct", 1000, 20)
        return {"result": "parsed"}
    monkeypatch.setattr(hepaid, "book", capture)
    event = {"type":"virtual_account.credited", "id":"evt", "mode":"Test",
             "data":{"transaction":{"mode":"Test","status":"Succeeded","source":"VirtualAccount",
             "currency":"NGN","virtualAccountId":"acct","reference":"txn","amount":1000,"fee":20},
             "virtualAccount":{"mode":"Test","currency":"NGN","id":"acct"}}}
    assert deliver(client, event).json() == {"result": "parsed"}
    event["data"]["virtualAccount"]["id"] = "different"
    assert deliver(client, event).status_code == 400


@pytest.mark.parametrize("verified", [False, True])
def test_book_replay(setup, verified):
    db, owner, _ = setup
    account = db.scalar(select(SalaryAccount))
    account.provider = "hepaid"
    if verified:
        approve(db, owner)
    db.commit()
    deposit = Deposit("hp-payment", "acct", 1000, 20)
    expected = "split_recorded" if verified else "requires_review"
    assert book(db, deposit)["result"] == expected
    # Reading the outcome after commit must not implicitly open a new transaction.
    assert book(db, deposit)["result"] == expected
    assert db.scalar(select(SalaryPayment.amount_kobo).where(SalaryPayment.provider=="hepaid")) == 980
    assert db.query(HePaidReceipt).count() == 1
    assert db.query(SplitExecution).count() == int(verified)
