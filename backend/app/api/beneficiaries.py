"""Owner-scoped address book. Saving a recipient never authorizes payment."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from app.models import SalaryAccount, SalaryPayment
from sqlalchemy.exc import IntegrityError

from app.services import kora_payouts as kp
from app.api.rules import lock
from app.api.wallets import owner
from app.core.database import get_db
from app.models import Beneficiary, SplitAllocation, SplitExecution, SplitRule

class PrivateRoute(APIRoute):
    """Avoid echoing invalid payment data in FastAPI validation errors."""
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                errors = [dict(field=e["loc"], message=e["msg"]) for e in exc.errors()]
                raise HTTPException(422, errors) from None
        return handle


router = APIRouter(prefix="/beneficiaries", tags=["Beneficiaries"], route_class=PrivateRoute)
# Local sandbox choices only. Provider resolution is still required before activation.
BANKS = {"035": "Wema Bank", "232": "Sterling Bank"}


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    category: Literal["Family", "Personal", "Rent", "Utilities", "Education", "Bills", "Other"]
    narration: str | None = Field(None, max_length=150)


class Recipient(Details):
    bank_code: str
    account_number: str


@router.get("/banks")
def banks(uid=Depends(owner), db=Depends(get_db)):
    options = dict(BANKS)
    sandbox = kp.enabled(uid) and kp.verified(db, uid)
    if sandbox:
        options.update(kp.TEST_BANKS)
    return [{"bank_code": key, "bank_name": value, "sandbox_test": sandbox and key in kp.TEST_BANKS}
            for key, value in options.items()]


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bank_code: Literal["033", "035"]
    account_number: Literal["0000000000"]


def verify_test_account(db, uid, code):
    if not kp.enabled(uid) or not kp.verified(db, uid):
        raise HTTPException(403, "Complete sandbox identity and liveness verification first.")
    db.rollback()  # Release the read transaction before the network call.
    return kp.resolve(uid, code)


@router.post("/resolve")
def resolve_account(body: Lookup, uid=Depends(owner), db=Depends(get_db)):
    return {"account_name": verify_test_account(db, uid, body.bank_code)}


def validate(body):
    if body.bank_code not in BANKS:
        raise HTTPException(422, "Select a bank from /beneficiaries/banks")
    number = body.account_number
    if len(number) != 10 or not number.isascii() or not number.isdigit():
        raise HTTPException(422, "Enter ten account digits, including leading zeros")
    # CBN NUBAN (DMB). The three leading zeros of the six-digit bank code contribute zero.
    digits = body.bank_code + number[:-1]
    total = sum(int(d) * w for d, w in zip(digits, (3, 7, 3) * 4))
    if number == "0000000000" or (-total) % 10 != int(number[-1]):
        raise HTTPException(422, "Check the bank and account number together")


def records(uid):
    return (select(Beneficiary, SplitRule).outerjoin(
        SplitRule, SplitRule.beneficiary_id == Beneficiary.id
    ).where(Beneficiary.user_id == uid))


def find(db, uid, bid, archived=False):
    row = db.execute(records(uid).where(Beneficiary.id == bid)).one_or_none()
    if row is None or (not archived and not row[0].is_active):
        raise HTTPException(404, "Beneficiary not found")
    return row


def show(b, rule=None):
    return dict(id=b.id, name=b.nickname or b.account_name, category=b.category,
                bank_code=b.bank_code, bank_name=b.bank_name,
                account_number="******" + b.account_number[-4:],
                account_name=b.account_name if b.is_verified else None,
                narration=b.narration, created_at=b.created_at, active=b.is_active,
                split_rule_id=rule.id if rule else None,
                rule_active=rule.active if rule else False,
                payment_eligible=b.is_active and b.is_verified and (not (b.provider_reference or "").startswith(kp.TAG) or kp.allowed(b, b.user_id)))


def save(db, b, rule):
    try:
        db.flush()
        result = show(b, rule)
        result["total_sent_kobo"] = sent_totals(db, b.user_id).get(f"beneficiary:{b.id}", 0)
        db.commit()
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Account already saved. Edit the existing beneficiary.") from None


@router.post("", status_code=201)
def create(body: Recipient, uid=Depends(owner), db=Depends(get_db)):
    resolved = None
    if kp.enabled(uid) and body.account_number == kp.NUMBER and body.bank_code in kp.TEST_BANKS:
        resolved = verify_test_account(db, uid, body.bank_code)
    else:
        validate(body)
    lock(db, uid)
    if resolved and not kp.verified(db, uid):
        raise HTTPException(403, "Verification changed. Check your account.")
    b = db.scalar(select(Beneficiary).where(
        Beneficiary.user_id == uid, Beneficiary.bank_code == body.bank_code,
        Beneficiary.account_number == body.account_number))
    if b is not None and b.is_active:
        raise HTTPException(409, "Account already saved. Edit the existing beneficiary.")
    if b is None:
        b = Beneficiary(user_id=uid, bank_code=body.bank_code, account_number=body.account_number)
        db.add(b)
    # Re-adding an archived account keeps its history and requires fresh verification.
    b.nickname, b.category, b.narration = body.name, body.category, body.narration
    b.bank_name = kp.TEST_BANKS[body.bank_code] if resolved else BANKS[body.bank_code]
    b.account_name, b.provider_reference = "", None
    b.is_active, b.is_verified = True, False
    if resolved:
        b.account_name = resolved
        b.provider_reference = kp.TAG + body.bank_code
        b.is_verified = True
    return save(db, b, None)


def sent_totals(db, uid):
    a = SplitAllocation
    stmt = (select(a.destination, func.sum(a.allocated_kobo))
            .join(SplitExecution, SplitExecution.id == a.execution_id)
            .join(SalaryPayment, SalaryPayment.id == SplitExecution.payment_id)
            .join(SalaryAccount, SalaryAccount.id == SalaryPayment.salary_account_id)
            .where(SalaryAccount.user_id == uid, a.status == "completed",
                   a.destination.startswith("beneficiary:"))
            .group_by(a.destination))
    return {key: int(value) for key, value in db.execute(stmt)}


@router.get("")
def listing(include_archived: bool = False, uid=Depends(owner), db=Depends(get_db)):
    stmt = records(uid)
    if not include_archived:
        stmt = stmt.where(Beneficiary.is_active)
    totals = sent_totals(db, uid)
    return [{**show(b, rule), "total_sent_kobo": totals.get(f"beneficiary:{b.id}", 0)}
            for b, rule in db.execute(stmt.order_by(Beneficiary.created_at, Beneficiary.id))]


def history(bid):
    return (select(SplitAllocation, SplitExecution.created_at)
            .join(SplitExecution, SplitExecution.id == SplitAllocation.execution_id)
            .where(SplitAllocation.destination == f"beneficiary:{bid}",
                   SplitAllocation.allocated_kobo > 0)
            .order_by(SplitExecution.created_at.desc(), SplitAllocation.id.desc()))


def transfer(row):
    line, date = row
    return dict(id=line.id, created_at=date, amount_kobo=line.allocated_kobo,
                rule_name=line.rule_name, status=line.status, ledger_entry_id=line.ledger_entry_id)


@router.get("/{bid}")
def detail(bid: UUID, uid=Depends(owner), db=Depends(get_db)):
    b, rule = find(db, uid, bid, archived=True)
    recent = [transfer(row) for row in db.execute(history(bid).limit(5))]
    return {**show(b, rule), "recent_transfers": recent,
            "total_sent_kobo": sent_totals(db, uid).get(f"beneficiary:{bid}", 0)}


@router.get("/{bid}/transfers")
def transfers(bid: UUID, offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
              uid=Depends(owner), db=Depends(get_db)):
    find(db, uid, bid, archived=True)
    return [transfer(row) for row in db.execute(history(bid).offset(offset).limit(limit))]


@router.get("/{bid}/transfers/{transfer_id}")
def transfer_detail(bid: UUID, transfer_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    find(db, uid, bid, archived=True)
    row = db.execute(history(bid).where(SplitAllocation.id == transfer_id)).one_or_none()
    if not row:
        raise HTTPException(404, "Transfer not found")
    return transfer(row)


@router.put("/{bid}")
def edit_details(bid: UUID, body: Details, uid=Depends(owner), db=Depends(get_db)):
    """Bank details are immutable. Create another recipient for a different account."""
    lock(db, uid)
    b, rule = find(db, uid, bid)
    b.nickname, b.category, b.narration = body.name, body.category, body.narration
    return save(db, b, rule)


@router.delete("/{bid}", status_code=204)
def archive(bid: UUID, uid=Depends(owner), db=Depends(get_db)):
    lock(db, uid)
    b, rule = find(db, uid, bid)
    if rule:
        raise HTTPException(409, "Pause and delete the linked rule before removing this beneficiary")
    if db.execute(history(bid).where(SplitAllocation.status == "pending").limit(1)).first():
        raise HTTPException(409, "Resolve pending transfers before removing this beneficiary")
    b.is_active = False
    db.commit()
    return Response(status_code=204)
