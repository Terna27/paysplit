from uuid import UUID
from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class HePaidReceipt(Base):
    __tablename__ = "hepaid_receipts"
    __table_args__ = (CheckConstraint("fee_kobo >= 0 AND gross_kobo > fee_kobo", name="ck_hepaid_amounts"),)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("salary_payments.id"), primary_key=True)
    gross_kobo: Mapped[int] = mapped_column(BigInteger)
    fee_kobo: Mapped[int] = mapped_column(BigInteger)
    outcome: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(200))
