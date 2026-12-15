"""Review saved inactive rules before explicitly authorizing future executions."""
from datetime import timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from app.services import kora_payouts as kp
from app.api.wallets import owner
from app.api.onboarding import read_state, summary
from app.core.database import get_db
from app.models import Wallet, WalletCategory, Beneficiary, SplitRule, Profile
from app.services.split_engine import Rule, preview

router = APIRouter(prefix="/split-rules", tags=["Split Rules"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    wallet_id: UUID | None = None
    beneficiary_id: UUID | None = None
    priority: int = Field(strict=True, ge=1, le=10)
    fixed_kobo: int | None = Field(None, strict=True, gt=0, le=2**63-1)
    basis_points: int | None = Field(None, strict=True, gt=0, le=10000)

    @model_validator(mode="after")
    def validate_rule(self):
        if bool(self.wallet_id) == bool(self.beneficiary_id):
            raise ValueError("Select exactly one destination")
        if (self.fixed_kobo is None) == (self.basis_points is None):
            raise ValueError("Select exactly one allocation method")
        return self


class Simulation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    salary_kobo: int = Field(strict=True, gt=0, le=2**63-1)
    include_inactive_rule_id: UUID | None = None


def lock(db, uid):
    if not db.scalar(select(Profile.is_active).where(Profile.id == uid).with_for_update()):
        raise HTTPException(403, "Inactive profile")


def query(uid):
    return (select(SplitRule, Wallet, Beneficiary, WalletCategory.category)
            .select_from(SplitRule).outerjoin(Wallet, SplitRule.wallet_id == Wallet.id)
            .outerjoin(Beneficiary, SplitRule.beneficiary_id == Beneficiary.id)
            .outerjoin(WalletCategory, WalletCategory.wallet_id == Wallet.id)
            .where(or_(Wallet.user_id == uid, Beneficiary.user_id == uid))
            .order_by(SplitRule.priority, SplitRule.created_at, SplitRule.wallet_id, SplitRule.beneficiary_id))


def get(db, uid, rid):
    row = db.execute(query(uid).where(SplitRule.id == rid)).one_or_none()
    if row is None:
        raise HTTPException(404, "Rule not found")
    return row


def restriction(db, uid):
    p, k, a = read_state(db, uid)
    if not summary(p, k, a)["kyc_complete"]:
        return "Complete KYC and liveness verification"
    if not a or a.status != "active":
        return "Active salary account required"


def describe(row, blocked):
    r, w, b, category = row
    if b and (b.provider_reference or "").startswith(kp.TAG) and not kp.allowed(b, b.user_id):
        blocked = "Kora sandbox payouts unavailable"
    if not (w or b).is_active or (w and w.currency != "NGN") or (b and not b.is_verified):
        blocked = "Destination unavailable or unverified"
    return dict(id=r.id, name=r.name, priority=r.priority, wallet_id=r.wallet_id,
                beneficiary_id=r.beneficiary_id, destination=w.name if w else b.nickname or b.account_name,
                category=(category or "Other") if w else b.category, fixed_kobo=r.fixed_kobo,
                basis_points=r.basis_points, active=r.active, blocked_reason=blocked)


@router.get("")
def list_rules(uid=Depends(owner), db=Depends(get_db)):
    reason = restriction(db, uid)
    return [describe(row, reason) for row in db.execute(query(uid))]


@router.get("/{rule_id}")
def details(rule_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    return describe(get(db, uid, rule_id), restriction(db, uid))


def save(db, uid, body, rid=None):
    lock(db, uid)
    rule = get(db, uid, rid)[0] if rid else SplitRule()
    model = Wallet if body.wallet_id else Beneficiary
    target = db.scalar(select(model).where(model.id == (body.wallet_id or body.beneficiary_id),
                                          model.user_id == uid, model.is_active))
    if not target:
        raise HTTPException(404, "Destination not found")
    for key, value in body.model_dump().items():
        setattr(rule, key, value)
    rule.active = False
    db.add(rule)
    try:
        db.flush()
        result = describe(get(db, uid, rule.id), restriction(db, uid))
        db.commit()
        return result
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Destination already has a rule. Edit the existing rule.") from None


@router.post("", status_code=201)
def create(body: Input, uid=Depends(owner), db=Depends(get_db)):
    return save(db, uid, body)


@router.put("/{rule_id}")
def replace_and_deactivate(rule_id: UUID, body: Input, uid=Depends(owner), db=Depends(get_db)):
    return save(db, uid, body, rule_id)


@router.post("/{rule_id}/activate")
def confirm_activation(rule_id: UUID, reviewed: Input, uid=Depends(owner), db=Depends(get_db)):
    lock(db, uid)
    row = get(db, uid, rule_id)
    if any(getattr(row[0], k) != v for k, v in reviewed.model_dump().items()):
        raise HTTPException(409, "Rule changed. Review it again.")
    result = describe(row, restriction(db, uid))
    if result["blocked_reason"]:
        raise HTTPException(409, result["blocked_reason"])
    row[0].active = True
    db.commit()
    return {**result, "active": True}


@router.post("/{rule_id}/pause")
def pause(rule_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    lock(db, uid)
    row = get(db, uid, rule_id)
    row[0].active = False
    result = describe(row, restriction(db, uid))
    db.commit()
    return result


@router.delete("/{rule_id}", status_code=204)
def delete_inactive(rule_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    lock(db, uid)
    rule = get(db, uid, rule_id)[0]
    if rule.active:
        raise HTTPException(409, "Pause before deleting")
    db.delete(rule)
    db.commit()
    return Response(status_code=204)


@router.post("/preview")
def simulate(body: Simulation, uid=Depends(owner), db=Depends(get_db)):
    rules = []
    found = False
    for r, w, b, _ in db.execute(query(uid)):
        selected = r.id == body.include_inactive_rule_id
        found |= selected
        if not (r.active or selected):
            continue
        created = r.created_at
        destination = f"wallet:{w.id}" if w else f"beneficiary:{b.id}"
        rules.append(Rule(destination, r.priority, created if created.tzinfo else
                          created.replace(tzinfo=timezone.utc), r.fixed_kobo, r.basis_points))
    if body.include_inactive_rule_id and not found:
        raise HTTPException(404, "Rule not found")
    return preview(body.salary_kobo, rules)
