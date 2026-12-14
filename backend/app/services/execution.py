"""Book an eligible deposit inside the caller's READ COMMITTED transaction."""
from datetime import timezone

from sqlalchemy import select
from app.models import (Payout, Notification, Beneficiary, KYCVerification, LedgerAccount, Profile, SalaryAccount,
                        SalaryPayment, SplitAllocation, SplitExecution, SplitRule, Wallet)
from app.services.ledger import balance, post
from app.services.split_engine import Rule, preview


def execute_split(db, *, owner, payment_id, trigger):
    if trigger not in ("automatic", "manual"):
        raise ValueError("Unknown split trigger")
    profile = db.execute(select(Profile).where(Profile.id == owner)
                         .with_for_update().execution_options(populate_existing=True)).scalar_one()
    payment = db.scalar(select(SalaryPayment).join(SalaryAccount).where(
        SalaryPayment.id == payment_id, SalaryAccount.user_id == owner))
    if payment is None:
        raise ValueError("Unknown salary payment")
    existing = db.scalar(select(SplitExecution).where(SplitExecution.payment_id == payment_id))
    if existing:
        return existing
    salary, plan, destinations, _ = prepare(db, owner, profile, payment)
    return record(db, owner, payment.id, trigger, salary, plan, destinations)


def prepare(db, owner, profile, payment):
    """Caller holds the profile lock and has verified payment ownership."""
    kyc = db.scalar(select(KYCVerification).where(KYCVerification.user_id == owner)
                    .order_by(KYCVerification.created_at.desc(), KYCVerification.id.desc()).limit(1))
    account = db.get(SalaryAccount, payment.salary_account_id)
    if not profile.is_active or account.status != "active" or not (
            kyc and kyc.status == "approved" and kyc.liveness_verified):
        raise ValueError("Split requires an active verified account")
    stmt = (select(SplitRule, Wallet, Beneficiary)
            .outerjoin(Wallet, SplitRule.wallet_id == Wallet.id)
            .outerjoin(Beneficiary, SplitRule.beneficiary_id == Beneficiary.id)
            .where(SplitRule.active.is_(True),
                   (Wallet.user_id == owner) | (Beneficiary.user_id == owner)))
    rules, destinations, labels = [], {}, {}
    for stored, wallet, beneficiary in db.execute(stmt):
        if wallet and (not wallet.is_active or wallet.currency != "NGN"):
            raise ValueError("Wallet requires review")
        if beneficiary and not (beneficiary.is_active and beneficiary.is_verified):
            raise ValueError("Beneficiary requires verification")
        key = f"wallet:{wallet.id}" if wallet else f"beneficiary:{beneficiary.id}"
        created = stored.created_at
        rules.append(Rule(key, stored.priority, created if created.tzinfo else
                          created.replace(tzinfo=timezone.utc), stored.fixed_kobo, stored.basis_points))
        destinations[key] = stored
        labels[key] = (wallet.name if wallet else
                       f"{beneficiary.account_name} / {beneficiary.bank_name} / ****{beneficiary.account_number[-4:]}")
    if not rules:
        raise ValueError("No active split rules")
    salary = db.execute(select(LedgerAccount).where(LedgerAccount.user_id == owner,
                        LedgerAccount.kind == "salary")).scalar_one()
    available = min(payment.amount_kobo, balance(db, owner, salary.id))
    plan = preview(payment.amount_kobo, rules, available_kobo=available)
    return salary, plan, destinations, labels


def record(db, owner, payment_id, trigger, salary, plan, destinations):
    """Post the exact validated plan within the same locked transaction."""
    run = SplitExecution(payment_id=payment_id, trigger=trigger, remaining_kobo=plan.remaining_kobo)
    db.add(run)
    db.flush()
    for row in plan.allocations:
        stored = destinations[row.destination]
        status, entry_id = row.status, None
        if row.planned_kobo:
            kind = "wallet" if stored.wallet_id else "pending"
            target = db.scalar(select(LedgerAccount).where(LedgerAccount.user_id == owner,
                               LedgerAccount.kind == kind, LedgerAccount.wallet_id == stored.wallet_id))
            if target is None:
                target = LedgerAccount(user_id=owner, kind=kind, wallet_id=stored.wallet_id)
                db.add(target)
                db.flush()
            entry = post(db, owner, salary.id, target.id, row.planned_kobo,
                         f"split:{payment_id}:{stored.id}")
            entry_id = entry.id
            status = "completed" if stored.wallet_id else "pending"
        allocation = SplitAllocation(execution_id=run.id, rule_name=stored.name,
               destination=row.destination, priority=stored.priority, requested_kobo=row.requested_kobo,
               available_before_kobo=row.available_before_kobo, allocated_kobo=row.planned_kobo,
               status=status, ledger_entry_id=entry_id)
        db.add(allocation)
        if status == "pending":
            db.flush()
            db.add(Payout(allocation_id=allocation.id, rule_id=stored.id))
    db.flush()
    pending = any(r.planned_kobo and destinations[r.destination].beneficiary_id
                  for r in plan.allocations)
    skipped = any(not r.planned_kobo for r in plan.allocations)
    if pending:
        kind, message = "split_pending", "Your split has pending transfers. Check split history."
    elif skipped:
        kind, message = "split_incomplete", "Some allocations were skipped. Check split history."
    else:
        kind, message = "split_completed", "Your salary split is complete."
    db.add(Notification(user_id=owner, event_id=run.id, kind=kind, message=message))
    if any(r.status == "skipped_insufficient_funds" for r in plan.allocations):
        db.add(Notification(user_id=owner, event_id=run.id, kind="insufficient_funds",
                            message="A split rule was skipped because funds were insufficient."))
    db.flush()
    return run
