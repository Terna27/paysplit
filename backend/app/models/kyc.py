import uuid
from datetime import datetime

from sqlalchemy import (
    String,
    ForeignKey,
    DateTime,
    Boolean,
    CheckConstraint,
    false
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import UUIDMixin, TimestampMixin


class KYCVerification(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "kyc_verifications"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','in_review','approved','rejected')",
            name="ck_kyc_status"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    provider: Mapped[str] = mapped_column(String(50))

    provider_reference: Mapped[str | None] = mapped_column(
        String(255),
        unique=True
    )

    verification_type: Mapped[str] = mapped_column(String(30))

    status: Mapped[str] = mapped_column(
        String(30),
        server_default="pending",
        nullable=False
    )

    liveness_verified: Mapped[bool] = mapped_column(
        Boolean,
        server_default=false(),
        nullable=False
    )

    rejection_reason: Mapped[str | None] = mapped_column(
        String(500)
    )

    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
