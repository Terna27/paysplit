from uuid import UUID
from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class WalletCategory(Base):
    __tablename__ = "wallet_categories"
    wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id", ondelete="CASCADE"), primary_key=True)
    category: Mapped[str] = mapped_column(String(24))
