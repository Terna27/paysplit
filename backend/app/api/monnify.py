"""Opt-in sandbox collections only. No test-credit or signature bypass route."""
import hmac
import json
import re
from decimal import Decimal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_db
from app.models import Notification, SalaryAccount, SalaryPayment
from app.services.salary import record_confirmed_salary
from app.services.execution import execute_split

router = APIRouter()
BASE = "https://sandbox.monnify.com"


def amount(value):
    if not re.fullmatch(r"[0-9]{1,16}(?:[.][0-9]{1,2})?", str(value)):
        raise ValueError
    result = int(Decimal(str(value)) * 100)
    if result <= 0:
        raise ValueError
    return result


def query(ref):
    with httpx.Client(base_url=BASE, timeout=10, follow_redirects=False) as client:
        auth = client.post("/api/v1/auth/login", auth=(settings.MONNIFY_API_KEY,
                                                       settings.MONNIFY_SECRET_KEY))
        auth.raise_for_status()
        token = auth.json()["responseBody"]["accessToken"]
        result = client.get("/api/v2/merchant/transactions/query",
                            params={"transactionReference": ref},
                            headers={"Authorization": f"Bearer {token}"})
        result.raise_for_status()
        payload = json.loads(result.content, parse_float=Decimal)
        if payload["requestSuccessful"] is not True:
            raise ValueError
        return payload["responseBody"]


def process(db, data):
    try:
        ref = data["transactionReference"]
        card = data.get("paymentMethod") == "CARD"
        account_ref = "card" if card else data["product"]["reference"]
        payment_ref = data["paymentReference"]
        if not all(isinstance(x, str) and 0 < len(x.strip()) <= 180
                   for x in (ref, account_ref, payment_ref)):
            raise ValueError
        total = amount(data["amountPaid"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Invalid credit") from None
    try:
        verified = query(ref)
        matches = (verified["transactionReference"] == ref
                   and verified["paymentReference"] == payment_ref
                   and verified["paymentStatus"] == "PAID"
                   and verified.get("currencyCode", verified.get("currency")) == "NGN"
                   and verified.get("currency", "NGN") == "NGN"
                   and amount(verified["amountPaid"]) == total)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Unable to verify sandbox payment") from None
    if not matches:
        raise HTTPException(409, "Payment mismatch")
    try:
        if card:
            from app.api.checkout import settle
            if verified.get("paymentMethod") != "CARD":
                raise ValueError
            return settle(db, payment_ref, ref, total)
        with db.begin():
            account = db.scalar(select(SalaryAccount).where(
                SalaryAccount.provider == "monnify",
                SalaryAccount.provider_reference == account_ref,
                SalaryAccount.status == "active").with_for_update())
            if account is None:
                raise ValueError
            existing = db.scalar(select(SalaryPayment).where(
                SalaryPayment.provider == "monnify", SalaryPayment.payment_reference == ref))
            payment = record_confirmed_salary(db, provider="monnify",
                collection_reference=account_ref, payment_reference=ref,
                amount_kobo=total, currency="NGN")
            if existing:
                return {"result": "duplicate"}
            owner = account.user_id
            db.add(Notification(user_id=owner, event_id=payment.id, kind="salary_received",
                                message="Sandbox salary received."))
            execute_split(db, owner=owner, payment_id=payment.id, trigger="automatic")
        return {"result": "split_recorded"}
    except ValueError:
        raise HTTPException(409, "Credit requires reconciliation") from None


@router.post("/webhooks/monnify")
async def receive(request: Request, db=Depends(get_db)):
    if not (settings.MONNIFY_SANDBOX_ENABLED and settings.MONNIFY_SECRET_KEY
            and settings.MONNIFY_API_KEY):
        raise HTTPException(503, "Sandbox disabled")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 262144:
            raise HTTPException(413, "Event too large")
        raw.extend(chunk)
    expected = hmac.digest(settings.MONNIFY_SECRET_KEY.encode(), raw, "sha512").hex()
    if not hmac.compare_digest(expected.encode(), request.headers.get("monnify-signature", "").encode()):
        raise HTTPException(401, "Invalid signature")
    try:
        event = json.loads(raw, parse_float=Decimal)
        if event["eventType"] != "SUCCESSFUL_TRANSACTION":
            return {"result": "ignored"}
        data = event["eventData"]
        if data["paymentStatus"] != "PAID" or data["currency"] != "NGN":
            return {"result": "ignored"}
        if data["paymentMethod"] == "CARD":
            if not str(data.get("paymentReference")).startswith("ps-"):
                return {"result": "ignored"}
        elif data["paymentMethod"] != "ACCOUNT_TRANSFER" or data["product"]["type"] != "RESERVED_ACCOUNT":
            return {"result": "ignored"}
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Malformed event") from None
    return await run_in_threadpool(process, db, data)
