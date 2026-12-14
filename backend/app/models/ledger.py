"""NGN ledger. One immutable row holds both sides of a posting."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, String, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDMixin


class LedgerAccount(UUIDMixin, Base):
    __tablename__ = "ledger_accounts"
    user_id: Mapped[UUID] = mapped_column(ForeignKey("profiles.id"))
    kind: Mapped[str] = mapped_column(String(16))
    wallet_id: Mapped[UUID | None] = mapped_column(ForeignKey("wallets.id"), unique=True)
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_ledger_owner_account"),
        CheckConstraint("kind IN ('salary','wallet','clearing','pending')",
                        name="ck_ledger_kind"),
        CheckConstraint("(kind = 'wallet') = (wallet_id IS NOT NULL)",
                        name="ck_ledger_wallet"),
        Index("uq_ledger_singletons", "user_id", "kind", unique=True,
              postgresql_where=text("wallet_id IS NULL"),
              sqlite_where=text("wallet_id IS NULL")),
    )


class LedgerEntry(UUIDMixin, Base):
    __tablename__ = "ledger_entries"
    user_id: Mapped[UUID]
    debit_id: Mapped[UUID]
    credit_id: Mapped[UUID]
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    reference: Mapped[str] = mapped_column(String(200), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        ForeignKeyConstraint(["user_id", "debit_id"], ["ledger_accounts.user_id", "ledger_accounts.id"]),
        ForeignKeyConstraint(["user_id", "credit_id"], ["ledger_accounts.user_id", "ledger_accounts.id"]),
        CheckConstraint("amount_kobo > 0 AND debit_id <> credit_id", name="ck_ledger_pair"),
        Index("ix_ledger_debit", "user_id", "debit_id"),
        Index("ix_ledger_credit", "user_id", "credit_id"),
    )
