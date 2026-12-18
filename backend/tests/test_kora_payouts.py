from uuid import uuid4
import json
import hmac
import pytest
import httpx
from sqlalchemy.orm import sessionmaker
from app.api import kora, checkout
from app.core.config import settings
from app.models import (Beneficiary, KYCVerification, SalaryAccount, SplitAllocation,
                        Payout, Notification, LedgerAccount)
from app.services import kora_payouts as kp
from app.services.ledger import balance
from test_beneficiaries import sample


@pytest.fixture
def scenario(sample, monkeypatch):
    c, uid, engine = sample
    c.app.include_router(kora.router)
    sessions = sessionmaker(engine, autoflush=False)
    monkeypatch.setattr(kp, "SessionLocal", sessions)
    for field, value in dict(PAYOUTS_ENABLED=True, PRIMARY_ENABLED=True, SANDBOX_ENABLED=True,
        SECRET_KEY="sk_test_mock", DEMO_USER_ID=str(uid), ACCOUNT_REFERENCE="demo").items():
        monkeypatch.setattr(settings, "KORA_" + field, value)
    calls = []
    def post(url, **kw):
        assert kw["headers"]["Authorization"] == "Bearer sk_test_mock"
        body = kw["json"]
        calls.append(body)
        if url.endswith("/misc/banks/resolve"):
            return httpx.Response(200, request=httpx.Request("POST", url), json=dict(status=True,
                data=dict(account_name="Test Recipient", bank_code=body["bank"], account_number=body["account"])))
        assert url == kp.BASE+"transactions/disburse"
        assert body["destination"]["amount"] == 50000
        assert body["destination"]["bank_account"]["account"] == kp.NUMBER
        raise httpx.ReadTimeout("Simulated uncertain outcome")
    monkeypatch.setattr(httpx, "post", post)
    return c, sessions, uid, calls


def recipient(code):
    return dict(bank_code=code, account_number=kp.NUMBER, name="Test support", category="Family")


@pytest.mark.parametrize("change", [("SECRET_KEY","sk_live_fake"),("SANDBOX_ENABLED",False),
                                    ("PAYOUTS_ENABLED",False),("PRIMARY_ENABLED",False)])
def test_scope(scenario, monkeypatch, change):
    c, sessions, uid, calls = scenario
    monkeypatch.setattr(settings, "KORA_"+change[0], change[1])
    assert c.post("/beneficiaries", json=recipient("033")).status_code == 422
    assert not calls


def test_wrong_account(scenario, monkeypatch):
    c, sessions, uid, calls = scenario
    approve(sessions, uid)
    monkeypatch.setattr(kp, "post", lambda *args: httpx.Response(200, request=httpx.Request("POST","https://example.org"),
        json=dict(status=True, data=dict(account_name="Test", account_number="1234567890", bank_code="033"))))
    assert c.post("/beneficiaries", json=recipient("033")).status_code == 422
    assert c.get("/beneficiaries").json() == []


def approve(sessions, uid):
    with sessions.begin() as db:
        db.add(KYCVerification(user_id=uid, provider="test", verification_type="nin",
                               status="approved", liveness_verified=True))


def test_lookup_and_save_before_salary(scenario, monkeypatch):
    c, sessions, uid, calls = scenario
    monkeypatch.setattr(settings, "KORA_DEMO_USER_ID", str(uuid4()))
    payload = dict(bank_code="033", account_number=kp.NUMBER)
    assert c.post("/beneficiaries/resolve", json=payload).status_code == 403
    assert c.post("/beneficiaries", json=recipient("033")).status_code == 403
    assert not calls
    approve(sessions, uid)
    assert c.post("/beneficiaries/resolve", json=dict(payload, bank_code="232")).status_code == 422
    assert c.post("/beneficiaries/resolve", json=payload).json() == {"account_name":"Test Recipient"}
    with sessions() as db:
        assert not db.query(Beneficiary).count()
    assert c.post("/beneficiaries", json=recipient("033")).json()["payment_eligible"]
    assert len(calls) == 2


@pytest.mark.parametrize("legacy", [True, False])
@pytest.mark.parametrize("code,final", [("033","success"), ("035","failed")])
def test_payout_flow(scenario, monkeypatch, code, final, legacy):
    c, sessions, uid, calls = scenario
    ref = "demo" if legacy else "ps-" + uuid4().hex
    if not legacy:
        monkeypatch.setattr(settings, "KORA_DEMO_USER_ID", "")
        monkeypatch.setattr(settings, "KORA_ACCOUNT_REFERENCE", "")
    with sessions.begin() as db:
        db.add_all([KYCVerification(user_id=uid, provider="test", verification_type="nin",
                        status="approved", liveness_verified=True),
                    SalaryAccount(user_id=uid, provider="hepaid" if legacy else kp.PROVIDER, provider_reference="original" if legacy else ref,
                        account_number="0123450264", status="active")])
    bid = c.post("/beneficiaries", json=recipient(code)).json()
    assert bid["payment_eligible"] and bid["account_number"] == "******0000"
    body = dict(name="Family", priority=3, fixed_kobo=5000000, beneficiary_id=bid["id"])
    rule = c.post("/split-rules", json=body).json()
    assert not rule["active"]
    assert c.post("/split-rules/"+rule["id"]+"/activate", json=body).status_code == 200
    target = dict(account_reference=ref, account_number="0123450264")
    charge = dict(reference="KPY-PAY-123", status="success", currency="NGN", amount=500000,
                  amount_paid=500000, virtual_bank_account=target)
    result = dict(status="pending", amount="50000.00", currency="NGN")
    def fetch(path):
        if path.startswith("charges/"):
            return charge
        assert path == "transactions/"+calls[-1]["reference"]
        return dict(reference=calls[-1]["reference"], **result)
    monkeypatch.setattr(kora, "fetch", fetch)
    with sessions() as db:
        review = checkout.wallet_review(db, uid, 50000000, kora=True)
        assert review["rules"][0]["planned"] == 5000000
    with sessions() as db:
        assert kora.reconcile(db, charge["reference"])["result"] == "split_recorded"
    assert len(calls) == 1
    kp.sweep(sessions)
    assert len(calls) == 2
    with sessions() as db:
        assert db.query(Payout).one().state == "reconcile"
    result.update(status=final, amount="1.00")
    kp.sweep(sessions)
    with sessions() as db:
        assert db.query(Payout).one().state == "reconcile"
    result["amount"] = "50000.00"
    def notify(state):
        data = dict(reference=calls[-1]["reference"], status=state, currency="NGN", amount=50000)
        raw = json.dumps(data, separators=(",", ":")).encode()
        return c.post("/webhooks/kora", json={"event":"transfer."+state,"data":data},
            headers={"x-korapay-signature":hmac.digest(b"sk_test_mock",raw,"sha256").hex()})
    for _ in range(2):
        assert notify(final).status_code == 200
    kp.sweep(sessions)
    assert len(calls) == 2
    with sessions() as db:
        status = "completed" if final=="success" else "failed"
        assert db.query(SplitAllocation).one().status == status
        assert db.query(Notification).filter_by(kind="transfer_"+status).count() == 1
        salary = db.query(LedgerAccount).filter_by(kind="salary").one()
        assert balance(db,uid,salary.id) == (45000000 if final=="success" else 50000000)
    if final == "success":
        result["status"] = "reversed"
        assert notify("reversed").json()["result"] == "reversed"
        assert notify("reversed").status_code == 200
        with sessions() as db:
            assert db.query(Notification).filter_by(kind="transfer_reversed").count() == 1
    assert len(calls) == 2


def test_separate_owners(scenario):
    from app.api.auth import confirmed_user
    from app.models import Profile
    from test_beneficiaries import details
    c, sessions, uid, calls = scenario
    approve(sessions, uid)
    first = c.post("/beneficiaries", json=recipient("033")).json()
    other = uuid4()
    with sessions.begin() as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True,
                       **dict(details, phone_number="+2348000000001")))
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    approve(sessions, other)
    assert c.get("/beneficiaries").json() == []
    second = c.post("/beneficiaries", json=recipient("033"))
    assert second.status_code == 201
    assert first["id"] != second.json()["id"]
    assert len(c.get("/beneficiaries").json()) == 1


def test_liveness_required(scenario):
    c, sessions, uid, calls = scenario
    with sessions.begin() as db:
        db.add(KYCVerification(user_id=uid, provider="test", verification_type="nin",
                               status="approved", liveness_verified=False))
    assert c.post("/beneficiaries", json=recipient("033")).status_code == 403
    assert not calls
