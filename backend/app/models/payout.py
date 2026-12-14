from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Payout(TimestampMixin, Base):
    __tablename__ = "beneficiary_payouts"
    allocation_id: Mapped[UUID] = mapped_column(ForeignKey("split_allocations.id"), primary_key=True)
    rule_id: Mapped[UUID]
    state: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    version: Mapped[int] = mapped_column(default=0)
    submissions: Mapped[int] = mapped_column(default=0)

    @property
    def reference(self):
        return f"ps-{self.allocation_id.hex}"


class PayoutAttempt(UUIDMixin, Base):
    __tablename__ = "payout_attempts"
    __table_args__ = (UniqueConstraint("allocation_id", "version", name="uq_payout_version"),)
    allocation_id: Mapped[UUID] = mapped_column(ForeignKey("beneficiary_payouts.allocation_id"))
    version: Mapped[int]
    operation: Mapped[str] = mapped_column(String(16))
    outcome: Mapped[str] = mapped_column(String(24), default="started")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
