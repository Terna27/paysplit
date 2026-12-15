"""NGN dashboard. Expected dates never book a deposit or start an execution."""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api import rules, split_history, wallets
from app.api.onboarding import read_state, summary
from app.core.database import get_db
from app.models import LedgerAccount, LedgerEntry, SalaryAccount, SalaryPayment, SplitAllocation, SplitExecution
from app.services import kora_accounts as ka
from app.services.ledger import balance

router = APIRouter(tags=["Dashboard"])
WAT = timezone(timedelta(hours=1), "WAT")


class Payday(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: int | None = Field(..., strict=True, ge=1, le=31)


def next_date(day, today):
    if day is None:
        return None
    last = monthrange(today.year, today.month)[1]
    due = today.replace(day=min(day, last))
    if due >= today:
        return due
    following = today.replace(day=last) + timedelta(days=1)
    return following.replace(day=min(day, monthrange(following.year, following.month)[1]))


@router.put("/settings/payday")
def set_payday(body: Payday, uid=Depends(wallets.owner), db=Depends(get_db)):
    """Set the monthly salary day or clear it with null."""
    profile, _, _ = read_state(db, uid, lock=True)
    profile.expected_salary_day = body.day
    db.commit()
    return dict(expected_salary_day=body.day,
                next_expected_salary_date=next_date(body.day, datetime.now(WAT).date()))


def activity(db, account_id, start, now):
    p, a, e = SalaryPayment, SplitAllocation, SplitExecution
    deposits = select(p).where(p.salary_account_id == account_id)
    incoming = db.scalar(select(func.sum(p.amount_kobo)).where(
        p.salary_account_id == account_id, p.recorded_at >= start, p.recorded_at <= now))
    splits = (select(a, e.created_at).select_from(a).join(e, a.execution_id == e.id)
              .join(p, e.payment_id == p.id).where(p.salary_account_id == account_id,
                                                    a.allocated_kobo > 0))
    totals = splits.with_only_columns(a.status, func.sum(a.allocated_kobo)).where(
        e.created_at >= start, e.created_at <= now).group_by(a.status)
    amounts = dict(db.execute(totals).all())
    recent = []
    for pay in db.scalars(deposits.order_by(p.recorded_at.desc(), p.id.desc()).limit(5)):
        recent.append(dict(id=pay.id, kind="salary", amount_kobo=pay.amount_kobo,
                           status="confirmed", recorded_at=pay.recorded_at))
    for line, stamp in db.execute(splits.order_by(e.created_at.desc(), a.id.desc()).limit(5)):
        recent.append(dict(id=line.id, kind=line.destination.partition(":")[0],
                           amount_kobo=line.allocated_kobo, status=line.status, recorded_at=stamp))
    if account_id:
        owner_id = select(SalaryAccount.user_id).where(SalaryAccount.id == account_id).scalar_subquery()
        returns = select(LedgerEntry).where(
            LedgerEntry.user_id == owner_id,
            LedgerEntry.reference.startswith("wallet-return:"),
        ).order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc()).limit(5)
        for entry in db.scalars(returns):
            recent.append(dict(id=entry.id, kind="wallet_return", amount_kobo=entry.amount_kobo,
                               status="completed", recorded_at=entry.created_at))
    for item in recent:
        if item["recorded_at"].tzinfo is None:
            item["recorded_at"] = item["recorded_at"].replace(tzinfo=timezone.utc)
    recent.sort(key=lambda item: item["recorded_at"], reverse=True)
    return dict(salary_received_kobo=int(incoming or 0),
                completed_allocations_kobo=int(amounts.get("completed", 0)),
                pending_allocations_kobo=int(amounts.get("pending", 0))), recent[:5]


@router.get("/dashboard")
def dashboard(uid=Depends(wallets.owner), db=Depends(get_db)):
    """Month-to-date activity in Lagos time and current ledger balances."""
    # Salary posting and execution also lock this profile, keeping the reads consistent.
    profile, check, account = read_state(db, uid, lock=True)
    setup = summary(profile, check, account)
    now = datetime.now(WAT)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    period, recent = activity(db, account.id if account else None,
                              start.astimezone(timezone.utc), now.astimezone(timezone.utc))
    items = wallets.overview(db, uid)
    salary = db.scalar(select(LedgerAccount.id).where(
        LedgerAccount.user_id == uid, LedgerAccount.kind == "salary"))
    active = [rules.describe(row, None) for row in db.execute(rules.query(uid)) if row[0].active]
    prompts = []
    if not setup["profile_complete"]:
        prompts.append("complete_profile")
    elif not setup["kyc_complete"]:
        prompts.append("complete_kyc")
    elif not account or account.status != "active":
        prompts.append("check_salary_account")
    if not active:
        prompts.append("activate_split_rule")
    elif any(r["blocked_reason"] for r in active):
        prompts.append("review_split_rules")
    ready = not prompts
    due = next_date(profile.expected_salary_day, now.date())
    if not due:
        prompts.append("set_expected_salary_day")
    bank = None
    if account and account.status == "active" and account.provider in ("hepaid", ka.PROVIDER) and (
            setup["kyc_complete"] and profile.country == "NG"):
        try:
            number, name, _ = ka.destination(account)
            bank = dict(bank_name=name, account_number="******" + number[-4:]
                        if number else None, details_url="/salary-account")
        except HTTPException:
            # A temporary provider outage must not hide balances or expose stale bank details.
            bank = dict(bank_name=None, account_number=None, details_url="/salary-account")
    return dict(currency="NGN", setup=setup, prompts=prompts, salary_account=bank,
                salary_balance_kobo=balance(db, uid, salary) if salary else 0,
                total_wallet_balance_kobo=sum(w["balance_kobo"] for w in items),
                wallets=items, active_rule_count=len(active),
                month_to_date=dict(start=start, as_of=now, timezone="Africa/Lagos", **period),
                expected_salary_day=profile.expected_salary_day, next_expected_salary_date=due,
                next_expected_split_date=due if ready else None,
                recent_splits=split_history.history(limit=5, offset=0, uid=uid, db=db),
                recent_transactions=recent)
