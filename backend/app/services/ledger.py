"""Internal posting service. Call inside a READ COMMITTED transaction."""
from uuid import UUID
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session
from app.models import LedgerAccount, LedgerEntry, Profile


def balance(db: Session, owner: UUID, account: UUID) -> int:
    e = LedgerEntry
    value = case((e.credit_id == account, e.amount_kobo), else_=-e.amount_kobo)
    return int(db.scalar(select(func.coalesce(func.sum(value), 0)).where(
        e.user_id == owner, or_(e.credit_id == account, e.debit_id == account))))


def post(db: Session, owner: UUID, debit: UUID, credit: UUID, amount_kobo: int,
         reference: str) -> LedgerEntry:
    """Debits reduce customer balances. Only clearing may run negative.
    Use stable namespaced references derived from verified events.
    Caller owns commit/rollback and must authorize the movement.
    """
    if type(amount_kobo) is not int or not 0 < amount_kobo <= 2**63 - 1:
        raise ValueError("Invalid kobo amount")
    if debit == credit or not reference.strip() or len(reference) > 200:
        raise ValueError("Invalid posting")
    db.execute(select(Profile.id).where(Profile.id == owner).with_for_update()).scalar_one()
    previous = db.scalar(select(LedgerEntry).where(LedgerEntry.reference == reference))
    if previous:
        if (previous.user_id, previous.debit_id, previous.credit_id, previous.amount_kobo) != (
                owner, debit, credit, amount_kobo):
            raise ValueError("Reference reused for a different posting")
        return previous
    accounts = dict(db.execute(select(LedgerAccount.id, LedgerAccount.kind).where(
        LedgerAccount.user_id == owner, LedgerAccount.id.in_([debit, credit]))).all())
    if len(accounts) != 2:
        raise ValueError("Account does not belong to owner")
    if accounts[debit] != "clearing" and balance(db, owner, debit) < amount_kobo:
        raise ValueError("Insufficient funds")
    entry = LedgerEntry(user_id=owner, debit_id=debit, credit_id=credit,
                        reference=reference, amount_kobo=amount_kobo)
    db.add(entry)
    db.flush()
    return entry
