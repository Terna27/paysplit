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


def test_setup(sample):
    client, uid, engine = sample
    assert not client.get("/onboarding/status").json()["profile_complete"]
    assert client.put("/onboarding/profile", json=details).status_code == 200
    result = client.get("/onboarding/status").json()
    assert result["profile_complete"] and result["kyc_status"] == "not_started"
    assert not result["kyc_complete"] and "phone_number" not in result
    with Session(engine) as db:
        assert db.get(Profile, uid).first_name == "Ada"


@pytest.mark.parametrize("field", ["user_id", "is_admin", "status", "liveness_verified", "phone_number"])
def test_reject_invalid_fields(sample, field):
    assert sample[0].put("/onboarding/profile", json={**details, field: "invalid"}).status_code == 422


def test_locked(sample):
    client, uid, engine = sample
    client.put("/onboarding/profile", json=details)
    with Session(engine) as db:
        db.add(KYCVerification(user_id=uid, provider="test", verification_type="nin",
                               status="approved", liveness_verified=False))
        db.commit()
    assert client.put("/onboarding/profile", json=details).status_code == 409
    assert not client.get("/onboarding/status").json()["kyc_complete"]
