"""Provision one verified sandbox profile. Use the same user UUID on every retry."""
from getpass import getpass
from uuid import UUID

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import KYCVerification, Profile, SalaryAccount
from app.providers.virtual_account import GatewayError, client, reserve


def eligible(db, owner):
    active = db.scalar(select(Profile.is_active).where(Profile.id == owner).with_for_update())
    verification = db.scalar(select(KYCVerification).where(KYCVerification.user_id == owner)
                             .order_by(KYCVerification.created_at.desc(), KYCVerification.id.desc())
                             .limit(1))
    if not active or not verification or verification.status != "approved" or not verification.liveness_verified:
        raise ValueError("An active profile with approved KYC and liveness is required")
    row = db.scalar(select(SalaryAccount).where(SalaryAccount.user_id == owner).with_for_update())
    if row and (row.provider != "hepaid" or row.status not in ("pending", "active")):
        raise ValueError("Review the existing account before proceeding")
    return row


def provision(owner, identity_type, number):
    with SessionLocal.begin() as db:
        current = eligible(db, owner)
        if current and current.status == "active":
            return "active"
    with client() as api:
        details = reserve(api, owner, identity_type, number)
    with SessionLocal.begin() as db:
        row = eligible(db, owner)
        if row is None:
            row = SalaryAccount(user_id=owner, provider="hepaid", currency="NGN")
            db.add(row)
        if row.provider_reference and row.provider_reference != details["provider_reference"]:
            raise ValueError("Existing provider account differs")
        if row.status == "active":
            return "active"
        for field, value in details.items():
            setattr(row, field, value)
        db.flush()
        return row.status


if __name__ == "__main__":
    try:
        user_id = UUID(input("Verified sandbox profile UUID: ").strip())
        kind = input("Identity type (Bvn or Nin): ").strip().title()
        print("Account status:", provision(user_id, kind, getpass("Sandbox identity only: ")))
    except (ValueError, GatewayError) as exc:
        raise SystemExit(str(exc)) from None
