"""Admin views and explicitly enabled sandbox card checkout."""
from app.services import kora_accounts as ka
from app.api import checkout
import logging
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select

from app.api import beneficiaries, rules, split_history, transactions, wallets
from app.api.auth import confirmed_user, is_staff
from app.api.onboarding import summary
from app.core.database import get_db
from app.models import Profile, SalaryAccount, SalaryPayment, KYCVerification

router = APIRouter(prefix="/admin", tags=["Administration"])
log = logging.getLogger("uvicorn.error")


def staff(request: Request, response: Response, identity=Depends(confirmed_user), db=Depends(get_db)):
    uid = identity[0]
    p = db.get(Profile, uid)
    allowed = is_staff(p)
    log.info("PaySplit admin actor=%s route=%s allowed=%s", uid, request.url.path, allowed)
    if not allowed:
        raise HTTPException(403, "Administrator access required")
    response.headers["Cache-Control"] = "no-store"
    return uid


def customers():
    k = KYCVerification
    last = (select(k.id).where(k.user_id == Profile.id).order_by(k.created_at.desc(), k.id.desc())
            .limit(1).correlate(Profile).scalar_subquery())
    return (select(Profile, k, SalaryAccount).select_from(Profile)
            .outerjoin(k, k.id == last).outerjoin(SalaryAccount, SalaryAccount.user_id == Profile.id))


def card(p, k, a, *, display=True):
    state = summary(p, k, a)
    reason = None
    if not p.is_active:
        reason = "Inactive profile"
    elif not state["kyc_complete"] or p.country != "NG":
        reason = "Complete identity and liveness checks"
    elif not a or a.status != "active" or not a.account_number or a.provider not in ("hepaid", ka.PROVIDER):
        reason = "Active sandbox salary account required"
    number, bank = (a.account_number, a.bank_name) if a else (None, None)
    if display and not reason and ka.primary(p.id, a):
        try:
            number, bank, _ = ka.destination(a)
        except HTTPException:
            number, bank = None, None
            reason = "Kora account unavailable. Refresh before submitting a deposit."
    return dict(id=p.id, email=p.email, name=" ".join(filter(None, [p.first_name, p.last_name])),
                created_at=p.created_at, active=p.is_active, setup=state, blocked_reason=reason,
                bank=bank,
                account="******" + number[-4:] if number else None)


@router.get("/overview")
def overview(actor=Depends(staff), db=Depends(get_db)):
    total = db.scalar(select(func.count(Profile.id)))
    k = KYCVerification
    verified = db.scalar(customers().where(k.status == "approved", k.liveness_verified.is_(True),
        Profile.first_name != "", Profile.last_name != "", Profile.phone_number != "",
        Profile.country != "").with_only_columns(func.count(Profile.id)))
    salary = db.scalar(select(func.sum(SalaryPayment.amount_kobo)))
    return dict(users=total, verified=verified, unverified=total-verified,
                payments=db.scalar(select(func.count(SalaryPayment.id))), confirmed_salary_kobo=int(salary or 0), currency="NGN")


@router.get("/users")
def users(search: str = Query("", max_length=150), offset: int = Query(0, ge=0),
          actor=Depends(staff), db=Depends(get_db)):
    stmt = customers()
    if search.strip():
        term = search.strip().lower()
        stmt = stmt.where(func.lower(Profile.email).contains(term, autoescape=True) |
                          func.lower(Profile.first_name).contains(term, autoescape=True) |
                          func.lower(Profile.last_name).contains(term, autoescape=True))
    return [card(*r) for r in db.execute(stmt.order_by(Profile.created_at.desc(), Profile.id).offset(offset).limit(25))]


@router.get("/users/{uid}")
def user(uid: UUID, actor=Depends(staff), db=Depends(get_db)):
    row = db.execute(customers().where(Profile.id == uid)).one_or_none()
    if not row:
        raise HTTPException(404, "User not found")
    use_kora = ka.primary(uid, row[2])
    return dict(checkout_enabled=use_kora or checkout.eligible(uid),
                checkout_provider="kora" if use_kora else "monnify", profile=card(*row), wallets=wallets.overview(db, uid),
                beneficiaries=[beneficiaries.show(*r) for r in db.execute(beneficiaries.records(uid))],
                rules=[rules.describe(r, None) for r in db.execute(rules.query(uid))],
                splits=split_history.history(limit=25, offset=0, uid=uid, db=db))


@router.get("/salaries")
def salaries(uid: UUID | None = None, start: date | None = None, end: date | None = None,
             offset: int = Query(0, ge=0), actor=Depends(staff), db=Depends(get_db)):
    if start and end and start > end:
        raise HTTPException(422, "Invalid date range")
    p, a = SalaryPayment, SalaryAccount
    stmt = select(p, a.user_id).join(a, p.salary_account_id == a.id)
    if uid:
        stmt = stmt.where(a.user_id == uid)
    if start and start != date.min:
        stmt = stmt.where(p.recorded_at >= transactions.midnight(start))
    if end and end != date.max:
        stmt = stmt.where(p.recorded_at < transactions.midnight(date.fromordinal(end.toordinal()+1)))
    return [dict(id=r.id, user_id=user_id, amount_kobo=r.amount_kobo, recorded_at=r.recorded_at,
                 reference=r.payment_reference, provider=r.provider, status="confirmed")
            for r, user_id in db.execute(stmt.order_by(p.recorded_at.desc(), p.id).offset(offset).limit(25))]


@router.get("/users/{uid}/splits/{run_id}")
def run(uid: UUID, run_id: UUID, actor=Depends(staff), db=Depends(get_db)):
    return split_history.detail(run_id, uid, db)


@router.post("/users/{uid}/salary-review")
def salary_review(uid: UUID, body: checkout.Review, actor=Depends(staff), db=Depends(get_db)):
    return checkout.review(db, uid, body.amount_kobo)


@router.post("/users/{uid}/salary-checkout")
def salary_checkout(uid: UUID, body: checkout.Confirm, actor=Depends(staff), db=Depends(get_db)):
    return checkout.start(db, uid, actor, body)
