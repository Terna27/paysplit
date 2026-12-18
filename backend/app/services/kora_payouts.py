"""Sandbox only. Verified owners and fixed Kora test destinations only."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
import logging
import re
from uuid import UUID

from fastapi import HTTPException
import httpx
from sqlalchemy import select

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import (KYCVerification, Beneficiary, Payout, PayoutAttempt, SalaryAccount, SalaryPayment, SplitAllocation,
                        SplitExecution)
from app.services import payouts
from app.services.kora_accounts import BASE, PROVIDER

log = logging.getLogger("uvicorn.error")
TEST_BANKS = {"033": "United Bank for Africa", "035": "Wema Bank"}
NUMBER = "0000000000"
TAG = "kora-test:"


def configured():
    return bool(settings.KORA_PAYOUTS_ENABLED and settings.KORA_PRIMARY_ENABLED
                and settings.KORA_SANDBOX_ENABLED and settings.KORA_SECRET_KEY.startswith("sk_test_"))


def enabled(uid):
    return uid is not None and configured()


def verified(db, uid):
    k = KYCVerification
    latest = db.execute(select(k.status, k.liveness_verified).where(k.user_id == uid)
                        .order_by(k.created_at.desc(), k.id.desc()).limit(1)).first()
    return bool(latest and latest.status == "approved" and latest.liveness_verified)


def bound(account):
    if account.provider == PROVIDER and account.provider_reference != settings.KORA_ACCOUNT_REFERENCE:
        return bool(re.fullmatch(r"ps-[0-9a-f]{32}", account.provider_reference or ""))
    return (account.provider in ("hepaid", PROVIDER) and str(account.user_id) == settings.KORA_DEMO_USER_ID
            and bool(settings.KORA_ACCOUNT_REFERENCE))


def allowed(b, uid):
    return bool(b and enabled(uid) and b.user_id == uid and b.is_active and b.is_verified
                and b.bank_code in TEST_BANKS and b.account_number == NUMBER
                and b.provider_reference == TAG + b.bank_code)


def post(uid, path, payload):
    if not enabled(uid):
        raise HTTPException(403, "Sandbox payouts disabled")
    return httpx.post(BASE + path, json=payload, follow_redirects=False, timeout=12,
                      headers={"Authorization": "Bearer " + settings.KORA_SECRET_KEY})


def resolve(uid, code):
    if code not in TEST_BANKS:
        raise HTTPException(422, "Select a Kora test bank")
    try:
        response = post(uid, "misc/banks/resolve", dict(bank=code, account=NUMBER, currency="NGN"))
        response.raise_for_status()
        body = response.json()
        data = body["data"]
        name = data["account_name"]
        if (body["status"] is True and data["bank_code"] == code and data["account_number"] == NUMBER
                and isinstance(name, str) and 0 < len(name.strip()) <= 200):
            return name.strip()
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        pass
    raise HTTPException(422, "Kora could not verify this test account. No beneficiary was saved.")


class Adapter:
    def __init__(self, uid, code, instruction):
        self.uid, self.code, self.expected = uid, code, instruction

    def submit(self, instruction):
        if instruction != self.expected or self.code not in TEST_BANKS or not enabled(self.uid):
            return None
        payload = dict(reference=instruction.reference, destination=dict(
            type="bank_account", currency="NGN", amount=instruction.amount_kobo / 100,
            bank_account=dict(bank=self.code, account=NUMBER),
            customer=dict(name="PaySplit Sandbox", email="paysplit-demo@example.com"),
            narration="PaySplit sandbox allocation"))
        try:
            post(self.uid, "transactions/disburse", payload)
        except httpx.HTTPError:
            pass
        # Acknowledgements and error responses never settle the reservation.
        return self.lookup(instruction.reference)

    def lookup(self, reference):
        from app.api.kora import fetch
        if reference != self.expected.reference or not enabled(self.uid):
            return None
        try:
            data = fetch("transactions/" + reference)
            amount = Decimal(str(data["amount"]))
            if (data["reference"] != reference or data["currency"] != "NGN"
                    or not amount.is_finite() or amount != Decimal(self.expected.amount_kobo)/100):
                return None
            bank = data.get("bank_account") or (data.get("destination") or {}).get("bank_account")
            if bank and (bank.get("bank", bank.get("bank_code")) != self.code or
                         bank.get("account", bank.get("account_number")) != NUMBER):
                return None
            state = {"success": "completed", "failed": "failed", "reversed": "reversed",
                     "pending": "pending", "processing": "pending"}.get(data["status"])
            return payouts.Result(self.expected, state) if state else None
        except (HTTPException, InvalidOperation, KeyError, AttributeError, TypeError, ValueError):
            return None


def handle(sessions, key, lookup_only=False):
    with sessions() as db:
        job, line, profile, account, _, instruction = payouts.locked(db, key)
        payment = db.get(SalaryPayment, db.get(SplitExecution, line.execution_id).payment_id)
        b = db.get(Beneficiary, instruction.beneficiary_id)
        if (payment.provider != PROVIDER or not bound(account) or not allowed(b, profile.id)
                or (lookup_only and job.state not in ("reconcile", "completed"))
                or job.state == "retry"):
            return "ignored"
        if not lookup_only and job.state == "reconcile" and job.version:
            attempt = db.scalar(select(PayoutAttempt).where(
                PayoutAttempt.allocation_id == key, PayoutAttempt.version == job.version))
            if attempt and job.version > 2:
                stamp = attempt.created_at
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                wait = min(3600, 30 * 2 ** min(7, job.version - 2))
                if datetime.now(timezone.utc) < stamp + timedelta(seconds=wait):
                    return "waiting"
        adapter = Adapter(profile.id, b.bank_code, instruction)
    return payouts.process(sessions, key, adapter, check_completed=lookup_only)


def notification(data):
    ref = data.get("reference")
    if not isinstance(ref, str) or not re.fullmatch(r"ps-[0-9a-f]{32}", ref):
        return {"result": "ignored"}
    try:
        return {"result": handle(SessionLocal, UUID(hex=ref[3:]), lookup_only=True)}
    except ValueError:
        return {"result": "ignored"}


def sweep(sessions):
    if not configured():
        return
    with sessions() as db:
        keys = db.scalars(select(Payout.allocation_id)
            .join(SplitAllocation, SplitAllocation.id == Payout.allocation_id)
            .join(SplitExecution, SplitExecution.id == SplitAllocation.execution_id)
            .join(SalaryPayment, SalaryPayment.id == SplitExecution.payment_id)
            .join(SalaryAccount, SalaryAccount.id == SalaryPayment.salary_account_id)
            .where(SalaryPayment.provider == PROVIDER,
                   Payout.state.in_(["queued", "reconcile"]))
            .order_by(Payout.updated_at, Payout.allocation_id)).all()
    for key in keys:
        try:
            status = handle(sessions, key)
            if status not in ("waiting", "busy"):
                log.info("Kora sandbox payout allocation=%s state=%s", key, status)
        except Exception:
            log.error("Kora payout requires review allocation=%s", key)


async def watch():
    while True:
        try:
            await asyncio.to_thread(sweep, SessionLocal)
        except Exception:
            log.error("Kora sandbox payout scan unavailable")
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(app):
    from app.providers.virtual_account import lifespan as original
    async with original(app):
        task = None
        if settings.KORA_PAYOUTS_ENABLED:
            task = asyncio.create_task(watch())
        try:
            yield
        finally:
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
