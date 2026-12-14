"""Read recorded executions without reconstructing them from today's rules."""
from collections import defaultdict
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from app.api.wallets import owner
from app.core.database import get_db
from app.models import SalaryAccount, SalaryPayment, SplitAllocation, SplitExecution

router = APIRouter(prefix="/split-history", tags=["Split History"])


def executions(uid):
    return (select(SplitExecution, SalaryPayment, SalaryAccount.currency)
            .select_from(SplitExecution)
            .join(SalaryPayment, SplitExecution.payment_id == SalaryPayment.id)
            .join(SalaryAccount, SalaryAccount.id == SalaryPayment.salary_account_id)
            .where(SalaryAccount.user_id == uid)
            .order_by(SplitExecution.created_at.desc(), SplitExecution.id.desc()))


def lines(ids):
    return (select(SplitAllocation).where(SplitAllocation.execution_id.in_(ids))
            .order_by(SplitAllocation.priority, SplitAllocation.available_before_kobo.desc(),
                      SplitAllocation.destination))


def summary(row, allocations):
    run, payment, currency = row
    states = {a.status for a in allocations}
    if not states or any(s not in {"completed", "pending", "failed", "reversed"}
                         and not s.startswith("skipped_") for s in states):
        status = "requires_review"
    elif states.intersection({"failed", "reversed"}):
        status = "requires_review"
    elif "pending" in states:
        status = "pending"
    elif states == {"completed"}:
        status = "completed"
    else:
        status = "partial" if "completed" in states else "skipped"

    def total(kind, state):
        return sum(a.allocated_kobo for a in allocations
                   if a.status == state and a.destination.startswith(kind + ":"))

    return dict(id=run.id, executed_at=run.created_at, trigger=run.trigger,
                salary_payment_id=payment.id, currency=currency, salary_kobo=payment.amount_kobo,
                wallet_credited_kobo=total("wallet", "completed"),
                beneficiary_transferred_kobo=total("beneficiary", "completed"),
                beneficiary_pending_kobo=total("beneficiary", "pending"),
                remaining_kobo=run.remaining_kobo, status=status)


@router.get("")
def history(limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
            uid=Depends(owner), db=Depends(get_db)):
    rows = db.execute(executions(uid).offset(offset).limit(limit)).all()
    if not rows:
        return []
    grouped = defaultdict(list)
    for a in db.scalars(lines([row[0].id for row in rows])):
        grouped[a.execution_id].append(a)
    return [summary(row, grouped[row[0].id]) for row in rows]


@router.get("/{execution_id}")
def detail(execution_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    row = db.execute(executions(uid).where(SplitExecution.id == execution_id)).one_or_none()
    if row is None:
        raise HTTPException(404, "Split execution not found")
    allocations = db.scalars(lines([execution_id])).all()
    breakdown = []
    for a in allocations:
        kind, _, identifier = a.destination.partition(":")
        link = None
        if kind == "beneficiary" and a.allocated_kobo:
            link = f"/beneficiaries/{identifier}/transfers/{a.id}"
        breakdown.append(dict(id=a.id, rule_name=a.rule_name, destination=a.destination,
                              priority=a.priority, requested_kobo=a.requested_kobo,
                              available_before_kobo=a.available_before_kobo,
                              allocated_kobo=a.allocated_kobo, status=a.status,
                              skip_reason=a.status[8:] if a.status.startswith("skipped_") else None,
                              ledger_entry_id=a.ledger_entry_id, transfer_url=link))
    return {**summary(row, allocations), "allocations": breakdown}
