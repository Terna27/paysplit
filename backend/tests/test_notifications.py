from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.api.auth import confirmed_user
from app.api.notifications import router
from app.api.hepaid import book
from app.models import Notification, Profile, SalaryAccount
from app.providers.hepaid import Deposit
from test_execution import setup, approve
from test_transactions import sample, funded


def test_private_inbox(funded):
    c, uid, engine = funded
    c.app.include_router(router)
    res = c.get("/notifications")
    assert res.headers["cache-control"] == "no-store"
    row, = res.json()["items"]
    assert row["kind"] == "split_pending" and "user_id" not in row
    path = "/notifications/" + row["id"] + "/read"
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.commit()
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    assert c.get("/notifications").json() == {"items": [], "unread_count": 0}
    assert c.put(path).status_code == 404


def test_read_once(funded):
    c = funded[0]
    c.app.include_router(router)
    result = c.get("/notifications").json()
    assert result["unread_count"] == 1
    path = "/notifications/" + result["items"][0]["id"] + "/read"
    first = c.put(path).json()
    assert first["read_at"] and c.put(path).json() == first
    assert c.get("/notifications?unread_only=true").json() == {"items": [], "unread_count": 0}
    assert c.get("/notifications").json()["items"] == [first]
    assert c.get("/notifications?limit=101").status_code == 422


@pytest.mark.parametrize("verified", [True, False])
def test_payment_alert_replay(setup, verified):
    db, owner, _ = setup
    db.query(SalaryAccount).one().provider = "hepaid"
    if verified:
        approve(db, owner)
    db.commit()
    event = Deposit("hp-payment", "acct", 1000, 20)
    book(db, event)
    book(db, event)
    assert sorted(n.kind for n in db.query(Notification)) == [
        "salary_received", "split_pending" if verified else "split_review"]

