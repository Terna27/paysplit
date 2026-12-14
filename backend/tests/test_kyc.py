import hashlib, hmac
from app.api import kyc
from uuid import uuid4
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.api.onboarding import router, confirmed_user
from app.core.database import Base, get_db
from app.models import Profile, KYCVerification

details = dict(first_name="Ada", last_name="Demo", phone_number="+2348000000000", country="NG")


@pytest.fixture
def sample():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(router)
    app.include_router(kyc.router)
    uid = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=uid, email="demo@example.org", is_active=True))
        db.commit()

    def sessions():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = sessions
    with TestClient(app) as client:
        assert client.get("/onboarding/status").status_code == 401
        app.dependency_overrides[confirmed_user] = lambda: (uid, "demo@example.org")
        yield client, uid, engine
    engine.dispose()


@pytest.fixture
def flow(sample, monkeypatch):
    client, uid, engine = sample
    assert client.post("/kyc/start").status_code == 409
    assert client.put("/onboarding/profile", json=details).status_code == 200
    record = {"reference_id": "DJ-test", "status": True, "verification_mode": "LIVENESS",
              "id_type": "NIN", "verification_status": "Completed",
              "data": {"government_data": {"status": True, "data": {"nin": {"entity": details.copy()}}},
                       "selfie": {"status": True}}}
    def fake(*, launch=None, reference=None):
        if launch:
            return {"reference_id": "DJ-test", "ucode": "test"}
        assert reference == "DJ-test"
        return record
    monkeypatch.setattr(kyc, "provider", fake)
    monkeypatch.setattr(kyc.settings, "DOJAH_WEBHOOK_SECRET", "demo")
    assert client.post("/kyc/start").json()["verification_url"] == "https://identity.dojah.io/verify/test"
    return client, record


@pytest.mark.parametrize("state,expected", [("Completed", "approved"), ("Failed", "rejected"),
                                             ("Pending", "in_review"), ("Ongoing", "pending")])
def test_state(flow, state, expected):
    c, record = flow
    record["verification_status"] = state
    assert c.post("/kyc/refresh").json()["status"] == expected
    assert c.get("/kyc/status").json()["kyc_complete"] == (expected == "approved")


@pytest.mark.parametrize("case", ["selfie", "government_data", "name", "reference"])
def test_incomplete(flow, case):
    c, record = flow
    if case == "reference":
        record["reference_id"] = "other"
    elif case == "name":
        record["data"]["government_data"]["data"]["nin"]["entity"]["first_name"] = "Other"
    else:
        record["data"][case]["status"] = False
    assert c.post("/kyc/refresh").status_code == (502 if case == "reference" else 200)
    assert not c.get("/kyc/status").json()["kyc_complete"]


def test_webhook(flow):
    c, record = flow
    body = b'{"reference_id":"DJ-test","verification_status":"Completed"}'
    headers = {"x-dojah-signature": hmac.new(b"demo", body, hashlib.sha256).hexdigest()}
    url = "/webhooks/dojah"
    assert c.post(url, content=body + b" ", headers=headers).status_code == 401
    record["verification_status"] = "Pending"
    assert c.post(url, content=body, headers=headers).status_code == 200
    assert not c.get("/kyc/status").json()["kyc_complete"]
    record["verification_status"] = "Completed"
    for _ in range(2):
        assert c.post(url, content=body, headers=headers).status_code == 200
    assert c.get("/kyc/status").json()["kyc_complete"]


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_bvn_name_mismatch_keeps_liveness_but_blocks_kyc(flow, field):
    c, record = flow
    record["id_type"] = "BVN"
    person = {**details, field: "Different"}
    record["data"]["government_data"]["data"] = {"bvn": {"entity": person}}
    assert c.post("/kyc/refresh").json()["status"] == "in_review"
    status = c.get("/kyc/status").json()
    assert status["liveness_verified"] is True
    assert status["kyc_complete"] is False
    assert c.put("/onboarding/profile", json=person).status_code == 409


def test_missing_selfie_never_passes(flow):
    c, record = flow
    del record["data"]["selfie"]
    assert c.post("/kyc/refresh").json()["status"] == "in_review"
    assert c.get("/kyc/status").json()["liveness_verified"] is False

@pytest.mark.parametrize("state,kind", [("Completed", "approved"), ("Failed", "rejected")])
def test_verification_alert(flow, state, kind):
    c, record = flow
    from app.api.notifications import router as alerts
    c.app.include_router(alerts)
    record["verification_status"] = state
    assert c.post("/kyc/refresh").json()["status"] == kind
    row, = c.get("/notifications").json()["items"]
    assert row["kind"] == "verification_" + kind
