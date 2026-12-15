from uuid import UUID
from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.base import TimestampMixin


class SandboxCheckout(TimestampMixin, Base):
    __tablename__ = "sandbox_checkouts"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("profiles.id"))
    account_id: Mapped[UUID] = mapped_column(ForeignKey("salary_accounts.id"))
    amount_kobo: Mapped[int] = mapped_column(BigInteger)
    transaction: Mapped[str | None] = mapped_column(String(180), unique=True)
    payment_id: Mapped[UUID | None] = mapped_column(ForeignKey("salary_payments.id"), unique=True)
