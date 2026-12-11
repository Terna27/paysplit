import uuid

from sqlalchemy import (
    String,
    ForeignKey,
    BigInteger,
    Boolean,
    CheckConstraint,
    UniqueConstraint,
    true
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDMixin, TimestampMixin


class Wallet(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "wallets"

    __table_args__ = (
        CheckConstraint(
            "target_amount_kobo IS NULL OR target_amount_kobo > 0",
            name="ck_wallet_positive_target"
        ),
        UniqueConstraint(
            "user_id",
            "name",
            name="uq_wallet_user_name"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(String(500))

    target_amount_kobo: Mapped[int | None] = mapped_column(
        BigInteger
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        server_default="NGN"
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default=true(),
        nullable=False
    )
