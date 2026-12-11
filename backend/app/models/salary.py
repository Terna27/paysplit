from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDMixin


class SalaryPayment(UUIDMixin, Base):
    """A confirmed NGN credit to a dedicated collection account."""
    __tablename__ = "salary_payments"
    __table_args__ = (
        UniqueConstraint("provider", "payment_reference", name="uq_salary_provider_payment"),
        CheckConstraint("amount_kobo > 0", name="ck_salary_positive"),
    )
    salary_account_id: Mapped[UUID] = mapped_column(ForeignKey("salary_accounts.id"), index=True)
    provider: Mapped[str] = mapped_column(String(50))
    payment_reference: Mapped[str] = mapped_column(String(180))
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    ledger_entry_id: Mapped[UUID] = mapped_column(ForeignKey("ledger_entries.id"), unique=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SplitRule(UUIDMixin, Base):
    __tablename__ = "split_rules"
    __table_args__ = (
        CheckConstraint("(wallet_id IS NULL) <> (beneficiary_id IS NULL)", name="ck_rule_destination"),
        CheckConstraint("(fixed_kobo IS NULL) <> (basis_points IS NULL)", name="ck_rule_method"),
        CheckConstraint("(fixed_kobo IS NULL OR fixed_kobo > 0) AND priority BETWEEN 1 AND 10", name="ck_rule_fixed_priority"),
        CheckConstraint("basis_points BETWEEN 1 AND 10000", name="ck_rule_percentage"),
    )
    wallet_id: Mapped[UUID | None] = mapped_column(ForeignKey("wallets.id"), unique=True)
    beneficiary_id: Mapped[UUID | None] = mapped_column(ForeignKey("beneficiaries.id"), unique=True)
    # Ownership is inherited from the single linked destination.
    name: Mapped[str] = mapped_column(String(100))
    priority: Mapped[int]
    fixed_kobo: Mapped[int | None] = mapped_column(BigInteger)
    basis_points: Mapped[int | None]
    active: Mapped[bool] = mapped_column(Boolean, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
