from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.api.auth import confirmed_user
from app.api.transactions import statement_data
from app.models import LedgerEntry, Profile
from app.services.statement_pdf import money, render_statement
from test_transactions import sample, funded

PATH = "/transactions/statement.pdf"
ALL = "?start=2000-01-01&end=2100-12-31"


def test_download(funded):
    c, uid, engine = funded
    res = c.get(PATH + ALL)
    assert res.status_code == 200 and res.content.startswith(b"%PDF")
    assert res.headers["content-type"] == "application/pdf"
    assert res.headers["cache-control"] == "no-store"
    assert "paysplit-2000-01-01-2100-12-31.pdf" in res.headers["content-disposition"]
    with Session(engine) as db:
        sums, rows = statement_data(db, uid, date(2000,1,1), date(2100,12,31))
    assert sums == dict(opening=0, credits=1000, debits=650, closing=350)
    assert {r["reference"] for r in rows} == {r["reference"] for r in c.get("/transactions").json()}
    assert sum(r["fee_kobo"] or 0 for r in rows) == 20
    assert [r["amount_kobo"] for r in rows if r["status"] == "pending"] == [250]


def test_carry_forward(funded):
    _, uid, engine = funded
    with Session(engine) as db:
        sums, rows = statement_data(db, uid, date(2100,1,1), date(2100,1,1))
    assert not rows and sums == dict(opening=350, credits=0, debits=0, closing=350)


def test_midnight(funded):
    _, uid, engine = funded
    with Session(engine) as db:
        db.query(LedgerEntry).update({"created_at": datetime(2026,1,31,23,tzinfo=timezone.utc)})
        db.commit()
        jan, _ = statement_data(db, uid, date(2026,1,1), date(2026,1,31))
        feb, _ = statement_data(db, uid, date(2026,2,1), date(2026,2,1))
        assert jan["closing"] == feb["opening"] == 0 and feb["closing"] == 350


def test_private(funded):
    c, _, engine = funded
    other = uuid4()
    with Session(engine) as db:
        db.add(Profile(id=other, email="other@example.org", is_active=True))
        db.commit()
        sums, rows = statement_data(db, other, date(2000,1,1), date(2100,12,31))
        assert not rows and not any(sums.values())
    c.app.dependency_overrides[confirmed_user] = lambda: (other, "other@example.org")
    assert c.get(PATH + ALL).content.startswith(b"%PDF")
    del c.app.dependency_overrides[confirmed_user]
    assert c.get(PATH + ALL).status_code == 401


@pytest.mark.parametrize("query", ["", "?start=2026-02-01&end=2026-01-01", "?start=bad&end=2026-01-01"])
def test_bad_range(sample, query):
    assert sample[0].get(PATH + query).status_code == 422


def test_long_statement(funded):
    _, uid, engine = funded
    with Session(engine) as db:
        start, end = date(2000,1,1), date(2100,12,31)
        sums, rows = statement_data(db, uid, start, end)
    pdf = render_statement(start, end, sums, rows * 8)
    assert pdf.count(b"/Type /Page\n") == 3
    assert money(-1) == "-0.01"
