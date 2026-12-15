"""Sandbox collection routing. Keep legacy salary ledger IDs stable."""
from functools import lru_cache
import re
from time import monotonic
from uuid import uuid4

import httpx
from fastapi import HTTPException

from app.api.onboarding import read_state, summary
from app.core.config import settings
from app.models import SalaryAccount

BASE = "https://api.korapay.com/merchant/api/v1/"
PROVIDER = "kora_sandbox"


def validate_config():
    if not (settings.KORA_SANDBOX_ENABLED and settings.KORA_SECRET_KEY.startswith("sk_test_")):
        raise HTTPException(503, "Kora sandbox unavailable")


def demo(owner):
    return bool(settings.KORA_DEMO_USER_ID and settings.KORA_DEMO_USER_ID == str(owner))


def primary(owner, row):
    return bool(settings.KORA_PRIMARY_ENABLED and (
        not row or row.provider == PROVIDER or (demo(owner) and row.provider == "hepaid"
                                                 and row.status == "active")))


def validate_account(data, ref):
    if (not isinstance(data, dict) or data.get("account_reference") != ref
            or data.get("currency") != "NGN" or data.get("account_status") != "active"
            or not re.fullmatch("[0-9]{10}", str(data.get("account_number")))
            or not isinstance(data["account_number"], str)
            or not isinstance(data.get("bank_name"), str) or not data["bank_name"].strip()):
        raise HTTPException(502, "Kora sandbox account requires verification")
    return data


@lru_cache(maxsize=4)
def demo_info(ref, period):
    from app.api.kora import fetch
    return validate_account(fetch("virtual-bank-account/" + ref), ref)


def destination(row, fresh=False):
    if not primary(row.user_id, row):
        return row.account_number, row.bank_name, row.account_name
    validate_config()
    if row.provider == PROVIDER:
        return row.account_number, row.bank_name, row.account_name
    from app.api.kora import binding, fetch
    if binding() != row.user_id:
        raise HTTPException(409, "Demo binding mismatch")
    ref = settings.KORA_ACCOUNT_REFERENCE
    if fresh:
        data = validate_account(fetch("virtual-bank-account/" + ref), ref)
    else:
        data = demo_info(ref, int(monotonic() // 300))
    return data["account_number"], data["bank_name"], data.get("account_name")


def request_account(ref):
    from app.api.kora import fetch
    validate_config()
    # Synthetic sandbox information only. Never transmit the employee's identity.
    try:
        result = httpx.post(BASE + "virtual-bank-account", timeout=12, follow_redirects=False,
            headers={"Authorization": "Bearer " + settings.KORA_SECRET_KEY},
            json={"account_name": "PaySplit Sandbox", "account_reference": ref,
                  "permanent": True, "bank_code": "000", "customer": {"name": "PaySplit Sandbox"},
                  "kyc": {"bvn": "22222222222"}})
        if result.is_success:
            body = result.json()
            if isinstance(body, dict) and body.get("status") is True:
                return validate_account(body.get("data"), ref)
    except (httpx.HTTPError, ValueError):
        pass
    # A timed-out create may already have succeeded. Recover only by the same reference.
    return validate_account(fetch("virtual-bank-account/" + ref), ref)


def provision(db, owner):
    from app.api.kora import binding, fetch
    validate_config()
    with db.begin():
        profile, check, row = read_state(db, owner, lock=True)
        if profile.country != "NG" or not summary(profile, check, row)["kyc_complete"]:
            raise HTTPException(403, "Complete verification first")
        if row and (row.provider != PROVIDER or row.status != "pending"):
            raise HTTPException(409, "Refresh the salary account before proceeding")
        if not row:
            ref = settings.KORA_ACCOUNT_REFERENCE if demo(owner) else "ps-" + uuid4().hex
            if demo(owner):
                binding()
            row = SalaryAccount(user_id=owner, provider=PROVIDER, provider_reference=ref,
                                currency="NGN", status="pending")
            db.add(row)
        ref = row.provider_reference
    if not isinstance(ref, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", ref):
        raise HTTPException(409, "Account reference requires review")
    if demo(owner):
        if binding() != owner or ref != settings.KORA_ACCOUNT_REFERENCE:
            raise HTTPException(409, "Demo binding mismatch")
        data = validate_account(fetch("virtual-bank-account/" + ref), ref)
    else:
        data = request_account(ref)
    db.expire_all()
    with db.begin():
        profile, check, row = read_state(db, owner, lock=True)
        if (profile.country != "NG" or not summary(profile, check, row)["kyc_complete"]
                or not row or row.provider != PROVIDER or row.provider_reference != ref
                or row.status not in ("pending", "active")
                or (row.account_number and row.account_number != data["account_number"])):
            raise HTTPException(409, "Account changed during verification")
        row.account_number = data["account_number"]
        row.account_name = data.get("account_name")
        row.bank_name = data["bank_name"]
        row.bank_code = data.get("bank_code")
        row.status = "active"


def simulate(number, amount):
    validate_config()
    try:
        result = httpx.post(BASE + "virtual-bank-account/sandbox/credit", timeout=15,
            follow_redirects=False, headers={"Authorization": "Bearer " + settings.KORA_SECRET_KEY},
            json={"account_number": number, "currency": "NGN", "amount": amount // 100})
        if result.is_success and result.json().get("status") is True:
            return {"provider": "kora", "status": "submitted"}
    except (httpx.HTTPError, ValueError, AttributeError):
        pass
    raise HTTPException(502, "Deposit uncertain. Check Kora Pay-ins before trying again.")
