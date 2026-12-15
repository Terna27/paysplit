"""Wallet metadata and ledger-backed NGN balances. All amounts are integer kobo."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError

from app.api.auth import confirmed_user
from app.api.onboarding import read_state, summary
from app.core.config import settings
from app.services.ledger import balance, post
from app.core.database import get_db
from app.models import LedgerAccount, LedgerEntry, Profile, SplitRule, Wallet, WalletCategory

router = APIRouter(prefix="/wallets", tags=["Wallets"])


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    category: Literal["Savings", "Emergency", "Rent", "Bills", "Education", "Travel", "Investment", "Other"]
    target_amount_kobo: int | None = Field(default=None, strict=True, gt=0, le=2**63-1)
    description: str | None = Field(default=None, max_length=500)


def owner(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    uid = identity[0]
    if not db.scalar(select(Profile.is_active).where(Profile.id == uid)):
        raise HTTPException(403, "Active profile required")
    return uid


def find(db, uid, wid):
    wallet = db.scalar(select(Wallet).where(Wallet.id == wid, Wallet.user_id == uid, Wallet.is_active))
    if not wallet:
        raise HTTPException(404, "Wallet not found")
    return wallet


def entries(uid):
    e = LedgerEntry
    for_credit = select(e.credit_id.label("account"), e.amount_kobo.label("amount"),
                        e.debit_id.label("other")).where(e.user_id == uid)
    for_debit = select(e.debit_id, -e.amount_kobo, e.credit_id).where(e.user_id == uid)
    return for_credit.union_all(for_debit).subquery()


def overview(db, uid, wid=None):
    x = entries(uid)
    a = LedgerAccount
    amounts = select(x.c.account, func.sum(x.c.amount).label("balance"),
                     func.sum(case((x.c.amount > 0, x.c.amount), else_=0)).label("credits"),
                     func.sum(case(((x.c.amount < 0) & (a.kind == "salary"), -x.c.amount),
                                   else_=0)).label("returned")).join_from(
                         x, a, (a.id == x.c.other) & (a.user_id == uid)).group_by(x.c.account).subquery()
    query = (select(Wallet, WalletCategory.category, SplitRule.id, amounts.c.balance,
                    amounts.c.credits, amounts.c.returned).select_from(Wallet)
             .outerjoin(WalletCategory, WalletCategory.wallet_id == Wallet.id)
             .outerjoin(SplitRule, SplitRule.wallet_id == Wallet.id)
             .outerjoin(a, (a.wallet_id == Wallet.id) & (a.user_id == uid))
             .outerjoin(amounts, amounts.c.account == a.id)
             .where(Wallet.user_id == uid, Wallet.is_active).order_by(Wallet.created_at, Wallet.id))
    if wid is not None:
        query = query.where(Wallet.id == wid)
    result = []
    for w, category, rule, net, credits, returned in db.execute(query):
        balance = int(net or 0)
        target = w.target_amount_kobo
        result.append(dict(id=w.id, name=w.name, description=w.description, category=category or "Other",
                           currency=w.currency, balance_kobo=balance, target_amount_kobo=target,
                           progress_percent=round(100 * balance / target, 2) if target else None,
                           allocated_kobo=int(credits or 0), returned_to_salary_kobo=int(returned or 0),
                           split_rule_id=rule))
    if wid is None:
        return result
    if not result:
        raise HTTPException(404, "Wallet not found")
    return result[0]


def save(db, uid, body, wid=None):
    if not db.scalar(select(Profile.is_active).where(Profile.id == uid).with_for_update()):
        raise HTTPException(403, "Active profile required")
    wallet = find(db, uid, wid) if wid else Wallet(user_id=uid, currency="NGN", is_active=True)
    for other, name in db.execute(select(Wallet.id, Wallet.name).where(Wallet.user_id == uid)):
        if other != wid and name.casefold() == body.name.casefold():
            raise HTTPException(409, "Wallet name already exists")
    wallet.name = body.name
    wallet.description = body.description
    wallet.target_amount_kobo = body.target_amount_kobo
    try:
        db.add(wallet)
        db.flush()
        key = wallet.id
        db.merge(WalletCategory(wallet_id=key, category=body.category))
        db.flush()
        result = overview(db, uid, key)
        db.commit()
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Wallet conflict") from None


@router.get("")
def list_wallets(uid=Depends(owner), db=Depends(get_db)):
    return overview(db, uid)


@router.post("", status_code=201)
def create_wallet(body: Details, uid=Depends(owner), db=Depends(get_db)):
    return save(db, uid, body)


@router.get("/{wallet_id}")
def wallet_details(wallet_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    return overview(db, uid, wallet_id)


@router.put("/{wallet_id}")
def replace_details(wallet_id: UUID, body: Details, uid=Depends(owner), db=Depends(get_db)):
    return save(db, uid, body, wallet_id)


@router.get("/{wallet_id}/activity")
def activity(wallet_id: UUID, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
             uid=Depends(owner), db=Depends(get_db)):
    find(db, uid, wallet_id)
    e, a = LedgerEntry, LedgerAccount
    query = (select(e, a.id).select_from(e).join(a, (a.id == e.credit_id) | (a.id == e.debit_id))
             .where(e.user_id == uid, a.user_id == uid, a.wallet_id == wallet_id)
             .order_by(e.created_at.desc(), e.id.desc()).limit(limit).offset(offset))
    return [dict(id=row.id, created_at=row.created_at, amount_kobo=row.amount_kobo,
                 direction="credit" if row.credit_id == account else "debit")
            for row, account in db.execute(query)]


class ReturnAmount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount_kobo: int = Field(strict=True, gt=0, le=2**63 - 1)


class ReturnConfirmation(ReturnAmount):
    salary_account_id: UUID
    request_id: UUID
    confirmed: Literal[True]


def return_context(db, uid, wallet_id):
    profile, check, account = read_state(db, uid, lock=True)
    wallet = find(db, uid, wallet_id)
    if not summary(profile, check, account)["kyc_complete"]:
        raise HTTPException(403, "Complete verification first")
    if not account or account.status != "active" or not account.account_number:
        raise HTTPException(409, "Active salary account required")
    if (not settings.WALLET_RETURN_PROVIDER or account.provider != settings.WALLET_RETURN_PROVIDER
            or wallet.currency != "NGN" or account.currency != "NGN"):
        raise HTTPException(403, "Wallet returns unavailable")
    # Only settled wallet credits are spendable. Pending payouts use a separate ledger.
    source = db.scalar(select(LedgerAccount.id).where(
        LedgerAccount.user_id == uid, LedgerAccount.kind == "wallet",
        LedgerAccount.wallet_id == wallet_id))
    target = db.scalar(select(LedgerAccount.id).where(
        LedgerAccount.user_id == uid, LedgerAccount.kind == "salary"))
    if not source or not target:
        raise HTTPException(409, "No available funds")
    return wallet, account, source, target


@router.post("/{wallet_id}/move-to-salary/preview", summary="Preview move to salary account")
def preview_return(wallet_id: UUID, body: ReturnAmount, uid=Depends(owner), db=Depends(get_db)):
    wallet, account, source, _ = return_context(db, uid, wallet_id)
    available = balance(db, uid, source)
    if body.amount_kobo > available:
        raise HTTPException(409, "Insufficient funds")
    from app.services.kora_accounts import destination
    number, bank, _ = destination(account)
    return dict(wallet_id=wallet.id, wallet_name=wallet.name, available_kobo=available,
                salary_account_id=account.id, bank_name=bank,
                account_number="******" + number[-4:],
                currency="NGN", amount_kobo=body.amount_kobo, fee_kobo=0)


@router.post("/{wallet_id}/move-to-salary", summary="Move to Salary Account")
def move_to_salary(wallet_id: UUID, body: ReturnConfirmation, uid=Depends(owner), db=Depends(get_db)):
    """Use one request_id per confirmed movement. Reuse it on retries."""
    _, account, source, target = return_context(db, uid, wallet_id)
    if account.id != body.salary_account_id:
        raise HTTPException(409, "Review destination again")
    try:
        entry = post(db, uid, source, target, body.amount_kobo,
                     f"wallet-return:{uid}:{body.request_id}")
        result = dict(transaction_id=entry.id, status="completed", amount_kobo=entry.amount_kobo,
                      currency="NGN", fee_kobo=0)
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from None
