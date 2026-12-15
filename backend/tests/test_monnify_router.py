"""Test the application router with an isolated database and mocked provider."""
import hashlib
import hmac
import json
from app.api import monnify
from sqlalchemy.orm import Session
from app.api import dashboard
from app.models import KYCVerification, SalaryAccount, SplitRule, Wallet, SalaryPayment
from test_transactions import sample

KEY = b"local-fixture-only"


def test_monnify_flow(sample, monkeypatch):
    client, uid, engine = sample
    client.app.include_router(dashboard.router)
    with Session(engine) as db:
        rent = Wallet(user_id=uid, name="Rent")
        emergency = Wallet(user_id=uid, name="Emergency")
        db.add_all([rent, emergency,
            SalaryAccount(user_id=uid, provider="monnify", provider_reference="demo",
                          account_number="0123456789", status="active"),
            KYCVerification(user_id=uid, provider="test", verification_type="nin",
                            status="approved", liveness_verified=True)])
        db.flush()
        db.add_all([SplitRule(wallet_id=rent.id, name="Rent", priority=2, fixed_kobo=10000000),
                    SplitRule(wallet_id=emergency.id, name="Emergency", priority=1, basis_points=2000)])
        db.commit()

    client.app.include_router(monnify.router)
    monkeypatch.setattr(monnify.settings, "MONNIFY_SANDBOX_ENABLED", True)
    monkeypatch.setattr(monnify.settings, "MONNIFY_SECRET_KEY", KEY.decode())
    monkeypatch.setattr(monnify.settings, "MONNIFY_API_KEY", "local")
    event = {"eventType": "SUCCESSFUL_TRANSACTION", "eventData": {
        "product": {"type": "RESERVED_ACCOUNT", "reference": "demo"},
        "paymentReference": "demo-pay", "paymentMethod": "ACCOUNT_TRANSFER",
        "transactionReference": "MNFY|LOCAL|1", "currency": "NGN",
        "paymentStatus": "PAID", "amountPaid": 500000}}
    raw = json.dumps(event).encode()
    headers = {"monnify-signature": hmac.new(KEY, raw, hashlib.sha512).hexdigest(),
               "content-type": "application/json"}
    path = "/webhooks/monnify"
    verified = dict(event["eventData"], amountPaid=1)
    monkeypatch.setattr(monnify, "query", lambda ref: verified)
    assert client.post(path, content=raw, headers=headers).status_code == 409
    verified["amountPaid"] = "500000.00"
    assert client.post(path, content=raw + b" ", headers=headers).status_code == 401
    assert client.get("/transactions").json() == []
    for result in ("split_recorded", "duplicate"):
        assert client.post(path, content=raw, headers=headers).json() == {"result": result}
        data = client.get("/dashboard").json()
        assert data["salary_balance_kobo"] == 30000000
        assert {w["name"]: w["balance_kobo"] for w in data["wallets"]} == {
            "Rent": 10000000, "Emergency": 10000000}
        assert len(data["recent_splits"]) == 1
        assert len(client.get("/transactions").json()) == 3
        with Session(engine) as db:
            assert db.query(SalaryPayment).count() == 1
