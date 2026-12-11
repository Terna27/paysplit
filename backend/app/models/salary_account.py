import uuid

from sqlalchemy import String, ForeignKey, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDMixin, TimestampMixin


class SalaryAccount(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "salary_accounts"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','active','suspended','closed')",
            name="ck_salary_account_status"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="RESTRICT"),
        unique=True,
        nullable=False
    )

    provider: Mapped[str] = mapped_column(String(50))

    provider_reference: Mapped[str | None] = mapped_column(
        String(255),
        unique=True
    )

    account_name: Mapped[str | None] = mapped_column(String(200))
    account_number: Mapped[str | None] = mapped_column(String(30))
    bank_name: Mapped[str | None] = mapped_column(String(150))
    bank_code: Mapped[str | None] = mapped_column(String(30))

    currency: Mapped[str] = mapped_column(
        String(3),
        server_default="NGN"
    )

    status: Mapped[str] = mapped_column(
        String(20),
        server_default="pending"
    )
