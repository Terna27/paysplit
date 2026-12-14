from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api import auth
from app.core.database import Base, get_db
from app.models import Profile, Wallet

body = {"email": "demo@example.org", "password": "Sample-only-1234"}
headers = {"Authorization": "Bearer sample"}


@pytest.fixture
def setup(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(auth.router)
    monkeypatch.setattr(auth.settings, "SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setattr(auth.settings, "SUPABASE_PUBLISHABLE_KEY", "sb_publishable_sample")
    user = {"id": str(uuid4()), "email": body["email"], "email_confirmed_at": "2026-12-01T00:00:00Z"}

    def fake(method, url, **kw):
        assert kw["headers"]["apikey"] == "sb_publishable_sample"
        if url.endswith("/user"):
            assert kw["headers"]["Authorization"] == "Bearer sample"
            return httpx.Response(200, json=user)
        if "/logout?" in url:
            return httpx.Response(204)
        return httpx.Response(200, json={"access_token": "sample", "refresh_token": "refresh"})

    monkeypatch.setattr(httpx, "request", fake)
    with Session(engine) as db, TestClient(app) as client:
        app.dependency_overrides[get_db] = lambda: db
        yield client, db, user
    engine.dispose()


def test_register_waits_for_confirmation(setup):
    c, db, _ = setup
    r = c.post("/auth/register", json=body)
    assert r.status_code == 202 and "access_token" not in r.json()
    assert db.scalar(select(Profile)) is None


def test_login_and_refresh_once(setup):
    c, db, user = setup
    for _ in range(2):
        r = c.post("/auth/login", json=body)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert c.post("/auth/refresh", json={"refresh_token": "refresh"}).status_code == 200
    assert c.get("/auth/me", headers=headers).json()["id"] == user["id"]
    assert len(db.scalars(select(Wallet)).all()) == 1
    assert c.post("/auth/logout", headers=headers).status_code == 204


def test_unconfirmed(setup):
    c, db, user = setup
    user["email_confirmed_at"] = None
    assert c.post("/auth/login", json=body).status_code == 403
    assert db.scalar(select(Profile)) is None


def test_missing_token(setup):
    assert setup[0].get("/auth/me").status_code == 401


def test_disabled(setup):
    c, db, _ = setup
    assert c.get("/auth/me", headers=headers).status_code == 200
    db.scalar(select(Profile)).is_active = False
    db.commit()
    assert c.get("/auth/me", headers=headers).status_code == 403


def test_invalid_token(setup, monkeypatch):
    monkeypatch.setattr(httpx, "request", lambda *a, **k: httpx.Response(401))
    assert setup[0].get("/auth/me", headers=headers).status_code == 401


def test_admin_role_tracks_allowlist_and_profile(setup, monkeypatch):
    from uuid import UUID
    client, db, user = setup
    monkeypatch.setattr(auth.settings, "ADMIN_USER_IDS", user["id"])
    assert client.get("/auth/me", headers=headers).json()["role"] == "user"
    profile = db.get(Profile, UUID(user["id"]))
    profile.is_admin = True
    profile.first_name = "Demo"
    db.commit()
    response = client.get("/auth/me", headers=headers)
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["role"] == "admin"
    assert response.json()["first_name"] == "Demo"
    monkeypatch.setattr(auth.settings, "ADMIN_USER_IDS", "")
    assert client.get("/auth/me", headers=headers).json()["role"] == "user"
