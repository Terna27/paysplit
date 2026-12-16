"""Explicitly allowlisted sandbox transfers only. Opt-in test bank deposits."""
import hashlib
import hmac
import os
import re
import time
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select

from app.api import auth
from app.core.database import get_db
from app.models import LedgerAccount, LedgerEntry, PayTag, Wallet
from app.services import kora_accounts, paytags
from app.services import bank_deposits as bank
from app.models.paytag import BankDeposit
from app.services.ledger import balance, post
from app.models import SalaryAccount, SalaryPayment, SplitExecution
from app.services.personal_money import _accounts
from app.services.personal_money import _lock


class PrivateRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def wrapped(request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, "Check the submitted details") from None
            except PermissionError:
                raise HTTPException(403, "Check your PIN. After five errors wait 15 minutes.") from None
            except ValueError as exc:
                message = str(exc)
                if message not in {"Insufficient funds", "PayTag unavailable", "Already enrolled",
                                    "Choose a less predictable PIN", "Verification required",
                                    "Six digits required", "Wallet unavailable"}:
                    message = "Check the PayTag, account and transfer details."
                raise HTTPException(409, message) from None
        return wrapped


router = APIRouter(prefix="/wallets/personal", route_class=PrivateRoute, tags=["Sandbox PayTags"])


def access(response: Response, identity=Depends(auth.confirmed_user)):
    response.headers["Cache-Control"] = "private, no-store"
    allowed = {item.strip() for item in os.getenv("PERSONAL_SANDBOX_USERS", "").split(",")}
    raw = os.getenv("PERSONAL_PIN_KEY", "")
    if str(identity[0]) not in allowed or not re.fullmatch("[0-9a-f]{64}", raw):
        raise HTTPException(404, "Personal sandbox unavailable")
    return identity, allowed, bytes.fromhex(raw)


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tag: str = Field(pattern=r"^@?[a-zA-Z][a-zA-Z0-9_]{3,23}$")


class Setup(Body):
    password: SecretStr = Field(min_length=8, max_length=256)
    pin: SecretStr = Field(min_length=6, max_length=6)
    wallet_id: UUID


class Preview(Body):
    amount_kobo: int = Field(strict=True, ge=1, le=100_000_000)


class Payment(Preview):
    pin: SecretStr = Field(min_length=6, max_length=6)
    request_id: UUID
    expires: int = Field(strict=True, gt=0, lt=10**11)
    signature: str = Field(pattern="^[0-9a-f]{64}$")
    confirmed: bool = Field(strict=True)


@router.get("/state")
def state(ctx=Depends(access), db=Depends(get_db)):
    uid = ctx[0][0]
    with db.begin():
        _lock(db, uid)
        tag = db.get(PayTag, uid)
        choices = []
        for wid, name in db.execute(select(Wallet.id, Wallet.name).where(
                Wallet.user_id == uid, Wallet.is_active, Wallet.currency == "NGN")):
            if tag and tag.wallet_id != wid:
                continue
            aid = db.scalar(select(LedgerAccount.id).where(
                LedgerAccount.user_id == uid, LedgerAccount.wallet_id == wid))
            choices.append(dict(id=wid, name=name, kobo=balance(db, uid, aid) if aid else 0))
        if not choices:
            raise ValueError("Wallet unavailable")
        return dict(tag="@"+tag.tag if tag else None, wallets=choices, bank_enabled=bank.enabled(),
                    bank_pending=bank.pending(db, uid) if bank.enabled() else None)


@router.post("/setup")
def setup(body: Setup, ctx=Depends(access), db=Depends(get_db)):
    (uid, email), _, key = ctx
    try:
        user = auth.call("token?grant_type=password", {
            "email": email, "password": body.password.get_secret_value()})
    except HTTPException as exc:
        if exc.status_code == 401:
            raise HTTPException(403, "Check your account password") from None
        raise
    token = user.get("access_token")
    if not token:
        raise HTTPException(403, "Reauthentication failed")
    try:
        if auth.confirmed_user(token)[0] != uid:
            raise HTTPException(403, "Reauthentication failed")
    finally:
        auth.call("logout?scope=local", {}, token=token)
    with db.begin():
        return dict(tag=paytags.enroll(db, uid=uid, wallet=body.wallet_id, tag=body.tag,
                    pin=body.pin.get_secret_value(), pepper=key))


def sign(key, uid, target, amount, request, expires, purpose="peer-v1"):
    text = f"{purpose}|{uid}|{target.user_id}|{target.wallet_id}|{target.tag}|{amount}|{request}|{expires}"
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def target_for(db, tag, allowed):
    target = paytags._find(db, tag)
    if not target or str(target.user_id) not in allowed:
        raise ValueError("Unavailable")
    return target


@router.post("/preview")
def preview(body: Preview, ctx=Depends(access), db=Depends(get_db)):
    (uid, _), allowed, key = ctx
    with db.begin():
        target = target_for(db, body.tag, allowed)
        result = paytags.lookup(db, uid=uid, tag=body.tag)
        request, expires = uuid4(), int(time.time()) + 300
        return dict(**result, request_id=request, expires=expires, amount_kobo=body.amount_kobo,
                    signature=sign(key, uid, target, body.amount_kobo, request, expires))


@router.post("/send")
def send(body: Payment, ctx=Depends(access), db=Depends(get_db)):
    (uid, _), allowed, key = ctx
    with db.begin():
        target = target_for(db, body.tag, allowed)
        expected = sign(key, uid, target, body.amount_kobo, body.request_id, body.expires)
        if not body.confirmed or not hmac.compare_digest(expected, body.signature):
            raise HTTPException(409, "Review these transfer details again.")
        if body.expires <= time.time():
            raise HTTPException(409, "Review expired. Check transfer status before restarting.")
    debit, _ = paytags.send(db, uid=uid, tag=body.tag, amount_kobo=body.amount_kobo,
                            request=body.request_id, pin=body.pin.get_secret_value(), pepper=key)
    return dict(status="completed", transaction_id=debit)


@router.get("/status/{request_id}")
def status(request_id: UUID, ctx=Depends(access), db=Depends(get_db)):
    uid = ctx[0][0]
    _lock(db, uid)
    debit = db.scalar(select(LedgerEntry.id).where(LedgerEntry.user_id == uid,
                      LedgerEntry.reference == f"peer:{uid}:{request_id}:out"))
    return dict(status="completed" if debit else "unconfirmed", transaction_id=debit)


def funding_context(db, uid, tag):
    _lock(db, uid)
    owner = db.scalar(select(PayTag).where(PayTag.user_id == uid).with_for_update())
    if not owner or owner.tag != paytags.normalize(tag):
        raise ValueError("Wallet unavailable")
    paytags._wallet(db, uid, owner.wallet_id)
    account = db.scalar(select(SalaryAccount).where(
        SalaryAccount.user_id == uid, SalaryAccount.status == "active",
        SalaryAccount.currency == "NGN"
    ).with_for_update())
    salary = db.scalar(select(LedgerAccount.id).where(
        LedgerAccount.user_id == uid, LedgerAccount.kind == "salary"))
    if not account:
        raise HTTPException(409, "An active NGN salary account is required.")
    if account.provider == kora_accounts.PROVIDER:
        if not account.account_number:
            raise HTTPException(409, "The Kora salary account setup is incomplete.")
    elif account.provider == "hepaid" and kora_accounts.primary(uid, account):
        # The original demo keeps its HePaid row. This internal ledger move
        # needs the configured Kora binding, not an external bank lookup.
        from app.api.kora import binding
        if binding() != uid:
            raise HTTPException(409, "Demo binding mismatch")
    else:
        raise HTTPException(409, "Salary account is not linked to the Kora sandbox.")
    if not salary:
        raise HTTPException(409, "No salary ledger yet. Confirm a sandbox salary deposit first.")
    return owner, account, salary


def check_available(db, uid, account, salary, amount):
    # Keep deposits awaiting Run Now available to the split engine.
    p = SalaryPayment
    unsplit = select(p.amount_kobo).where(p.salary_account_id == account.id,
        ~select(SplitExecution.id).where(SplitExecution.payment_id == p.id).exists())
    available = balance(db, uid, salary) - sum(db.scalars(unsplit))
    if amount > available:
        raise HTTPException(409, "Insufficient available salary. Deposits awaiting splits are reserved.")
    return available


@router.post("/fund/preview")
def fund_preview(body: Preview, ctx=Depends(access), db=Depends(get_db)):
    (uid, _), _, key = ctx
    with db.begin():
        owner, account, salary = funding_context(db, uid, body.tag)
        available = check_available(db, uid, account, salary, body.amount_kobo)
        request, expires = uuid4(), int(time.time()) + 300
        return dict(tag="@"+owner.tag, amount_kobo=body.amount_kobo, available_kobo=available,
                    request_id=request, expires=expires,
                    signature=sign(key, uid, owner, body.amount_kobo, request, expires,
                                   f"fund-v1:{account.id}:{salary}"))


@router.post("/fund")
def fund(body: Payment, ctx=Depends(access), db=Depends(get_db)):
    (uid, _), _, key = ctx
    ref = f"fund:{uid}:{body.request_id}"
    with db.begin():
        owner, account, salary = funding_context(db, uid, body.tag)
        expected = sign(key, uid, owner, body.amount_kobo, body.request_id, body.expires,
                        f"fund-v1:{account.id}:{salary}")
        if not body.confirmed or not hmac.compare_digest(expected, body.signature):
            raise HTTPException(409, "Review the amount again.")
        if body.expires <= time.time():
            raise HTTPException(409, "Review expired. Check your history before starting again.")
        if paytags.verify_pin(owner, uid, body.pin.get_secret_value(), key):
            if not db.scalar(select(LedgerEntry.id).where(LedgerEntry.reference == ref)):
                check_available(db, uid, account, salary, body.amount_kobo)
            wallet, _ = _accounts(db, uid, owner.wallet_id)
            entry = post(db, uid, salary, wallet, body.amount_kobo, ref)
            return dict(status="completed", transaction_id=entry.id)
    # Allow failed PIN counters to commit.
    raise PermissionError("Transfer unavailable")


@router.get("/fund/status/{request_id}")
def fund_status(request_id: UUID, ctx=Depends(access), db=Depends(get_db)):
    uid = ctx[0][0]
    _lock(db, uid)
    entry = db.scalar(select(LedgerEntry.id).where(
        LedgerEntry.user_id == uid, LedgerEntry.reference == f"fund:{uid}:{request_id}"))
    return dict(status="completed" if entry else "unconfirmed", transaction_id=entry)


@router.post("/bank/preview")
def bank_preview(body: Preview, ctx=Depends(access), db=Depends(get_db)):
    (uid, _), _, key = ctx
    bank.validate()
    if body.amount_kobo < 10000 or body.amount_kobo % 100:
        raise HTTPException(422, "Enter whole naira from ₦100 to ₦1,000,000.")
    with db.begin():
        _lock(db, uid)
        owner = db.get(PayTag, uid)
        if not owner or owner.tag != paytags.normalize(body.tag):
            raise ValueError("Wallet unavailable")
        paytags._wallet(db, uid, owner.wallet_id)
        if bank.pending(db, uid):
            raise HTTPException(409, "A deposit is pending. Refresh to check it.")
        request, expires = uuid4(), int(time.time()) + 300
        return dict(tag="@"+owner.tag, amount_kobo=body.amount_kobo,
                    request_id=request, expires=expires,
                    signature=sign(key, uid, owner, body.amount_kobo, request, expires, "bank-v1"))


@router.post("/bank")
def bank_submit(body: Payment, ctx=Depends(access), db=Depends(get_db)):
    (uid, email), _, key = ctx
    bank.validate()
    with db.begin():
        _lock(db, uid)
        owner = db.get(PayTag, uid, with_for_update=True)
        if not owner or owner.tag != paytags.normalize(body.tag):
            raise ValueError("Wallet unavailable")
        paytags._wallet(db, uid, owner.wallet_id)
        expected = sign(key, uid, owner, body.amount_kobo, body.request_id, body.expires, "bank-v1")
        if not body.confirmed or not hmac.compare_digest(expected, body.signature):
            raise HTTPException(409, "Review the bank deposit again.")
        previous = db.get(BankDeposit, body.request_id)
        if previous and previous.user_id == uid:
            return bank.result(db, previous)
        if body.expires <= time.time() or bank.pending(db, uid):
            raise HTTPException(409, "Refresh and check for a pending deposit before retrying.")
        valid = paytags.verify_pin(owner, uid, body.pin.get_secret_value(), key)
        if valid:
            db.add(BankDeposit(id=body.request_id, user_id=uid, wallet_id=owner.wallet_id,
                   amount_kobo=body.amount_kobo, state="pending", created=int(time.time())))
    if not valid:
        raise PermissionError()
    # Commit the claim before calling Kora. Never repeat an ambiguous POST.
    if bank.submit(body.request_id, body.amount_kobo, email) == "rejected":
        with db.begin():
            row = db.get(BankDeposit, body.request_id, with_for_update=True, populate_existing=True)
            if row.state == "pending":
                row.state = "failed"
            return bank.result(db, row)
    return dict(status="pending")


@router.post("/bank/check/{request_id}")
def bank_check(request_id: UUID, ctx=Depends(access), db=Depends(get_db)):
    return bank.reconcile(db, bank.reference(request_id), ctx[0][0])
