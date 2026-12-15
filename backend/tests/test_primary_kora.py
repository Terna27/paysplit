import hmac
import json
from uuid import uuid4

import httpx
import pytest
from sqlalchemy.orm import Session

from app.api import dashboard, kora, operations
from app.core.config import settings
from app.models import Profile, Wallet, SalaryAccount, SalaryPayment, SplitRule
from app.services import kora_accounts as ka
from test_salary_account import sample, approve, insert


@pytest.fixture
def primary(sample, monkeypatch):
    c, uid, engine = sample
    for name, value in dict(PRIMARY_ENABLED=True, SANDBOX_ENABLED=True, SECRET_KEY="sk_test_demo",
                            ACCOUNT_REFERENCE="original-demo", DEMO_USER_ID=str(uuid4())).items():
        monkeypatch.setattr(settings, "KORA_"+name, value)
    ka.demo_info.cache_clear()
    for module in (dashboard, operations, kora):
        c.app.include_router(module.router)
    monkeypatch.setattr(settings, "ADMIN_USER_IDS", str(uid))
    with Session(engine) as db:
        db.get(Profile, uid).is_admin = True
        w = Wallet(name="Emergency", user_id=uid)
        db.add(w)
        db.flush()
        db.add(SplitRule(name="Save", priority=1, wallet_id=w.id, basis_points=2000))
        db.commit()
    return c, uid, engine


def bank(ref):
    return dict(account_number="0123450264", bank_name="Test Bank", account_reference=ref,
                account_name="Sandbox", currency="NGN", account_status="active")


def test_bound_demo(primary, monkeypatch):
    c, uid, engine = primary
    approve(engine, uid)
    insert(engine, uid)
    monkeypatch.setattr(settings, "KORA_DEMO_USER_ID", str(uid))
    monkeypatch.setattr(kora, "fetch", lambda path: bank("original-demo"))
    assert c.get("/salary-account").json()["account_number"] == "0123450264"
    assert c.get("/dashboard").json()["salary_account"]["account_number"] == "******0264"
    profile = c.get(f"/admin/users/{uid}").json()
    assert profile["checkout_provider"] == "kora"
    assert profile["profile"]["account"] == "******0264"
    with Session(engine) as db:
        a = db.query(SalaryAccount).one()
        assert a.provider == "hepaid" and a.provider_reference == "private"
    monkeypatch.setattr(settings, "KORA_PRIMARY_ENABLED", False)
    assert c.get("/salary-account").json()["account_number"] == "0000000000"


def test_new_account_and_deposit(primary, monkeypatch):
    c, uid, engine = primary
    calls = []
    def post(url, **kw):
        payload = kw["json"]
        calls.append(payload)
        assert kw["headers"]["Authorization"] == "Bearer sk_test_demo"
        if url == ka.BASE+"virtual-bank-account":
            assert payload["bank_code"] == "000" and "email" not in payload["customer"]
            return httpx.Response(200, json=dict(status=True, data=bank(payload["account_reference"])))
        assert url == ka.BASE+"virtual-bank-account/sandbox/credit"
        return httpx.Response(200, json=dict(status=True))
    monkeypatch.setattr(ka.httpx, "post", post)
    assert c.post("/salary-account").status_code == 403 and calls == []
    approve(engine, uid)
    for _ in range(2):
        assert c.post("/salary-account").json()["account_number"] == "0123450264"
    assert len(calls) == 1
    ref = calls[0]["account_reference"]
    path = f"/admin/users/{uid}/salary-"
    assert c.post(path+"review", json={"amount_kobo":100}).status_code == 422
    body = dict(amount_kobo=50000000)
    info = c.post(path+"review", json=body).json()
    assert info["provider"] == "kora"
    body.update(request_id=str(uuid4()), confirmed=True, review=info["review"])
    assert c.post(path+"checkout", json=body).status_code == 409
    body["provider"] = "kora"
    assert c.post(path+"checkout", json=dict(body, amount_kobo=10000)).status_code == 409
    assert c.post(path+"checkout", json=body).json()["status"] == "submitted"
    assert c.post(path+"checkout", json=body).status_code == 409
    assert len(calls) == 2 and calls[-1] == dict(currency="NGN", account_number="0123450264", amount=500000)
    with Session(engine) as db:
        assert db.query(SalaryPayment).count() == 0
    acct = bank(ref)
    charge = dict(reference="KPY-PAY-2", status="success", currency="NGN", amount="500000",
                  amount_paid="500000.00", virtual_bank_account=acct)
    monkeypatch.setattr(kora, "fetch", lambda path: charge)
    def send():
        data = dict(reference="KPY-PAY-2", status="success", currency="NGN", amount=500000,
                    virtual_bank_account_details={"virtual_bank_account": acct})
        raw = json.dumps(data, separators=(",", ":")).encode()
        return c.post("/webhooks/kora", json=dict(event="charge.success", data=data),
            headers={"x-korapay-signature": hmac.digest(b"sk_test_demo", raw, "sha256").hex()})
    acct["account_number"] = "0000000000"
    assert send().status_code == 409
    acct["account_number"] = "0123450264"
    assert send().json()["result"] == "split_recorded"
    assert send().json()["result"] == "duplicate"
    assert c.get("/dashboard").json()["total_wallet_balance_kobo"] == 10000000


def test_retry_same_reference(primary, monkeypatch):
    c, uid, engine = primary
    approve(engine, uid)
    refs = []
    def post(url, **kw):
        refs.append(kw["json"]["account_reference"])
        raise httpx.ReadTimeout("timeout")
    monkeypatch.setattr(ka.httpx, "post", post)
    monkeypatch.setattr(kora, "fetch", lambda path: bank("wrong"))
    assert c.post("/salary-account").status_code == 502
    assert c.get("/salary-account").json()["status"] == "pending"
    monkeypatch.setattr(kora, "fetch", lambda path: bank(refs[0]))
    assert c.post("/salary-account").json()["status"] == "active"
    assert len(refs) == 2 and refs[0] == refs[1]


def test_no_live_key(primary, monkeypatch):
    c, uid, engine = primary
    approve(engine, uid)
    monkeypatch.setattr(settings, "KORA_SECRET_KEY", "sk_live_fake")
    assert c.post("/salary-account").status_code == 503


def test_outage_keeps_ledger_visible(primary, monkeypatch):
    from fastapi import HTTPException
    c, uid, engine = primary
    approve(engine, uid)
    insert(engine, uid)
    monkeypatch.setattr(settings, "KORA_DEMO_USER_ID", str(uid))
    def offline(path):
        raise HTTPException(503, "Unavailable")
    monkeypatch.setattr(kora, "fetch", offline)
    view = c.get("/dashboard").json()
    assert view["salary_balance_kobo"] == 0
    assert view["salary_account"]["account_number"] is None
    assert c.get(f"/admin/users/{uid}").json()["profile"]["blocked_reason"]
    assert c.get("/salary-account").status_code == 503
