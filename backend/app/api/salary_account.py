"""Authenticated access to the owner's HePaid sandbox account."""
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from app.api.auth import confirmed_user
from app.api.onboarding import read_state, summary
from app.core.database import get_db
from app.providers.virtual_account import GatewayError
from app.services.provision import provision

router = APIRouter(prefix="/salary-account", tags=["Salary Account"])


class Account(BaseModel):
    status: str
    sandbox: bool = True
    currency: str | None = None
    bank_name: str | None = None
    account_name: str | None = None
    account_number: str | None = None


def state(db, owner):
    profile, check, row = read_state(db, owner)
    if profile.country != "NG" or not summary(profile, check, row)["kyc_complete"]:
        raise HTTPException(403, "Complete Nigerian identity and liveness verification first")
    if row and row.provider != "hepaid":
        raise HTTPException(409, "Account provider requires review")
    if not row or row.status != "active":
        return Account(status=row.status if row else "not_created")
    return Account(status=row.status, currency=row.currency, bank_name=row.bank_name,
                   account_name=row.account_name, account_number=row.account_number)


@router.get("", response_model=Account)
def get_account(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    return state(db, identity[0])


@router.post("", response_model=Account, summary="Create or refresh a sandbox salary account")
def create_account(response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    owner = identity[0]
    with db.begin():
        current = state(db, owner)
        if current.status == "active":
            return current
        if current.status not in ("not_created", "pending"):
            raise HTTPException(409, "Account requires review")
    try:
        # HePaid's documented demo BVN. The provider client only accepts test keys.
        provision(owner, "Bvn", "22222222222")
    except GatewayError:
        raise HTTPException(502, "HePaid sandbox request failed") from None
    except (ValueError, IntegrityError):
        raise HTTPException(409, "Check verification and account status") from None
    return state(db, owner)
