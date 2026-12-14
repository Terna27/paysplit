from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.rules import router
from app.api.auth import confirmed_user
from app.api.beneficiaries import router as recipients
from app.models import SplitExecution, SplitAllocation
from app.core.database import Base, get_db
from app.models import Profile, LedgerEntry

details = dict(first_name="Ada", last_name="Demo", phone_number="+2348000000000", country="NG")


@pytest.fixture
def sample():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.include_router(recipients)
    uid = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=uid, email="demo@example.org", is_active=True, **details))
        db.commit()

    def sessions():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = sessions
    with TestClient(app) as client:
        assert client.get("/beneficiaries").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


url = "/beneficiaries"
body = dict(name="Demo recipient", category="Family", bank_code="035", account_number="1234567899")


def test_save_and_edit(sample):
    c, _, engine = sample
    assert c.get(url + "/banks").json()[0]["bank_code"] == "035"
    res = c.post(url, json=body)
    assert res.status_code == 201 and body["account_number"] not in res.text
    assert res.json()["account_number"] == "******7899"
    assert not res.json()["payment_eligible"] and res.json()["account_name"] is None
    assert c.get(url).json() == [res.json()]
    path = url + "/" + res.json()["id"]
    assert c.post(url, json=body).status_code == 409
    assert c.put(path, json=body).status_code == 422
    edited = c.put(path, json=dict(name="New", category="Rent", narration="Rent"))
    assert edited.json()["narration"] == "Rent"
    with Session(engine) as db:
        assert db.query(LedgerEntry).count() == 0


@pytest.mark.parametrize("change", [dict(bank_code="999"), dict(account_number="1234567890"),
                                    dict(account_number="123"), dict(category="Invalid"),
                                    dict(is_verified=True), dict(name="  ")])
def test_invalid(sample, change):
    c, _, _ = sample
    r = c.post(url, json={**body, **change})
    assert r.status_code == 422 and body["account_number"] not in r.text
    assert c.get(url).json() == []


def test_draft_only(sample):
    c, _, _ = sample
    bid = c.post(url, json=body).json()["id"]
    rule = dict(name="Family", beneficiary_id=bid, fixed_kobo=5000, priority=3)
    r = c.post("/split-rules", json=rule).json()
    assert r["category"] == "Family" and not r["active"]
    assert c.get(url + "/" + bid).json()["split_rule_id"] == r["id"]
    assert c.post("/split-rules", json=rule).status_code == 409
    assert c.post("/split-rules/" + r["id"] + "/activate", json=rule).status_code == 409
    assert c.delete(url + "/" + bid).status_code == 409


def test_private(sample):
    c, _, engine = sample
    path = url + "/" + c.post(url, json=body).json()["id"]
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.commit()
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    assert c.get(url).json() == []
    assert c.get(path).status_code == c.get(path + "/transfers").status_code == 404
    assert c.put(path, json=dict(name="Edit", category="Other")).status_code == 404
    assert c.delete(path).status_code == 404


def test_history(sample):
    c, _, engine = sample
    bid = c.post(url, json=body).json()["id"]
    path = url + "/" + bid
    with Session(engine) as db:
        run = SplitExecution(payment_id=uuid4(), trigger="manual", remaining_kobo=0)
        db.add(run)
        db.flush()
        line = SplitAllocation(execution_id=run.id, destination="beneficiary:" + bid,
            priority=1, rule_name="Rent", requested_kobo=100, allocated_kobo=100,
            available_before_kobo=100, status="pending")
        db.add(line)
        db.commit()
        assert c.delete(path).status_code == 409
        line.status = "completed"
        db.commit()
        tid = str(line.id)
    assert c.delete(path).status_code == 204
    assert c.get(url).json() == []
    assert not c.get(url + "?include_archived=true").json()[0]["active"]
    item = c.get(path + "/transfers/" + tid).json()
    assert item["status"] == "completed"
    assert c.get(path + "/transfers").json() == c.get(path).json()["recent_transfers"] == [item]
    assert c.post(url, json=body).json()["id"] == bid
