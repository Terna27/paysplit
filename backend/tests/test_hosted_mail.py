from datetime import datetime, timedelta, timezone
from uuid import uuid4
import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app import hosted_mail as mail


def test_hosted_worker():
    engine = create_engine("sqlite://", execution_options={"schema_translate_map":{"paysplit_mail":None}})
    mail.Notification.metadata.create_all(engine)
    mail.jobs.create(engine)
    sessions = sessionmaker(engine)
    uid, now = uuid4(), datetime.now(timezone.utc)
    opts = uid, now, "demo@example.com", "test"
    with sessions.begin() as db:
        for owner, kind, delta in [(uid,"salary_received",1), (uid,"salary_received",-1),
                                   (uuid4(),"transfer_completed",1), (uid,"welcome",1)]:
            db.add(mail.Notification(user_id=owner, kind=kind, message="demo",
                    event_id=uuid4(), created_at=now+timedelta(seconds=delta)))
    calls = []
    def send(*args):
        calls.append(args)
        assert mail.tick(sessions, opts, send) is None
        return "accepted"
    assert mail.tick(sessions, opts, send) == "accepted"
    assert mail.tick(sessions, opts, send) is None
    assert calls == [("salary_received",opts[2],"test")]
    with sessions() as db:
        assert db.scalar(select(mail.jobs.c.state)) == "accepted"


def test_api(monkeypatch):
    def post(url, **kwargs):
        assert kwargs["json"]["to"] == [{"email_address":{"address":"demo@example.com"}}]
        return httpx.Response(201, json={"data":[{"code":"EM_104"}]})
    monkeypatch.setattr(httpx,"post",post)
    args = "transfer_completed","demo@example.com","test"
    assert mail.deliver(*args) == "accepted"
    monkeypatch.setattr(httpx,"post",lambda *a,**kw:httpx.Response(429))
    assert mail.deliver(*args) == "retry"
    def timeout(*a, **kw):
        raise httpx.ReadTimeout("unknown")
    monkeypatch.setattr(httpx,"post",timeout)
    assert mail.deliver(*args) == "review"


def test_peer_routing(monkeypatch):
    import json
    import pytest
    engine = create_engine("sqlite://", execution_options={"schema_translate_map":{"paysplit_mail":None}})
    mail.Notification.metadata.create_all(engine)
    mail.jobs.create(engine)
    sessions = sessionmaker(engine)
    a, b, other = uuid4(), uuid4(), uuid4()
    now = datetime.now(timezone.utc)
    opts = a, now, "legacy@example.org", "test"
    monkeypatch.setenv("PERSONAL_SANDBOX_USERS", f"{a},{b}")
    monkeypatch.setenv("PAYSPLIT_PEER_INBOXES", json.dumps({str(other):"other@example.org"}))
    with pytest.raises(ValueError):
        mail.peer_routes()
    monkeypatch.setenv("PAYSPLIT_PEER_INBOXES", json.dumps({
        str(a):"sender@example.org",str(b):"recipient@example.org"}))
    routes = mail.peer_routes()
    with sessions.begin() as db:
        for owner, kind, seconds in [(a,"peer_sent",1),(b,"peer_received",2),
                (other,"peer_received",3),(b,"salary_received",4),(b,"split_completed",5),(b,"transfer_completed",6),(a,"peer_sent",-1)]:
            db.add(mail.Notification(user_id=owner, kind=kind, message="private",
                event_id=uuid4(), created_at=now+timedelta(seconds=seconds)))
    calls = []

    def send(kind, recipient, token):
        calls.append((kind, recipient))
        return "accepted"

    assert mail.tick(sessions, opts, send) is None
    for expected in ["accepted"] * 5 + [None]:
        assert mail.tick(sessions, opts, send, peer_inboxes=routes) == expected
    assert calls == [("peer_sent","sender@example.org"),("peer_received","recipient@example.org"),
                     ("salary_received","recipient@example.org"),("split_completed","recipient@example.org"),
                     ("transfer_completed","recipient@example.org")]
