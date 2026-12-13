"""Authenticated profile setup and read-only KYC status for Nigeria."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.auth import confirmed_user
from app.core.database import get_db
from app.models import Profile, KYCVerification, SalaryAccount

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=100, pattern=r"^[\p{L}][\p{L}\p{M} '’.-]*$")
    last_name: str = Field(min_length=1, max_length=100, pattern=r"^[\p{L}][\p{L}\p{M} '’.-]*$")
    phone_number: str = Field(pattern=r"^\+234[1-9][0-9]{9}$")
    country: str = Field(pattern="^NG$")


def read_state(db, uid, lock=False):
    query = select(Profile).where(Profile.id == uid)
    profile = db.scalar(query.with_for_update() if lock else query)
    if not profile or not profile.is_active:
        raise HTTPException(403, "Active PaySplit profile required")
    verification = db.scalar(select(KYCVerification).where(KYCVerification.user_id == uid)
                             .order_by(KYCVerification.created_at.desc(), KYCVerification.id.desc())
                             .limit(1))
    account = db.scalar(select(SalaryAccount).where(SalaryAccount.user_id == uid))
    return profile, verification, account


def summary(profile, verification, account):
    complete = bool(profile.first_name and profile.last_name and profile.phone_number and profile.country)
    status = verification.status if verification else "not_started"
    live = bool(verification and verification.liveness_verified)
    return {"profile_complete": complete, "country": profile.country,
            "kyc_status": status, "liveness_verified": live,
            "kyc_complete": complete and status == "approved" and live,
            "salary_account_status": account.status if account else "not_created"}


@router.get("/status")
def status(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return summary(*read_state(db, identity[0]))


@router.put("/profile")
def save(details: Details, response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        profile, verification, account = read_state(db, identity[0], lock=True)
        if account or (verification and verification.status != "rejected" and not (
                verification.provider == "dojah" and verification.status == "pending"
                and not verification.provider_reference)):
            raise HTTPException(409, "Profile locked during or after verification")
        for field, value in details.model_dump().items():
            setattr(profile, field, value)
        return summary(profile, verification, account)
