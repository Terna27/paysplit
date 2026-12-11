"""One run per confirmed salary deposit. Each line keeps its original rule details."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDMixin


class SplitExecution(UUIDMixin, Base):
    __tablename__ = "split_executions"
    __table_args__ = (CheckConstraint("trigger IN ('automatic','manual')", name="ck_execution_trigger"),)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("salary_payments.id"), unique=True)
    trigger: Mapped[str] = mapped_column(String(16))
    remaining_kobo: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SplitAllocation(UUIDMixin, Base):
    __tablename__ = "split_allocations"
    __table_args__ = (
        UniqueConstraint("execution_id", "destination", name="uq_execution_destination"),
        CheckConstraint("requested_kobo >= 0 AND allocated_kobo >= 0 AND allocated_kobo <= requested_kobo",
                        name="ck_allocation_amounts"),
    )
    execution_id: Mapped[UUID] = mapped_column(ForeignKey("split_executions.id"))
    rule_name: Mapped[str] = mapped_column(String(100))
    destination: Mapped[str] = mapped_column(String(80))
    priority: Mapped[int]
    requested_kobo: Mapped[int] = mapped_column(BigInteger)
    available_before_kobo: Mapped[int] = mapped_column(BigInteger)
    allocated_kobo: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(40))
    ledger_entry_id: Mapped[UUID | None] = mapped_column(ForeignKey("ledger_entries.id"), unique=True)
