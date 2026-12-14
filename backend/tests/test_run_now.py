from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.api.run_now import router
from app.models import KYCVerification, SplitExecution, SplitRule
from app.services.salary import record_confirmed_salary
from test_transactions import sample, funded

BASE = "/splits/run-now"


@pytest.fixture
def ready(funded):
    client, uid, engine = funded
    client.app.include_router(router)
    with Session(engine) as db:
        payment = record_confirmed_salary(db, provider="hepaid", collection_reference="test",
                                          payment_reference="second", amount_kobo=1000, currency="NGN")
        path = BASE + "/" + str(payment.id)
        db.commit()
    return client, path, engine


def test_manual(ready):
    client, path, engine = ready
    row, = client.get(BASE + "/payments").json()
    assert path.endswith(row["payment_id"])
    before = client.get("/transactions").json()
    plan = client.post(path + "/preview").json()
    assert client.get("/transactions").json() == before
    assert plan["available_kobo"] == 1000 and plan["remaining_kobo"] == 350
    assert [r["planned_kobo"] for r in plan["allocations"]] == [400, 250]
    body = dict(confirmed=True, review_hash=plan["review_hash"])
    result = client.post(path + "/confirm", json=body).json()
    assert result["trigger"] == "manual" and result["status"] == "pending"
    assert result["beneficiary_pending_kobo"] == 250
    assert result["beneficiary_transferred_kobo"] == 0
    assert result["wallet_credited_kobo"] == 400
    assert client.post(path + "/confirm", json=body).json() == result
    assert client.get(BASE + "/payments").json() == []
    with Session(engine) as db:
        assert db.query(SplitExecution).filter_by(trigger="manual").count() == 1


def test_change_requires_review(ready):
    client, path, engine = ready
    plan = client.post(path + "/preview").json()
    with Session(engine) as db:
        db.query(SplitRule).filter_by(name="Rent").one().fixed_kobo = 500
        db.commit()
    body = dict(confirmed=True, review_hash=plan["review_hash"])
    assert client.post(path + "/confirm", json=body).status_code == 409
    assert client.post(path + "/preview").json()["remaining_kobo"] == 250


def test_guardrails(ready):
    client, path, engine = ready
    assert client.post(f"{BASE}/{uuid4()}/preview").status_code == 404
    plan = client.post(path + "/preview").json()
    body = dict(confirmed=False, review_hash=plan["review_hash"])
    assert client.post(path + "/confirm", json=body).status_code == 422
    with Session(engine) as db:
        auto = db.query(SplitExecution).one().payment_id
        assert client.post(f"{BASE}/{auto}/preview").status_code == 409
        db.query(KYCVerification).one().liveness_verified = False
        db.commit()
    assert client.post(path + "/confirm", json=dict(body, confirmed=True)).status_code == 403


def test_insufficient(ready):
    client, path, engine = ready
    with Session(engine) as db:
        db.query(SplitRule).filter_by(name="Rent").one().fixed_kobo = 1001
        db.query(SplitRule).filter_by(name="Family").one().active = False
        db.commit()
    plan = client.post(path + "/preview").json()
    assert not plan["can_execute"]
    assert plan["allocations"][0]["status"] == "skipped_insufficient_funds"
    body = dict(confirmed=True, review_hash=plan["review_hash"])
    assert client.post(path + "/confirm", json=body).status_code == 409
    assert len(client.get(BASE + "/payments").json()) == 1
