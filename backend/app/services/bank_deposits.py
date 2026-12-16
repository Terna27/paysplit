"""Kora sandbox bank transfers. Never create a salary payment or run split rules."""
import os
import re

from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.models import LedgerEntry, Notification, PayTag
from app.models.paytag import BankDeposit
from app.services import kora_accounts as ka
from app.services.ledger import post
from app.services.personal_money import _accounts, _lock


def enabled():
    return os.getenv("PERSONAL_BANK_SANDBOX") == "enabled"


def validate():
    if not enabled():
        raise HTTPException(404, "Bank transfer testing disabled")
    ka.validate_config()


def reference(request):
    return "psbank-" + request.hex


def pending(db, uid):
    return db.scalar(select(BankDeposit.id).where(
        BankDeposit.user_id == uid, BankDeposit.state == "pending")
        .order_by(BankDeposit.created.desc()).limit(1))


def submit(request, amount, email):
    validate()
    try:
        response = httpx.post(ka.BASE + "charges/bank-transfer",
            headers={"Authorization": "Bearer " + settings.KORA_SECRET_KEY},
            json={"reference": reference(request), "amount": amount // 100,
                  "currency": "NGN", "customer": {"email": email},
                  "merchant_bears_cost": True, "auto_complete": True},
            timeout=15, follow_redirects=False)
        if response.status_code in (400, 401, 403, 404, 422) and response.json().get("status") is False:
            return "rejected"
    except (httpx.HTTPError, ValueError, AttributeError):
        pass
    return "pending"


def result(db, row):
    entry = db.scalar(select(LedgerEntry.id).where(
        LedgerEntry.reference == "bank:" + reference(row.id), LedgerEntry.user_id == row.user_id))
    return dict(status=row.state, transaction_id=entry)


def reconcile(db, ref, owner=None):
    from app.api.kora import fetch, kobo
    validate()
    if not isinstance(ref, str) or not re.fullmatch("psbank-[0-9a-f]{32}", ref):
        raise HTTPException(400, "Invalid bank reference")
    request = UUID(hex=ref[7:])
    with db.begin():
        row = db.get(BankDeposit, request)
        if not row or (owner is not None and row.user_id != owner):
            raise HTTPException(404, "Deposit request not found")
        uid, amount = row.user_id, row.amount_kobo
        if row.state != "pending":
            return result(db, row)
    if str(uid) not in {v.strip() for v in os.getenv("PERSONAL_SANDBOX_USERS", "").split(",")}:
        raise HTTPException(403, "Sandbox user disabled")
    charge = fetch("charges/" + ref)
    if charge.get("reference") != ref or charge.get("currency") != "NGN":
        raise HTTPException(409, "Bank reference or currency mismatch")
    status = charge.get("status")
    if status not in ("failed", "expired", "success"):
        return dict(status="pending")
    if status == "success":
        if (charge.get("virtual_bank_account") or
                charge.get("payment_method", "bank_transfer") != "bank_transfer" or
                any(kobo(charge.get(field)) != amount for field in ("amount", "amount_paid")) or
                (charge.get("amount_accepted") is not None and kobo(charge["amount_accepted"]) != amount)):
            raise HTTPException(409, "Bank payment requires review")
    with db.begin():
        _lock(db, uid)
        row = db.get(BankDeposit, request, with_for_update=True, populate_existing=True)
        if row.state == "pending":
            if status == "success":
                tag = db.get(PayTag, uid)
                if not tag or tag.wallet_id != row.wallet_id:
                    raise HTTPException(409, "Linked wallet changed")
                target, clearing = _accounts(db, uid, row.wallet_id)
                entry = post(db, uid, clearing, target, amount, "bank:" + ref)
                db.add(Notification(user_id=uid, event_id=entry.id, kind="bank_deposit",
                    message=f"Sandbox bank transfer of NGN {amount // 100:,} credited to your wallet."))
                row.state = "completed"
            else:
                row.state = "failed"
        return result(db, row)
