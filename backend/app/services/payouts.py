"""Internal payout processor. No network adapter or public mutation endpoint.

Use a fresh session factory. Only a trusted provider adapter may return a Result.
'declined_retryable' requires conclusive rejection without execution. A missing
lookup or a timeout must return unknown. Never retry an ambiguous submission.
"""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from uuid import UUID

from sqlalchemy import select

from app.models import (Beneficiary, KYCVerification, LedgerAccount, LedgerEntry, Notification,
                        Payout, PayoutAttempt, Profile, SalaryAccount, SalaryPayment,
                        SplitAllocation, SplitExecution)
from app.services.ledger import post


@dataclass(frozen=True)
class Instruction:
    reference: str
    beneficiary_id: UUID
    amount_kobo: int
    currency: str = "NGN"


@dataclass(frozen=True)
class Result:
    instruction: Instruction
    status: str


def locked(db, key):
    job = db.get(Payout, key, with_for_update=True)
    if job is None:
        raise ValueError("Unknown payout")
    line = db.get(SplitAllocation, key)
    run = db.get(SplitExecution, line.execution_id)
    payment = db.get(SalaryPayment, run.payment_id)
    account = db.get(SalaryAccount, payment.salary_account_id)
    uid = account.user_id
    profile = db.get(Profile, uid, with_for_update=True)
    entry = db.get(LedgerEntry, line.ledger_entry_id)
    legs = dict(db.execute(select(LedgerAccount.kind, LedgerAccount.id).where(
        LedgerAccount.user_id == uid, LedgerAccount.kind.in_(["pending", "salary", "clearing"]))).all())
    if (not entry or entry.user_id != uid or entry.amount_kobo != line.allocated_kobo
            or entry.reference != f"split:{payment.id}:{job.rule_id}"
            or entry.debit_id != legs.get("salary") or entry.credit_id != legs.get("pending")
            or not line.destination.startswith("beneficiary:") or account.currency != "NGN"):
        raise ValueError("Payout reservation mismatch")
    instruction = Instruction(job.reference, UUID(line.destination.split(":")[1]), line.allocated_kobo)
    return job, line, profile, account, legs, instruction


def can_submit(db, profile, account, instruction):
    b = db.get(Beneficiary, instruction.beneficiary_id)
    k = db.scalar(select(KYCVerification).where(KYCVerification.user_id == profile.id)
                  .order_by(KYCVerification.created_at.desc(), KYCVerification.id.desc()).limit(1))
    return (profile.is_active and account.status == "active" and k and k.status == "approved"
            and k.liveness_verified and b and b.user_id == profile.id and b.is_active and b.is_verified)


def settle(db, job, line, uid, legs, outcome):
    if outcome == "declined_retryable" and job.submissions >= 3:
        # This response guarantees no execution. Release the original reservation.
        outcome = "failed"
    if job.state == "completed":
        if outcome != "reversed":
            return
        source, target = "clearing", "salary"
    elif outcome in ("completed", "failed", "reversed"):
        source = "pending"
        target = "clearing" if outcome == "completed" else "salary"
    else:
        job.state = "reconcile"
        if outcome == "declined_retryable":
            job.state = "retry"
        return
    post(db, uid, legs[source], legs[target], line.allocated_kobo,
         f"payout:{job.reference}:{outcome}")
    job.state = line.status = outcome
    messages = {"completed": "Beneficiary transfer completed.",
                "failed": "Transfer failed. Reserved funds were returned to your salary account.",
                "reversed": "Transfer reversed. Funds were returned to your salary account."}
    db.add(Notification(user_id=uid, event_id=line.id, kind="transfer_" + outcome,
                        message=messages[outcome]))


def process(sessions, key, provider, *, check_completed=False):
    """Attempt one operation. Only lookups can follow an uncertain submission."""
    with sessions.begin() as db:
        job, line, profile, account, _, instruction = locked(db, key)
        if job.state in ("failed", "reversed"):
            return job.state
        if job.state == "completed" and not check_completed:
            return job.state
        if line.status != ("completed" if job.state == "completed" else "pending"):
            raise ValueError("Conflicting allocation state")
        submit = job.state in ("queued", "retry")
        if submit and not can_submit(db, profile, account, instruction):
            return "blocked"
        if job.version:
            last = db.scalar(select(PayoutAttempt).where(
                PayoutAttempt.allocation_id == key, PayoutAttempt.version == job.version))
            if last.outcome == "started":
                stamp = last.created_at
                if stamp.tzinfo is None:
                    stamp = stamp.replace(tzinfo=timezone.utc)
                if stamp + timedelta(minutes=5) > datetime.now(timezone.utc):
                    return "busy"
                last.outcome = "unknown"
        if submit:
            job.submissions += 1
            job.state = "reconcile"
        job.version += 1
        version = job.version
        db.add(PayoutAttempt(allocation_id=key, version=version,
                             operation="submit" if submit else "lookup"))

    # No database transaction or lock is held during provider I/O.
    try:
        result = provider.submit(instruction) if submit else provider.lookup(instruction.reference)
    except OSError:
        result = None
    outcome = "unknown"
    if (isinstance(result, Result) and result.instruction == instruction and
            result.status in ("completed", "failed", "reversed", "pending", "declined_retryable")):
        outcome = result.status

    with sessions.begin() as db:
        job, line, profile, _, legs, current = locked(db, key)
        if job.version != version or instruction != current:
            return "stale"
        attempt = db.scalar(select(PayoutAttempt).where(
            PayoutAttempt.allocation_id == key, PayoutAttempt.version == version))
        attempt.outcome = outcome
        settle(db, job, line, profile.id, legs, outcome)
        return job.state
