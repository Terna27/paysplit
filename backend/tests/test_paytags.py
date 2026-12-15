from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.models import LedgerEntry, Notification, PayTag, Profile
from app.services import paytags as tags
from test_personal_money import pair, funds

KEY = b"x" * 32


@pytest.fixture
def enrolled(pair):
    db, _, p = pair
    for side, wallet, name in [("sender", "source", "Peter"), ("recipient", "destination", "John")]:
        uid = p[side]
        profile = db.get(Profile, uid)
        profile.first_name, profile.last_name = name, "Test"
        assert tags.enroll(db, uid=uid, wallet=p[wallet], tag="@"+name,
                           pin="058291", pepper=KEY) == "@"+name.lower()
    with Session(db.connection(), join_transaction_mode="create_savepoint") as client:
        yield db, client, p, dict(uid=p["sender"], tag="@JOHN", pin="058291",
                                  pepper=KEY, request=uuid4(), amount_kobo=500)


def test_preview_send_replay(enrolled):
    db, client, p, args = enrolled
    assert tags.lookup(db, uid=p["sender"], tag=" John ") == {"name": "John T.", "tag": "@john"}
    with pytest.raises(ValueError):
        tags.lookup(db, uid=p["sender"], tag="@peter")
    assert tags.send(client, **args) == tags.send(client, **args)
    assert funds(db, p["recipient"], p["destination"]) == 500
    assert db.query(Notification).count() == 2
    assert db.get(PayTag, p["sender"]).verifier != db.get(PayTag, p["recipient"]).verifier
    with pytest.raises(ValueError):
        tags.send(client, **dict(args, amount_kobo=501))


def test_lockout(enrolled, monkeypatch):
    db, client, p, args = enrolled
    start = int(tags.time.time())
    for _ in range(5):
        with pytest.raises(PermissionError):
            tags.send(client, **dict(args, pin="123987"))
    with pytest.raises(PermissionError):
        tags.send(client, **args)
    assert db.query(LedgerEntry).count() == 1
    assert db.query(Notification).count() == 0
    monkeypatch.setattr(tags.time, "time", lambda: start + 910)
    tags.send(client, **args)
    assert funds(db, p["recipient"], p["destination"]) == 500


def test_registration(pair):
    db, _, p = pair
    body = dict(uid=p["sender"], wallet=p["source"], tag="testuser", pin="093274", pepper=KEY)
    for change in (dict(wallet=p["destination"]), dict(pin="123456"), dict(pin=123456)):
        with pytest.raises(ValueError):
            tags.enroll(db, **dict(body, **change))
    with pytest.raises(RuntimeError):
        tags.enroll(db, **dict(body, pepper=b""))
    tags.enroll(db, **body)
    with pytest.raises(ValueError):
        tags.enroll(db, **dict(body, tag="newname"))
    with pytest.raises(ValueError):
        tags.enroll(db, **dict(body, uid=p["recipient"], wallet=p["destination"], tag="@TestUser"))
    assert db.query(PayTag).count() == 1


@pytest.mark.parametrize("tag", ["@admin", "ab", "a"*25, "@@john", "pétér", "1234", "john doe"])
def test_bad_tag(tag):
    with pytest.raises(ValueError):
        tags.normalize(tag)
