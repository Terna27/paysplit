"""Internal sandbox ledger primitives. No public endpoints or live deposits.

Caller owns the outer READ COMMITTED transaction, authenticates the sender,
authorizes the reviewed wallet IDs and supplies a stable request UUID.
Only a trusted simulator may issue a funding event. Never accept client
claims of settlement. No salary payment or split execution is created.
"""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KYCVerification, LedgerAccount, LedgerEntry, Notification, Profile, Wallet
from app.services.ledger import post


def _check(db, amount, *ids):
    if not db.in_transaction():
        raise RuntimeError("Explicit transaction required")
    if type(amount) is not int or not 0 < amount <= 2**63 - 1:
        raise ValueError("Invalid kobo amount")
    if any(not isinstance(value, UUID) or not value.int for value in ids):
        raise ValueError("Invalid identifier")


def _lock(db, *owners):
    # Use the same locks as post(), always in the same order for A->B and B->A.
    for uid in sorted(owners):
        active = db.scalar(select(Profile.is_active).where(Profile.id == uid).with_for_update())
        if not active:
            raise ValueError("Account unavailable")
        k = KYCVerification
        latest = db.execute(select(k.status, k.liveness_verified).where(k.user_id == uid)
                            .order_by(k.created_at.desc(), k.id.desc()).limit(1)).first()
        if not latest or latest.status != "approved" or not latest.liveness_verified:
            raise ValueError("Verification required")


def _accounts(db, uid, wid):
    valid = db.scalar(select(Wallet.id).where(
        Wallet.user_id == uid, Wallet.id == wid, Wallet.currency == "NGN",
        Wallet.is_active).with_for_update())
    if not valid:
        raise ValueError("Wallet unavailable")

    def account(kind, wallet_id=None):
        a = LedgerAccount
        existing = db.scalar(select(a.id).where(
            a.user_id == uid, a.kind == kind, a.wallet_id == wallet_id))
        if existing:
            return existing
        new = a(user_id=uid, kind=kind, wallet_id=wallet_id)
        db.add(new)
        db.flush()
        return new.id
    return account("wallet", wid), account("clearing")


def sandbox_credit(db: Session, *, user: UUID, wallet: UUID, event: UUID,
                   amount_kobo: int) -> UUID:
    """Synthetic event for isolated test databases only."""
    if db.get_bind().dialect.name != "sqlite":
        raise RuntimeError("Synthetic funding requires an isolated SQLite demo")
    _check(db, amount_kobo, user, wallet, event)
    with db.begin_nested():
        _lock(db, user)
        target, clearing = _accounts(db, user, wallet)
        return post(db, user, clearing, target, amount_kobo, f"test-funding:{event}").id


def transfer(db: Session, *, sender: UUID, source: UUID, recipient: UUID,
             destination: UUID, request: UUID, amount_kobo: int) -> tuple[UUID, UUID]:
    """Return outgoing and incoming posting IDs. No external payment is sent."""
    _check(db, amount_kobo, sender, source, recipient, destination, request)
    if sender == recipient:
        raise ValueError("Cannot send to yourself")
    ref = f"peer:{sender}:{request}"
    out_ref, in_ref = ref + ":out", ref + ":in"
    with db.begin_nested():
        _lock(db, sender, recipient)
        source_id, outgoing = _accounts(db, sender, source)
        target_id, incoming = _accounts(db, recipient, destination)
        refs = db.scalars(select(LedgerEntry.reference).where(
            LedgerEntry.reference.in_([out_ref, in_ref]))).all()
        if len(refs) == 1:
            raise RuntimeError("Incomplete posting pair requires review")
        # post validates account ownership, amount, available balance and exact replay.
        debit = post(db, sender, source_id, outgoing, amount_kobo, out_ref)
        credit = post(db, recipient, incoming, target_id, amount_kobo, in_ref)
        if not refs:
            naira, kobo = divmod(amount_kobo, 100)
            label = f"NGN {naira:,}.{kobo:02d}"
            db.add_all([
                Notification(user_id=sender, event_id=debit.id, kind="peer_sent",
                             message=f"You sent {label} to a PaySplit user."),
                Notification(user_id=recipient, event_id=credit.id, kind="peer_received",
                             message=f"You received {label} from a PaySplit user."),
            ])
            db.flush()
        return debit.id, credit.id
