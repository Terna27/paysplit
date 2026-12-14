from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.api.notifications import router
from app.monthly_summary import previous_month, publish, report
from app.models import Notification, SalaryPayment, SplitAllocation, SplitExecution
from test_transactions import sample, funded

START = datetime(2026, 11, 30, 23, tzinfo=timezone.utc)
END = datetime(2026, 12, 31, 23, tzinfo=timezone.utc)


def test_empty(sample):
    c, uid, engine = sample
    c.app.include_router(router)
    path = "/notifications/monthly-summary?month="
    assert c.get(path + "2026-13").status_code == 422
    assert c.get(path + "2026-12").json()["split_count"] == 0
    with Session(engine) as db:
        assert publish(db, uid, END).startswith("No activity")


def test_boundaries(funded):
    c, uid, engine = funded
    c.app.include_router(router)
    assert previous_month(END) == "2026-12"
    with Session(engine) as db:
        db.query(SalaryPayment).one().recorded_at = START
        db.query(SplitExecution).one().created_at = END
        db.commit()
        assert report(db, uid, "2026-11")["salary_received_kobo"] == 0
        assert report(db, uid, "2026-12")["split_count"] == 0
        assert report(db, uid, "2027-01")["split_count"] == 1
        assert report(db, uuid4(), "2027-01")["split_count"] == 0
    res = c.get("/notifications/monthly-summary?month=2026-12")
    assert res.json()["salary_received_kobo"] == 1000
    assert res.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("state,key", [("pending","pending"), ("retrying","pending"),
    ("failed","failed"), ("reversed","reversed"), ("completed","beneficiary_paid")])
def test_status(funded, state, key):
    _, uid, engine = funded
    with Session(engine) as db:
        db.query(SplitExecution).one().created_at = START
        db.query(SplitAllocation).filter_by(status="pending").one().status = state
        db.commit()
        result = report(db, uid, "2026-12")
        assert result["wallet_credits_kobo"] == 400
        assert result[key + "_kobo"] == 250
        assert result["beneficiary_paid_kobo"] == (250 if state == "completed" else 0)


def test_once(funded):
    _, uid, engine = funded
    with Session(engine) as db:
        db.query(SplitExecution).one().created_at = START
        db.commit()
        assert publish(db, uid, END) == "Monthly notification recorded"
        db.commit()
        assert publish(db, uid, END) == "Already recorded"
        assert db.query(Notification).filter_by(kind="monthly_summary").count() == 1
