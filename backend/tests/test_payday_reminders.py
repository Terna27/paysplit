from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.api.auth import confirmed_user
from app.api.notifications import router
from app.models import Profile, Notification
from app.payday_reminders import check, schedule
from test_transactions import sample


def test_schedule():
    assert schedule(31, 1, date(2028, 2, 1)) == (date(2028, 2, 29), date(2028, 2, 28))
    assert schedule(1, 2, date(2026, 12, 30)) == (date(2027, 1, 1), date(2026, 12, 30))
    assert schedule(25, 2, date(2026, 12, 24))[0] == date(2027, 1, 25)
    assert schedule(None, 2, date.today()) is None


@pytest.mark.parametrize("bad", [True, 0, 8, "1", 1.5])
def test_invalid(sample, bad):
    client = sample[0]
    client.app.include_router(router)
    assert client.put("/notifications/preferences", json={"payday_days_before": bad}).status_code == 422


def test_reminder(sample):
    client, uid, engine = sample
    client.app.include_router(router)
    path = "/notifications/preferences"
    off = {"payday_days_before": None}
    on = {"payday_days_before": 1}
    today = date(2026, 12, 24)
    with Session(engine) as db:
        db.get(Profile, uid).expected_salary_day = 25
        db.commit()
        assert "disabled" in check(db, uid, today, True)
    assert client.get(path).json() == off
    assert client.put(path, json=on).json() == on
    assert client.get(path).json() == on
    with Session(engine) as db:
        assert "No changes" in check(db, uid, today)
        assert "No changes" in check(db, uid, date(2026, 12, 23), True)
        assert db.query(Notification).count() == 0
        assert "created" in check(db, uid, today, True)
        db.commit()
        assert "Already" in check(db, uid, today, True)
    assert client.put(path, json=off).json() == off
    with Session(engine) as db:
        assert "disabled" in check(db, uid, date(2027, 1, 24), True)
    assert client.get("/notifications").json()["unread_count"] == 1


def test_private_preferences(sample):
    client, uid, engine = sample
    client.app.include_router(router)
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, is_active=True, email="other@example.org"))
        db.commit()
    path = "/notifications/preferences"
    assert client.put(path, json={"payday_days_before": 3}).status_code == 200
    client.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    assert client.get(path).json() == {"payday_days_before": None}
