from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Index,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Appointment(Base):
    __tablename__ = "appointments"

    __table_args__ = (
        CheckConstraint(
            "status IN ('booked', 'cancelled', 'completed', 'no_show')",
            name="ck_appointments_status"
        ),
        CheckConstraint(
            "appointment_type IN ('in_person', 'video')",
            name="ck_appointments_type"
        ),
        CheckConstraint(
            "ends_at > starts_at",
            name="ck_appointments_valid_dates"
        ),
        Index(
            "uq_doctor_active_appointment",
            "doctor_id",
            "starts_at",
            unique=True,
            postgresql_where=text(
                "status IN ('booked', 'completed')"
            )
        ),
        ExcludeConstraint(
            ("doctor_id", "="),
            (
                text("tstzrange(starts_at, ends_at, '[)')"),
                "&&"
            ),
            using="gist",
            where=text("status IN ('booked', 'completed')"),
            name="ex_doctor_appointment_overlap"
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

    doctor_id: Mapped[int] = mapped_column(
        ForeignKey("doctors.id"),
        nullable=False
    )

    subscription_id: Mapped[int | None] = mapped_column(
        ForeignKey("subscriptions.id"),
        nullable=True
    )

    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="booked",
        nullable=False
    )

    appointment_type: Mapped[str] = mapped_column(
        String(20),
        default="in_person",
        server_default="in_person",
        nullable=False
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )