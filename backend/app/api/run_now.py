"""Review a single unprocessed salary payment, then explicitly confirm its allocations."""
from dataclasses import asdict
from hashlib import sha256
import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select

from app.api.onboarding import read_state, summary
from app.api.split_history import detail
from app.api.wallets import owner
from app.core.database import get_db
from app.models import SalaryPayment, SplitExecution
from app.services.execution import prepare, record

router = APIRouter(prefix="/splits/run-now", tags=["Run Now"])


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirmed: StrictBool


def eligible(db, uid):
    profile, kyc, account = read_state(db, uid, lock=True)
    if not summary(profile, kyc, account)["kyc_complete"]:
        raise HTTPException(403, "Verified profile required")
    if not account or account.status != "active" or account.currency != "NGN":
        raise HTTPException(409, "Active NGN salary account required")
    return profile, account


@router.get("/payments")
def payments(limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
             uid=Depends(owner), db=Depends(get_db)):
    """Unsplit deposits. Preview checks available funds and active rules."""
    _, account = eligible(db, uid)
    p = SalaryPayment
    query = select(p).where(p.salary_account_id == account.id,
                            ~select(SplitExecution.id).where(SplitExecution.payment_id == p.id).exists())
    return [dict(payment_id=r.id, amount_kobo=r.amount_kobo, recorded_at=r.recorded_at)
            for r in db.scalars(query.order_by(p.recorded_at, p.id).offset(offset).limit(limit))]


def review(db, uid, payment_id, confirmation=None):
    profile, account = eligible(db, uid)
    payment = db.scalar(select(SalaryPayment).where(
        SalaryPayment.id == payment_id, SalaryPayment.salary_account_id == account.id))
    if not payment:
        raise HTTPException(404, "Salary payment not found")
    existing = db.scalar(select(SplitExecution).where(SplitExecution.payment_id == payment.id))
    if existing:
        if confirmation and existing.trigger == "manual":
            return detail(existing.id, uid, db)
        raise HTTPException(409, "Already split. Check split history.")
    try:
        salary, plan, rules, labels = prepare(db, uid, profile, payment)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    rows = []
    for line in plan.allocations:
        rule = rules[line.destination]
        rows.append(dict(**asdict(line), rule_id=str(rule.id), name=rule.name,
                         priority=rule.priority, fixed_kobo=rule.fixed_kobo,
                         basis_points=rule.basis_points, label=labels[line.destination]))
    available = plan.remaining_kobo + sum(r["planned_kobo"] for r in rows)
    preview = dict(payment_id=str(payment.id), currency="NGN", salary_kobo=payment.amount_kobo,
                   available_kobo=available, remaining_kobo=plan.remaining_kobo, allocations=rows,
                   can_execute=available > plan.remaining_kobo)
    digest = sha256(json.dumps(preview, sort_keys=True).encode()).hexdigest()
    if confirmation is None:
        return dict(preview, review_hash=digest)
    if digest != confirmation.review_hash:
        raise HTTPException(409, "The plan changed. Preview again.")
    if not preview["can_execute"]:
        raise HTTPException(409, "No allocations can be funded")
    try:
        run = record(db, uid, payment.id, "manual", salary, plan, rules)
        result = detail(run.id, uid, db)
        db.commit()
        return result
    except ValueError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from None


@router.post("/{payment_id}/preview")
def preview(payment_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    return review(db, uid, payment_id)


@router.post("/{payment_id}/confirm")
def confirm(payment_id: UUID, body: Confirmation, uid=Depends(owner), db=Depends(get_db)):
    if not body.confirmed:
        raise HTTPException(422, "Confirm the reviewed plan")
    return review(db, uid, payment_id, body)
