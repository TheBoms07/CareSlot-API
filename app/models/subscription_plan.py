from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    __table_args__ = (
        CheckConstraint(
            "price_kobo >= 0",
            name="ck_subscription_plans_price"
        ),
        CheckConstraint(
            "duration_days > 0",
            name="ck_subscription_plans_duration"
        ),
        CheckConstraint(
            "video_consultations >= 0",
            name="ck_subscription_plans_consultations"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    price_kobo: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    duration_days: Mapped[int] = mapped_column(
        Integer,
        default=30,
        nullable=False
    )

    video_consultations: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    messaging_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
