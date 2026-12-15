import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api import auth

email = "demo@example.org"
payload = dict(email=email, code="00123456", password="Example123", confirmPassword="Example123")


@pytest.fixture
def recovery(monkeypatch):
    app = FastAPI()
    app.include_router(auth.router)
    monkeypatch.setattr(auth.settings, "SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setattr(auth.settings, "SUPABASE_PUBLISHABLE_KEY", "sb_publishable_example")
    calls, replies = [], []
    def fake(method, url, **kwargs):
        calls.append((method, url.split("/auth/v1/")[1], kwargs))
        status, data = replies.pop(0)
        return httpx.Response(status, json=data)
    monkeypatch.setattr(auth.httpx, "request", fake)
    with TestClient(app) as client:
        yield client, calls, replies


def test_generic_request(recovery):
    c, calls, replies = recovery
    replies.extend([(200,{}), (400,{}), (429,{})])
    results = [c.post("/auth/forgot-password", json={"email":email}) for _ in range(3)]
    assert results[0].json() == results[1].json()
    assert [r.status_code for r in results] == [202,202,429]
    assert calls[0][:2] == ("POST","recover")


@pytest.mark.parametrize("change", [{"code":"12"}, {"confirmPassword":"different"}, {"password":"short","confirmPassword":"short"}])
def test_invalid_input(recovery, change):
    c, calls, _ = recovery
    assert c.post("/auth/reset-password", json={**payload,**change}).status_code == 400
    assert not calls


def test_expired(recovery):
    c, calls, replies = recovery
    replies.append((403,{}))
    result = c.post("/auth/reset-password", json=payload)
    assert result.status_code == 400 and "expired" in result.text and len(calls)==1


@pytest.mark.parametrize("address", [email, "different@example.org"])
def test_identity_binding(recovery, address):
    c, calls, replies = recovery
    user = {"id":"user-id","email":address}
    replies.append((200,{"access_token":"private-token","user":user}))
    if address == email:
        replies.append((200,user))
    replies.append((204,{}))
    result = c.post("/auth/reset-password", json=payload)
    assert calls[0][2]["json"] == {"type":"recovery","email":email,"token":"00123456"}
    assert calls[-1][1] == "logout?scope=local"
    assert "private-token" not in result.text
    if address == email:
        assert result.status_code == 200
        assert calls[1][:2] == ("PUT","user")
        assert calls[1][2]["headers"]["Authorization"] == "Bearer private-token"
    else:
        assert result.status_code == 403 and len(calls)==2
