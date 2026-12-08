from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Subscription(Base):
    __tablename__ = "subscriptions"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'scheduled', 'active', 'expired', 'cancelled')",
            name="ck_subscriptions_status"
        ),
        CheckConstraint(
            "price_kobo >= 0",
            name="ck_subscriptions_price"
        ),
        CheckConstraint(
            "duration_days > 0",
            name="ck_subscriptions_duration"
        ),
        CheckConstraint(
            "video_consultations_included >= 0",
            name="ck_subscriptions_consultations_included"
        ),
        CheckConstraint(
            "video_consultations_used >= 0 "
            "AND video_consultations_reserved >= 0 "
            "AND video_consultations_used + video_consultations_reserved "
            "<= video_consultations_included",
            name="ck_subscriptions_consultations_balance"
        ),
        CheckConstraint(
            "(starts_at IS NULL AND ends_at IS NULL) OR "
            "(starts_at IS NOT NULL AND ends_at IS NOT NULL "
            "AND ends_at > starts_at)",
            name="ck_subscriptions_valid_dates"
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True
    )

    patient_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False
    )

    plan_id: Mapped[int] = mapped_column(
        ForeignKey("subscription_plans.id"),
        nullable=False
    )

    price_kobo: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    duration_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    video_consultations_included: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    video_consultations_used: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False
    )

    video_consultations_reserved: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False
    )

    messaging_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False
    )

    payment_reference: Mapped[str | None] = mapped_column(
        String(100),
        unique=True,
        nullable=True
    )

    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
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