"""Reviewed admin sandbox deposits and legacy Monnify card settlement."""
import hashlib
import json
from urllib.parse import urlsplit
from uuid import UUID
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.services import kora_accounts as ka
from app.services import kora_payouts as kp
from app.api import rules
from app.core.config import settings
from app.models import Profile, SandboxCheckout, SalaryAccount, Notification
from app.services.salary import _post_confirmed
from app.services.execution import execute_split


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_kobo: int = Field(strict=True, ge=100, le=100_000_000, multiple_of=100)


class Confirm(Review):
    request_id: UUID
    review: str
    provider: str = "monnify"
    confirmed: bool = Field(strict=True)


def eligible(uid):
    return bool(settings.MONNIFY_SANDBOX_ENABLED and settings.MONNIFY_SECRET_KEY
                and settings.MONNIFY_API_KEY and settings.MONNIFY_CONTRACT_CODE
                and settings.MONNIFY_DEMO_USER_ID == str(uid))


def review(db, uid, total):
    row = db.scalar(select(SalaryAccount).where(SalaryAccount.user_id == uid))
    if ka.primary(uid, row):
        ka.validate_config()
        if total < 10000:
            raise HTTPException(422, "Minimum Kora deposit is NGN 100")
        info = wallet_review(db, uid, total, kora=True)
        number, bank, _ = ka.destination(row)
        info["provider"] = "kora"
        info["review"] = hashlib.sha256(
            f"kora:{uid}:{number}:{bank}:{info['review']}".encode()).hexdigest()
        return info
    if not eligible(uid):
        raise HTTPException(403, "Sandbox checkout unavailable")
    return wallet_review(db, uid, total)


def wallet_review(db, uid, total, *, kora=False):
    from app.api.operations import customers, card
    row = db.execute(customers().where(Profile.id == uid)).one_or_none()
    if not row or card(*row, display=False)["blocked_reason"] or row[2].currency != "NGN":
        raise HTTPException(409, "An active verified demo salary account is required")
    rows = [r for r in db.execute(rules.query(uid)) if r[0].active]
    if any(r[2] and not (kora and kp.allowed(r[2], uid)) for r in rows):
        raise HTTPException(409, "Use verified Kora test beneficiaries or wallet rules")
    active = [rules.describe(r, None) for r in rows]
    if not active:
        raise HTTPException(409, "Activate a split rule before checkout")
    if any(r["blocked_reason"] for r in active):
        raise HTTPException(409, "Check active split destinations")
    plan = rules.simulate(rules.Simulation(salary_kobo=total), uid, db)
    amounts = {a.destination: a.planned_kobo for a in plan.allocations}
    for item in active:
        key = ("wallet:" + str(item["wallet_id"]) if item["wallet_id"] else
               "beneficiary:" + str(item["beneficiary_id"]))
        item["planned"] = amounts[key]
    data = dict(account=row[2].id, amount=total, rules=active, remaining=plan.remaining_kobo)
    data["review"] = hashlib.sha256(json.dumps(data, default=str, sort_keys=True).encode()).hexdigest()
    return data


def initialize(order):
    reference = "ps-" + order.id.hex
    with httpx.Client(base_url="https://sandbox.monnify.com", timeout=15) as client:
        auth = client.post("/api/v1/auth/login", auth=(settings.MONNIFY_API_KEY, settings.MONNIFY_SECRET_KEY))
        auth.raise_for_status()
        token = auth.json()["responseBody"]["accessToken"]
        response = client.post("/api/v1/merchant/transactions/init-transaction",
            headers={"Authorization": "Bearer " + token}, json={
            "amount": order.amount_kobo // 100, "currencyCode": "NGN",
            "customerName": "PaySplit Demo", "customerEmail": "sandbox@example.com",
            "paymentReference": reference, "paymentDescription": "PaySplit sandbox salary",
            "contractCode": settings.MONNIFY_CONTRACT_CODE, "paymentMethods": ["CARD"],
            "redirectUrl": "https://paysplit-edx.pages.dev/admin/salary-payments"})
        response.raise_for_status()
        result = response.json()
        data = result["responseBody"]
        url = urlsplit(data["checkoutUrl"])
        if (result["requestSuccessful"] is not True or data["paymentReference"] != reference
                or url.scheme != "https" or url.netloc != "sandbox.sdk.monnify.com"
                or not url.path.startswith("/checkout/") or not data["transactionReference"]
                or len(data["transactionReference"]) > 180):
            raise ValueError
        return data["transactionReference"], data["checkoutUrl"]


def start(db, uid, actor, body):
    rules.lock(db, uid)
    info = review(db, uid, body.amount_kobo)
    if (not body.confirmed or info["review"] != body.review
            or info.get("provider", "monnify") != body.provider):
        raise HTTPException(409, "Review the current rules again")
    order = SandboxCheckout(id=body.request_id, actor=actor, account_id=info["account"],
                            amount_kobo=body.amount_kobo)
    if body.provider == "kora":
        account = db.get(SalaryAccount, info["account"])
        number, _, _ = ka.destination(account, fresh=True)
        if number != ka.destination(account)[0]:
            raise HTTPException(409, "Account changed. Review again.")
        order.transaction = "kora-request-" + body.request_id.hex
    db.add(order)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Request already submitted. Check salary payments first.") from None
    if body.provider == "kora":
        return ka.simulate(number, body.amount_kobo)
    try:
        txn, url = initialize(order)
        order.transaction = txn
        db.commit()
    except (httpx.HTTPError, KeyError, TypeError, ValueError, IntegrityError):
        db.rollback()
        raise HTTPException(502, "Checkout uncertain. Check Monnify before retrying.") from None
    return {"url": url, "reference": txn}


def settle(db, payment_ref, ref, total):
    try:
        key = UUID(hex=payment_ref[3:])
    except ValueError:
        raise HTTPException(400, "Invalid checkout reference") from None
    with db.begin():
        order = db.get(SandboxCheckout, key, with_for_update=True)
        if (not order or payment_ref != "ps-" + key.hex or order.transaction != ref
                or order.amount_kobo != total):
            raise HTTPException(409, "Unmatched sandbox checkout")
        if order.payment_id:
            return {"result": "duplicate"}
        account = db.get(SalaryAccount, order.account_id)
        uid = account.user_id
        rules.lock(db, uid)
        if not eligible(uid):
            raise HTTPException(403, "Monnify checkout unavailable")
        wallet_review(db, uid, total)
        payment = _post_confirmed(db, account, "monnify_card_test", ref, total)
        order.payment_id = payment.id
        db.add(Notification(user_id=uid, event_id=payment.id, kind="salary_received",
                            message="Sandbox test-card salary received."))
        execute_split(db, owner=uid, payment_id=payment.id, trigger="automatic")
    return {"result": "split_recorded"}
