from app.models import Notification
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from app.core.config import settings
from app.core.database import get_db
from app.models import SalaryAccount
from app.providers.hepaid import InvalidSignature, parse_delivery
from app.services.execution import execute_split
from app.services.salary import record_confirmed_salary
from app.models import HePaidReceipt

router = APIRouter()


def book(db, deposit):
    with db.begin():
        payment = record_confirmed_salary(db, provider="hepaid", collection_reference=deposit.account_id,
                  payment_reference=deposit.reference, amount_kobo=deposit.gross-deposit.fee, currency="NGN")
        receipt = db.get(HePaidReceipt, payment.id)
        if receipt:
            if (receipt.gross_kobo, receipt.fee_kobo) != (deposit.gross, deposit.fee):
                raise ValueError("Conflicting receipt")
            return {"result": receipt.outcome}
        receipt = HePaidReceipt(payment_id=payment.id, gross_kobo=deposit.gross, fee_kobo=deposit.fee,
                                outcome="recorded")
        db.add(receipt)
        owner = db.scalar(select(SalaryAccount.user_id).where(SalaryAccount.id == payment.salary_account_id))
        db.add(Notification(user_id=owner, event_id=payment.id, kind="salary_received",
                            message="Your salary payment has been received."))
        try:
            with db.begin_nested():
                execute_split(db, owner=owner, payment_id=payment.id, trigger="automatic")
        except ValueError as error:
            # The deposit remains available for manual review when split rules or KYC block execution.
            receipt.outcome = "requires_review"
            receipt.reason = str(error)[:200]
            db.add(Notification(user_id=owner, event_id=payment.id, kind="split_review",
                                message="Your salary split needs review. Check your split history."))
        else:
            receipt.outcome = "split_recorded"
        result = {"result": receipt.outcome}
    return result


@router.post("/webhooks/hepaid")
async def receive(request: Request, db=Depends(get_db)):
    secret = settings.HEPAID_TEST_WEBHOOK_SECRET
    if not secret.startswith("whsec_"):
        raise HTTPException(503, "Webhook configuration required")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 262144:
            raise HTTPException(413, "Event too large")
        body.extend(chunk)
    try:
        deposit = parse_delivery(bytes(body), request.headers.get("HePaid-Signature", ""), secret)
    except InvalidSignature:
        raise HTTPException(401, "Invalid signature")
    except (TypeError, KeyError, ValueError):
        raise HTTPException(400, "Invalid test event")
    if deposit is None:
        return {"result": "acknowledged"}
    try:
        return await run_in_threadpool(book, db, deposit)
    except ValueError:
        raise HTTPException(409, "Credit requires reconciliation")
