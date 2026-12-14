"""Exercise the signed webhook and customer views using in-memory SQLite."""
import csv
from io import StringIO

from sqlalchemy.orm import Session

from app.api import dashboard, hepaid
from app.models import KYCVerification, SalaryAccount, SplitRule, Wallet
from test_hepaid import SECRET, deliver
from test_transactions import sample


def test_salary_flow_and_replay(sample, monkeypatch):
    client, uid, engine = sample
    client.app.include_router(hepaid.router)
    client.app.include_router(dashboard.router)
    monkeypatch.setattr(hepaid.settings, "HEPAID_TEST_WEBHOOK_SECRET", SECRET)
    with Session(engine) as db:
        rent = Wallet(user_id=uid, name="Rent")
        emergency = Wallet(user_id=uid, name="Emergency")
        db.add_all([
            rent, emergency,
            SalaryAccount(user_id=uid, provider="hepaid", provider_reference="acct",
                          account_number="0123456789", status="active"),
            KYCVerification(user_id=uid, provider="test", verification_type="nin",
                            status="approved", liveness_verified=True),
        ])
        db.flush()
        db.add_all([
            SplitRule(wallet_id=rent.id, name="Rent", priority=1, fixed_kobo=3000000),
            SplitRule(wallet_id=emergency.id, name="Emergency", priority=2, fixed_kobo=2000000),
        ])
        db.commit()

    event = {
        "type": "virtual_account.credited", "id": "evt", "mode": "Test",
        "data": {
            "transaction": {
                "mode": "Test", "status": "Succeeded", "source": "VirtualAccount",
                "currency": "NGN", "virtualAccountId": "acct", "reference": "txn",
                "amount": 10000000, "fee": 0,
            },
            "virtualAccount": {"mode": "Test", "currency": "NGN", "id": "acct"},
        },
    }
    assert client.get("/transactions").json() == []
    for attempt in range(2):
        response = deliver(client, event)
        assert response.status_code == 200, response.text
        assert response.json()["result"] == "split_recorded"
        data = client.get("/dashboard").json()
        assert data["salary_balance_kobo"] == 5000000
        assert data["total_wallet_balance_kobo"] == 5000000
        assert {w["name"]: w["balance_kobo"] for w in data["wallets"]} == {
            "Rent": 3000000, "Emergency": 2000000,
        }
        assert len(data["recent_splits"]) == 1
        rows = client.get("/transactions").json()
        assert len(rows) == 3
        ids = {r["id"] for r in rows}
        assert len(ids) == 3
        if attempt == 0:
            original = ids
        else:
            assert ids == original
        assert {r["id"] for r in data["recent_transactions"]} == ids

    for row in rows:
        path = "/transactions/" + row["id"]
        assert client.get(path).json() == row
        pdf = client.get(path + "/receipt")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    statement = client.get("/transactions/statement?start=2000-01-01&end=2100-12-31")
    assert statement.status_code == 200
    entries = [r for r in csv.DictReader(StringIO(statement.text)) if r["row_type"] != "subtotal"]
    assert sorted((r["reference"], int(r["amount_kobo"])) for r in entries) == sorted(
        (r["reference"], r["amount_kobo"]) for r in rows
    )
