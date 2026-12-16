"""Kora sandbox deposits for verified, explicitly bound sandbox accounts."""
import hmac
import json
import re
from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app.services import kora_accounts as ka
from app.services import kora_payouts as kp
from app.api import rules
from app.api.checkout import wallet_review
from app.core.config import settings
from app.core.database import get_db
from app.models import Notification, SalaryAccount, SalaryPayment
from app.services.execution import execute_split
from app.services.salary import _post_confirmed

router = APIRouter()
BASE = ka.BASE
PROVIDER = ka.PROVIDER


def binding():
    if (settings.KORA_SANDBOX_ENABLED and settings.KORA_SECRET_KEY.startswith("sk_test_")
            and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", settings.KORA_ACCOUNT_REFERENCE)):
        try:
            return UUID(settings.KORA_DEMO_USER_ID)
        except ValueError:
            pass
    raise HTTPException(503, "Kora sandbox unavailable")


def fetch(path):
    ka.validate_config()
    try:
        response = httpx.get(BASE + path, timeout=10, follow_redirects=False,
                             headers={"Authorization": "Bearer " + settings.KORA_SECRET_KEY})
        response.raise_for_status()
        body = json.loads(response.content, parse_float=Decimal)
        if body["status"] is True and isinstance(body["data"], dict):
            return body["data"]
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        pass
    raise HTTPException(503, "Kora verification unavailable")


def kobo(value):
    if not re.fullmatch(r"[0-9]{1,8}(?:[.][0-9]{1,2})?", str(value)):
        raise HTTPException(400, "Invalid amount")
    total = int(Decimal(str(value)) * 100)
    if not 10000 <= total <= 1000000000:
        raise HTTPException(400, "Outside sandbox limits")
    return total


def reconcile(db, ref, event=None):
    ka.validate_config()
    if not isinstance(ref, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,180}", ref):
        raise HTTPException(400, "Invalid charge reference")
    charge = fetch("charges/" + ref)
    account = charge.get("virtual_bank_account")
    if (charge.get("reference") != ref or charge.get("status") != "success"
            or charge.get("currency") != "NGN" or not isinstance(account, dict)
            or not isinstance(account.get("account_reference"), str) or not account["account_reference"]
            or not account.get("account_number")):
        raise HTTPException(409, "Charge or account mismatch")
    total = kobo(charge.get("amount_paid"))
    if kobo(charge.get("amount")) != total:
        raise HTTPException(409, "Charge amount mismatch")
    if event is not None:
        target = event["virtual_bank_account_details"]["virtual_bank_account"]
        if (target.get("account_reference") != account["account_reference"]
                or target.get("account_number") != account["account_number"]
                or kobo(event.get("amount")) != total):
            raise HTTPException(409, "Event mismatch")
    with db.begin():
        account_ref = account["account_reference"]
        if account_ref == settings.KORA_ACCOUNT_REFERENCE and not re.fullmatch(r"ps-[0-9a-f]{32}", account_ref):
            uid = binding()
        else:
            uid = db.scalar(select(SalaryAccount.user_id).where(
                SalaryAccount.provider == PROVIDER, SalaryAccount.provider_reference == account_ref))
            if not uid:
                raise HTTPException(409, "Unbound Kora account")
        rules.lock(db, uid)
        bound = db.scalar(select(SalaryAccount).where(SalaryAccount.user_id == uid))
        if not bound or (bound.provider == PROVIDER and (
                bound.provider_reference != account_ref or bound.account_number != account["account_number"])):
            raise HTTPException(409, "Kora destination mismatch")
        prior = db.scalar(select(SalaryPayment).where(
            SalaryPayment.provider == PROVIDER, SalaryPayment.payment_reference == ref))
        if prior:
            if (prior.amount_kobo != total or
                    db.get(SalaryAccount, prior.salary_account_id).user_id != uid):
                raise HTTPException(409, "Conflicting payment")
            return {"result": "duplicate"}
        review = wallet_review(db, uid, total, kora=True)
        salary = db.get(SalaryAccount, review["account"])
        payment = _post_confirmed(db, salary, PROVIDER, ref, total)
        db.add(Notification(user_id=uid, event_id=payment.id, kind="salary_received",
                            message="Kora sandbox salary received."))
        execute_split(db, owner=uid, payment_id=payment.id, trigger="automatic")
    return {"result": "split_recorded"}


@router.post("/webhooks/kora")
async def receive(request: Request, db=Depends(get_db)):
    ka.validate_config()
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 262144:
            raise HTTPException(413, "Event too large")
        raw.extend(chunk)
    try:
        body = json.loads(raw)
        data = body["data"]
        if not isinstance(data, dict):
            raise ValueError
        signed = json.dumps(data, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    except (KeyError, TypeError, ValueError, RecursionError):
        raise HTTPException(400, "Malformed event") from None
    signature = hmac.digest(settings.KORA_SECRET_KEY.encode(), signed, "sha256").hex()
    if not hmac.compare_digest(signature.encode(), request.headers.get("x-korapay-signature", "").encode()):
        raise HTTPException(401, "Invalid signature")
    if body.get("event") in ("transfer.success", "transfer.failed", "transfer.reversed"):
        if not settings.KORA_PAYOUTS_ENABLED:
            return {"result": "ignored"}
        return await run_in_threadpool(kp.notification, data)
    if body.get("event") != "charge.success":
        return {"result": "ignored"}
    if str(data.get("reference")).startswith("psbank-"):
        from app.services import bank_deposits
        return await run_in_threadpool(bank_deposits.reconcile, db, data["reference"])
    details = data.get("virtual_bank_account_details")
    target = details.get("virtual_bank_account") if isinstance(details, dict) else None
    if (not isinstance(target, dict) or data.get("status") != "success"
            or data.get("currency") != "NGN"
            or not isinstance(target.get("account_reference"), str)
            or not target["account_reference"]
            or (target["account_reference"] != settings.KORA_ACCOUNT_REFERENCE
                and not re.fullmatch(r"ps-[0-9a-f]{32}", target["account_reference"]))):
        return {"result": "ignored"}
    return await run_in_threadpool(reconcile, db, data.get("reference"), data)
