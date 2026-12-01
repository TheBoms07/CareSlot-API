from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('patient', 'doctor', 'admin')",
            name="ck_users_role",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False)
    
    phone: Mapped[str | None] = mapped_column(
        String(30), nullable=True)
    
    hashed_password: Mapped[str] = mapped_column(
        String(255), nullable=False)
    
    role: Mapped[str] = mapped_column(
        String(20), default="patient", nullable=False)
    
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False)
    
    booking_blocked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)