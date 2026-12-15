"""Internal service for provider-confirmed NGN deposits. Caller owns the transaction."""
from hashlib import sha256
import json

from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import LedgerAccount, Profile, SalaryAccount, SalaryPayment
from app.services.ledger import post
from app.services.split_engine import MAX_KOBO


def record_confirmed_salary(db: Session, *, provider: str, collection_reference: str,
                            payment_reference: str, amount_kobo: int, currency: str):
    if currency != "NGN" or type(amount_kobo) is not int or not 0 < amount_kobo <= MAX_KOBO:
        raise ValueError("Expected a positive NGN amount in integer kobo")
    if not payment_reference.strip() or len(payment_reference) > 180:
        raise ValueError("Invalid payment reference")
    account = db.scalar(select(SalaryAccount).where(
        SalaryAccount.provider == provider,
        SalaryAccount.provider_reference == collection_reference))
    if account is None or account.currency != currency:
        raise ValueError("Unknown collection account or currency")
    return _post_confirmed(db, account, provider, payment_reference, amount_kobo)


def _post_confirmed(db, account, provider, payment_reference, amount_kobo):
    """Caller has verified the provider, account binding and amount."""
    owner = account.user_id
    db.execute(select(Profile.id).where(Profile.id == owner).with_for_update()).scalar_one()
    existing = db.scalar(select(SalaryPayment).where(
        SalaryPayment.provider == provider, SalaryPayment.payment_reference == payment_reference))
    if existing:
        if (existing.salary_account_id, existing.amount_kobo) != (account.id, amount_kobo):
            raise ValueError("Conflicting payment replay")
        return existing
    if account.status != "active":
        raise ValueError("Collection account requires reconciliation")
    legs = {}
    for kind in ("clearing", "salary"):
        leg = db.scalar(select(LedgerAccount).where(
            LedgerAccount.user_id == owner, LedgerAccount.kind == kind))
        if leg is None:
            leg = LedgerAccount(user_id=owner, kind=kind)
            db.add(leg)
            db.flush()
        legs[kind] = leg.id
    identity = json.dumps([provider, payment_reference], separators=(",", ":")).encode()
    reference = "salary:" + sha256(identity).hexdigest()
    entry = post(db, owner, legs["clearing"], legs["salary"], amount_kobo, reference)
    payment = SalaryPayment(salary_account_id=account.id, provider=provider,
                            payment_reference=payment_reference, amount_kobo=amount_kobo,
                            ledger_entry_id=entry.id)
    db.add(payment)
    db.flush()
    return payment
