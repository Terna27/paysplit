from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.api import dashboard, wallets
from app.core.config import settings
from app.models import KYCVerification, SalaryAccount, Wallet
from test_transactions import sample, funded


@pytest.fixture
def movement(funded, monkeypatch):
    c, uid, engine = funded
    c.app.include_router(wallets.router)
    c.app.include_router(dashboard.router)
    monkeypatch.setattr(settings, "WALLET_RETURN_PROVIDER", "hepaid")
    with Session(engine) as db:
        wallet = db.query(Wallet).one()
        account = db.query(SalaryAccount).one()
        path = f"/wallets/{wallet.id}/move-to-salary"
        body = dict(amount_kobo=400, salary_account_id=str(account.id),
                    request_id=str(uuid4()), confirmed=True)
    return c, engine, path, body


def test_return_and_replay(movement):
    c, _, path, body = movement
    before = c.get("/dashboard").json()
    preview = c.post(path + "/preview", json={"amount_kobo": 400}).json()
    assert preview["account_number"] == "******6789"
    assert preview["available_kobo"] == 400 and preview["fee_kobo"] == 0
    assert c.get("/transactions?kind=wallet_return").json() == []
    result = c.post(path, json=body).json()
    assert result["status"] == "completed"
    assert c.post(path, json=body).json() == result
    assert c.post(path, json=dict(body, request_id=str(uuid4()))).status_code == 409
    after = c.get("/dashboard").json()
    assert after["salary_balance_kobo"] == before["salary_balance_kobo"] + 400
    assert after["total_wallet_balance_kobo"] == 0
    assert result["transaction_id"] in {r["id"] for r in after["recent_transactions"]}
    assert after["month_to_date"]["salary_received_kobo"] == before["month_to_date"]["salary_received_kobo"]
    assert after["wallets"][0]["returned_to_salary_kobo"] == 400
    row, = c.get("/transactions?kind=wallet_return").json()
    assert row["id"] == result["transaction_id"]
    assert c.get("/transactions/" + row["id"] + "/receipt").content.startswith(b"%PDF")


def test_partial_and_conflict(movement):
    c, _, path, body = movement
    assert c.post(path, json=dict(body, amount_kobo=100)).status_code == 200
    assert c.post(path, json=dict(body, amount_kobo=200)).status_code == 409
    assert c.get("/wallets").json()[0]["balance_kobo"] == 300


@pytest.mark.parametrize("amount", [0, -1, True, 1.5, "100"])
def test_bad_amount(movement, amount):
    c, _, path, body = movement
    assert c.post(path, json=dict(body, amount_kobo=amount)).status_code == 422


def test_guardrails(movement, monkeypatch):
    c, engine, path, body = movement
    assert c.post(path, json=dict(body, confirmed=False)).status_code == 422
    assert c.post(path, json=dict(body, salary_account_id=str(uuid4()))).status_code == 409
    assert c.post(path, json=dict(body, amount_kobo=401)).status_code == 409
    assert c.post(f"/wallets/{uuid4()}/move-to-salary", json=body).status_code == 404
    monkeypatch.setattr(settings, "WALLET_RETURN_PROVIDER", "")
    assert c.post(path, json=body).status_code == 403
    assert c.post(path + "/preview", json={"amount_kobo": 1}).status_code == 403
    monkeypatch.setattr(settings, "WALLET_RETURN_PROVIDER", "hepaid")
    with Session(engine) as db:
        db.query(KYCVerification).one().liveness_verified = False
        db.commit()
    assert c.post(path, json=body).status_code == 403
    assert c.get("/transactions?kind=wallet_return").json() == []
