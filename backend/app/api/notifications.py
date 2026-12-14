"""Private inbox. Never return provider references or identity documents."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from pydantic import BaseModel, ConfigDict, Field
from app.api.onboarding import read_state
from app.models.notification import ReminderPreference

from app.api.wallets import owner
from app.core.database import get_db
from app.models import Notification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def view(row):
    return dict(id=row.id, kind=row.kind, message=row.message,
                created_at=row.created_at, read_at=row.read_at)


@router.get("")
def inbox(unread_only: bool = False, limit: int = Query(25, ge=1, le=100),
          offset: int = Query(0, ge=0), uid=Depends(owner), db=Depends(get_db)):
    n = Notification
    query = select(n).where(n.user_id == uid)
    unread = query.where(n.read_at.is_(None))
    count = db.scalar(unread.with_only_columns(func.count(n.id)))
    rows = (unread if unread_only else query).order_by(n.created_at.desc(), n.id.desc())
    return dict(unread_count=count, items=[view(r) for r in db.scalars(rows.limit(limit).offset(offset))])


@router.put("/{notification_id}/read")
def mark_read(notification_id: UUID, uid=Depends(owner), db=Depends(get_db)):
    row = db.scalar(select(Notification).where(Notification.user_id == uid,
                    Notification.id == notification_id).with_for_update())
    if not row:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = func.now()
        db.flush()
    result = view(row)
    db.commit()
    return result


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    payday_days_before: int | None = Field(..., strict=True, ge=1, le=7)


@router.get("/preferences")
def preferences(uid=Depends(owner), db=Depends(get_db)):
    row = db.get(ReminderPreference, uid)
    return Preferences(payday_days_before=row.days_before if row else None)


@router.put("/preferences")
def update_preferences(body: Preferences, uid=Depends(owner), db=Depends(get_db)):
    """Set an in-app payday reminder 1–7 days ahead. Use null to disable."""
    read_state(db, uid, lock=True)
    db.merge(ReminderPreference(user_id=uid, days_before=body.payday_days_before))
    db.commit()
    return body


@router.get("/monthly-summary")
def monthly_summary(month: str = Query(..., pattern=r"^(?:19|20)[0-9]{2}-(?:0[1-9]|1[0-2])$"),
                    uid=Depends(owner), db=Depends(get_db)):
    """Lagos calendar month. Deposits use receipt date, splits use execution date and current status."""
    from app.monthly_summary import report
    return report(db, uid, month)
