import uuid

from sqlalchemy import (
    String,
    ForeignKey,
    Boolean,
    UniqueConstraint,
    false,
    true
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDMixin, TimestampMixin


class Beneficiary(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "beneficiaries"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "bank_code",
            "account_number",
            name="uq_beneficiary_bank_account"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    nickname: Mapped[str | None] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(24), server_default="Other")
    narration: Mapped[str | None] = mapped_column(String(150))

    account_name: Mapped[str] = mapped_column(String(200))
    account_number: Mapped[str] = mapped_column(String(30))
    bank_name: Mapped[str] = mapped_column(String(150))
    bank_code: Mapped[str] = mapped_column(String(30))

    provider_reference: Mapped[str | None] = mapped_column(
        String(255)
    )

    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        server_default=false(),
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default=true(),
        nullable=False
    )
