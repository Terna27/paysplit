import uuid

from sqlalchemy import CheckConstraint, String, Boolean, Uuid, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin


from sqlalchemy import Column, ForeignKey, MetaData, Table


# Supabase manages this table independently.
auth_users = Table(
    "users",
    MetaData(),
    Column("id", Uuid, primary_key=True),
    schema="auth"
)


class Profile(TimestampMixin, Base):
    __tablename__ = "profiles"

    # Uses the same UUID as the Supabase Auth user.
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey(
            auth_users.c.id,
            name="fk_profiles_auth_user",
            ondelete="RESTRICT"
        ),
        primary_key=True
    )

    email: Mapped[str] = mapped_column(
        String(320),
        unique=True,
        nullable=False
    )

    expected_salary_day: Mapped[int | None] = mapped_column(
        CheckConstraint("expected_salary_day BETWEEN 1 AND 31", name="ck_profile_salary_day")
    )
    first_name: Mapped[str | None] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    phone_number: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(2))

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        server_default=true(),
        nullable=False
    )

    is_admin: Mapped[bool] = mapped_column(
        Boolean,
        server_default=false(),
        nullable=False
    )
