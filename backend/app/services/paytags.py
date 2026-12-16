"""Sandbox-only internal commands. No HTTP endpoints.

The trusted caller supplies an authenticated UUID, a fresh session for send(),
a server-only random pepper, and reauthenticates before initial enrollment.
Never serialize the PayTag model or log PINs. Tags and receiving wallets
are immutable. A PIN is checked inline, never exchanged for a reusable flag.
"""
import hashlib
import hmac
import re
import secrets
import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import PayTag, Profile, Wallet
from app.services.personal_money import _lock, transfer


def normalize(raw):
    value = raw.strip() if isinstance(raw, str) else ""
    if not re.fullmatch(r"@?[a-zA-Z][a-zA-Z0-9_]{3,23}", value):
        raise ValueError("Use 4–24 letters, digits or underscores starting with a letter")
    tag = value.removeprefix("@").lower()
    if tag in {"admin", "paysplit", "support", "security", "official", "system"}:
        raise ValueError("PayTag unavailable")
    return tag


def _derive(uid, pin, salt, pepper):
    if not isinstance(pepper, bytes) or len(pepper) < 32:
        raise RuntimeError("Missing server PIN key")
    if not isinstance(pin, str) or not re.fullmatch("[0-9]{6}", pin):
        raise ValueError("Six digits required")
    key = hmac.digest(pepper, b"paysplit-pin-v1" + uid.bytes + pin.encode(), "sha256")
    return hashlib.scrypt(key, salt=salt, n=2**15, r=8, p=3, dklen=32, maxmem=64 << 20)


def _wallet(db, uid, wid):
    if not db.scalar(select(Wallet.id).where(
            Wallet.id == wid, Wallet.user_id == uid, Wallet.is_active, Wallet.currency == "NGN")):
        raise ValueError("Wallet unavailable")


def enroll(db, *, uid, wallet, tag, pin, pepper):
    tag = normalize(tag)
    _lock(db, uid)
    _wallet(db, uid, wallet)
    if db.get(PayTag, uid):
        raise ValueError("Already enrolled")
    salt = secrets.token_bytes(16)
    verifier = _derive(uid, pin, salt, pepper)
    if len(set(pin)) == 1 or pin in ("123456", "654321", "012345"):
        raise ValueError("Choose a less predictable PIN")
    try:
        with db.begin_nested():
            db.add(PayTag(user_id=uid, tag=tag, wallet_id=wallet,
                          salt=salt, verifier=verifier))
            db.flush()
    except IntegrityError as exc:
        raise ValueError("PayTag unavailable") from exc
    return "@" + tag


def _find(db, tag):
    return db.scalar(select(PayTag).where(PayTag.tag == normalize(tag))
                     .execution_options(populate_existing=True))


def lookup(db, *, uid, tag):
    item = _find(db, tag)
    if not item or item.user_id == uid or not db.get(PayTag, uid):
        raise ValueError("Recipient unavailable")
    _lock(db, uid, item.user_id)
    _wallet(db, item.user_id, item.wallet_id)
    first, last = db.execute(select(Profile.first_name, Profile.last_name)
                             .where(Profile.id == item.user_id)).one()
    if not first or not last:
        raise ValueError("Recipient unavailable")
    return {"tag": "@" + item.tag, "name": f"{first} {last[0]}."}


def send(db, *, uid, tag, amount_kobo, request, pin, pepper):
    """Own the transaction. Persist invalid attempts before returning an error."""
    with db.begin():
        dest = _find(db, tag)
        if not dest or dest.user_id == uid:
            raise ValueError("Recipient unavailable")
        _lock(db, uid, dest.user_id)
        src = db.scalar(select(PayTag).where(PayTag.user_id == uid)
                        .with_for_update().execution_options(populate_existing=True))
        if verify_pin(src, uid, pin, pepper):
            return transfer(db, sender=uid, source=src.wallet_id, recipient=dest.user_id,
                            destination=dest.wallet_id, amount_kobo=amount_kobo, request=request)
    raise PermissionError("Transfer unavailable")


def verify_pin(src, uid, pin, pepper):
    now = int(time.time())
    if not src or src.blocked_until > now:
        raise PermissionError("Transfer unavailable")
    digest = _derive(uid, pin, src.salt, pepper)
    if hmac.compare_digest(digest, src.verifier):
        src.failures = src.blocked_until = 0
        return True
    src.failures += 1
    if src.failures >= 5:
        src.failures = 0
        src.blocked_until = now + 900
    return False
