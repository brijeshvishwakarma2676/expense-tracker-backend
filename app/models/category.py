from sqlalchemy import BigInteger, String, CHAR, Boolean, ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin, SoftDeleteMixin

class Category(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="RESTRICT", onupdate="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    color: Mapped[str] = mapped_column(CHAR(7), server_default="#6366F1", nullable=False)
    icon: Mapped[str] = mapped_column(String(30), server_default="tag", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, server_default=text("0"), nullable=False)
    
    user = relationship("User", back_populates="categories")
    expenses = relationship("Expense", back_populates="category")
    budgets = relationship("Budget", back_populates="category")

    __table_args__ = (
        Index("ix_categories_user_active", "user_id", "deleted_at"),
    )
