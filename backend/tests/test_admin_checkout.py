from uuid import uuid4
import hmac
import json
from sqlalchemy.orm import Session
from app.api import checkout, operations, monnify, dashboard
from app.models import Profile, Wallet, SalaryAccount, KYCVerification, SplitRule
from app.core.config import settings
from test_transactions import sample


def test_checkout(sample, monkeypatch):
    monkeypatch.setattr(settings, "KORA_PRIMARY_ENABLED", False)
    c, uid, engine = sample
    for mod in (operations, monnify, dashboard):
        c.app.include_router(mod.router)
    path = f"/admin/users/{uid}/salary-"
    body = {"amount_kobo": 50000000}
    assert c.post(path+"review", json=body).status_code == 403
    with Session(engine) as db:
        db.get(Profile, uid).is_admin = True
        w = Wallet(user_id=uid, name="Emergency")
        r = Wallet(user_id=uid, name="Rent")
        db.add_all([w, r, SalaryAccount(user_id=uid, provider="hepaid", provider_reference="original",
            account_number="0123456789", status="active"), KYCVerification(user_id=uid, provider="test",
            verification_type="nin", status="approved", liveness_verified=True)])
        db.flush()
        db.add_all([SplitRule(wallet_id=w.id, name="Save", priority=1, basis_points=2000),
                    SplitRule(wallet_id=r.id, name="Rent", priority=2, fixed_kobo=10000000)])
        db.commit()
    monkeypatch.setattr(settings, "ADMIN_USER_IDS", str(uid))
    monkeypatch.setattr(settings, "MONNIFY_DEMO_USER_ID", "")
    assert c.post(path+"review", json=body).status_code == 403
    for key, value in dict(DEMO_USER_ID=str(uid), SANDBOX_ENABLED=True, API_KEY="test",
                           SECRET_KEY="secret", CONTRACT_CODE="demo").items():
        monkeypatch.setattr(settings, "MONNIFY_"+key, value)
    result = c.post(path+"review", json=body).json()
    assert result["remaining"] == 30000000
    key = uuid4()
    body.update(request_id=str(key), review=result["review"], confirmed=False)
    assert c.post(path+"checkout", json=body).status_code == 409
    body["confirmed"] = True
    assert c.post(path+"checkout", json=dict(body, amount_kobo=50000100)).status_code == 409
    monkeypatch.setattr(checkout, "initialize", lambda order: ("MNFY|1", "https://sandbox.sdk.monnify.com/checkout/1"))
    assert c.post(path+"checkout", json=body).status_code == 200
    assert c.post(path+"checkout", json=body).status_code == 409
    assert c.get("/transactions").json() == []
    data = dict(paymentReference="ps-"+key.hex, transactionReference="MNFY|1", paymentStatus="PAID",
                currency="NGN", paymentMethod="CARD", amountPaid=1)
    monkeypatch.setattr(monnify, "query", lambda ref: {**{k:v for k,v in data.items() if k!="currency"}, "currencyCode":"NGN"})
    def send():
        raw = json.dumps(dict(eventType="SUCCESSFUL_TRANSACTION", eventData=data)).encode()
        return c.post("/webhooks/monnify", content=raw,
                      headers={"monnify-signature": hmac.digest(b"secret", raw, "sha512").hex()})
    assert send().status_code == 409
    data["amountPaid"] = 500000
    assert send().json() == {"result": "split_recorded"}
    assert send().json() == {"result": "duplicate"}
    totals = c.get("/dashboard").json()
    assert totals["salary_balance_kobo"] == 30000000
    assert totals["total_wallet_balance_kobo"] == 20000000
    assert len(c.get("/transactions").json()) == 3


def test_hosted_checkout_request(monkeypatch):
    import httpx
    from types import SimpleNamespace
    order = SimpleNamespace(id=uuid4(), amount_kobo=50000000)
    original = httpx.Client

    def fake(req):
        assert req.url.host == "sandbox.monnify.com"
        if req.url.path.endswith("/auth/login"):
            return httpx.Response(200, json={"responseBody":{"accessToken":"fake"}})
        body = json.loads(req.content)
        assert body["amount"] == 500000 and body["paymentMethods"] == ["CARD"]
        assert body["paymentReference"] == "ps-" + order.id.hex
        return httpx.Response(200, json={"requestSuccessful":True, "responseBody":{
            "paymentReference":body["paymentReference"], "transactionReference":"MNFY|2",
            "checkoutUrl":"https://sandbox.sdk.monnify.com/checkout/test"}})

    monkeypatch.setattr(httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(fake), **kw))
    assert checkout.initialize(order)[0] == "MNFY|2"
