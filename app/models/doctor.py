from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Doctor(Base):
    __tablename__ = "doctors"

    __table_args__ = (
        CheckConstraint(
            "slot_minutes IN (15, 30, 60)",
            name="ck_doctors_slot_minutes"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        unique=True,
        nullable=False)

    specialty: Mapped[str] = mapped_column(
        String(100),
        nullable=False)

    bio: Mapped[str | None] = mapped_column(
        Text,
        nullable=True)

    slot_minutes: Mapped[int] = mapped_column(
        Integer,
        default=30,
        nullable=False)