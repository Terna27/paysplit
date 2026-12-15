import hmac
import json
from sqlalchemy.orm import Session
from app.api import kora, dashboard
from app.core.config import settings
from app.models import Wallet, SalaryAccount, KYCVerification, SplitRule, SalaryPayment
from test_transactions import sample


def test_kora(sample, monkeypatch):
    client, uid, engine = sample
    client.app.include_router(kora.router)
    client.app.include_router(dashboard.router)
    acct = dict(account_reference="demo", account_number="1234567890")
    event = dict(reference="KPY-PAY-1", status="success", currency="NGN", amount=500000,
                 virtual_bank_account_details={"virtual_bank_account": acct})
    charge = dict(reference="KPY-PAY-1", status="success", currency="NGN", amount="500000.00",
                  amount_paid="500000.00", virtual_bank_account=acct.copy())

    def send(key=b"sk_test_fake"):
        raw = json.dumps(event, separators=(",", ":")).encode()
        return client.post("/webhooks/kora", json={"event": "charge.success", "data": event},
                           headers={"x-korapay-signature": hmac.digest(key, raw, "sha256").hex()})

    for name, val in dict(SECRET_KEY="sk_live_fake", DEMO_USER_ID=str(uid),
                          ACCOUNT_REFERENCE="demo", SANDBOX_ENABLED=True).items():
        monkeypatch.setattr(settings, "KORA_" + name, val)
    assert send().status_code == 503
    monkeypatch.setattr(settings, "KORA_SECRET_KEY", "sk_test_fake")
    assert send(b"wrong").status_code == 401
    def fetch(path):
        if path == "virtual-bank-account/demo":
            return dict(acct, bank_name="Test Bank", currency="NGN", account_status="active")
        assert path == "charges/KPY-PAY-1"
        return charge
    monkeypatch.setattr(kora, "fetch", fetch)
    acct["account_reference"] = "other"
    assert send().json()["result"] == "ignored"
    acct["account_reference"] = "demo"
    charge["status"] = "pending"
    assert send().status_code == 409
    charge["status"] = "success"
    event["amount"] = 100
    assert send().status_code == 409
    event["amount"] = 500000
    assert send().status_code == 409
    with Session(engine) as db:
        w = Wallet(user_id=uid, name="Emergency")
        r = Wallet(user_id=uid, name="Rent")
        db.add_all([w, r, SalaryAccount(user_id=uid, provider="hepaid", provider_reference="original",
            account_number="0123456789", status="active"), KYCVerification(user_id=uid, provider="test",
            verification_type="nin", status="approved", liveness_verified=True)])
        db.flush()
        db.add_all([SplitRule(wallet_id=w.id, name="Save", priority=1, basis_points=2000),
                    SplitRule(wallet_id=r.id, name="Rent", priority=2, fixed_kobo=10000000)])
        db.commit()
    assert send().json()["result"] == "split_recorded"
    assert send().json()["result"] == "duplicate"
    with Session(engine) as db:
        assert kora.reconcile(db, "KPY-PAY-1")["result"] == "duplicate"
        assert db.query(SalaryPayment).count() == 1
    totals = client.get("/dashboard").json()
    assert totals["salary_balance_kobo"] == 30000000
    assert totals["total_wallet_balance_kobo"] == 20000000


def test_local_tools(monkeypatch):
    import sys
    import httpx
    from uuid import uuid4
    from app import kora_demo
    uid = uuid4()
    for name, val in dict(SECRET_KEY="sk_test_fake", DEMO_USER_ID=str(uid),
                          ACCOUNT_REFERENCE="demo", SANDBOX_ENABLED=True).items():
        monkeypatch.setattr(settings, "KORA_" + name, val)
    calls = []

    def get(url, **kw):
        assert url == kora.BASE + "virtual-bank-account/demo"
        assert kw["headers"]["Authorization"] == "Bearer sk_test_fake"
        return httpx.Response(200, request=httpx.Request("GET", url), json=dict(status=True,
            data=dict(account_reference="demo", account_status="active", currency="NGN",
                      account_number="0123456789")))

    def post(url, **kw):
        assert url == kora.BASE + "virtual-bank-account/sandbox/credit"
        calls.append(kw["json"])
        return httpx.Response(200, json={"status": True})

    monkeypatch.setattr(httpx, "get", get)
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(kora, "wallet_review", lambda *args, **kwargs: {"remaining": 30000000})
    monkeypatch.setattr(sys, "argv", ["demo", "--check"])
    kora_demo.main()
    assert not calls
    monkeypatch.setattr(sys, "argv", ["demo", "--simulate", "500000"])
    monkeypatch.setattr("builtins.input", lambda prompt: "SIMULATE")
    kora_demo.main()
    assert calls == [dict(account_number="0123456789", amount=500000, currency="NGN")]
