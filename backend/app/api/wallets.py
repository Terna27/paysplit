"""Wallet metadata and ledger-backed NGN balances. All amounts are integer kobo."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError

from app.api.auth import confirmed_user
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
