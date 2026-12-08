from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_active_user
from app.database import get_db

from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.availability_rule import AvailabilityRule
from app.models.time_off import TimeOff
from app.models.subscription import Subscription

from app.schemas.appointment import (
    AppointmentCreate,
    AppointmentResponse,
    AppointmentReschedule,
    AppointmentStatusUpdate,
    AppointmentNotesUpdate,
)


router = APIRouter(
    prefix="/appointments",
    tags=["Appointments"]
)


def commit_changes(db: Session, detail: str):
    """Commit database changes and handle integrity errors."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail
        )


def get_locked_appointment(db: Session, appointment_id: int):
    """Get an appointment while locking its database row."""
    return db.scalar(
        select(Appointment)
        .where(Appointment.id == appointment_id)
        .with_for_update()
    )


def release_video_reservation(
    db: Session,
    appointment: Appointment,
    completed: bool = False
):
    """
    Release a reserved video consultation.

    If completed=True, count the consultation as used.
    Otherwise, return it to the patient's allowance.
    """

    if (
        appointment.appointment_type != "video"
        or appointment.subscription_id is None
    ):
        return

    subscription = db.scalar(
        select(Subscription)
        .where(Subscription.id == appointment.subscription_id)
        .with_for_update()
    )

    if not subscription:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The subscription linked to this appointment was not found"
        )

    if subscription.video_consultations_reserved <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No reserved consultation is available to release"
        )

    subscription.video_consultations_reserved -= 1

    if completed:
        subscription.video_consultations_used += 1


@router.get("/protected")
def protected_appointments(
    current_user=Depends(get_current_active_user)
):
    return {
        "message": "You are authenticated and can access appointments!",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role
        }
    }


@router.post(
    "/",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED
)
def create_appointment(
    appointment_data: AppointmentCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    if current_user.role != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can book appointments"
        )

    doctor = db.get(Doctor, appointment_data.doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    starts_at = appointment_data.starts_at

    if starts_at.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment date must include a timezone"
        )

    now = datetime.now(timezone.utc)

    if starts_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot book an appointment in the past"
        )

    ends_at = starts_at + timedelta(
        minutes=doctor.slot_minutes
    )

    # Check whether the doctor is available.

    weekday = starts_at.weekday()

    appointment_start = starts_at.timetz().replace(tzinfo=None)
    appointment_end = ends_at.timetz().replace(tzinfo=None)

    availability = db.scalar(
        select(AvailabilityRule).where(
            AvailabilityRule.doctor_id == doctor.id,
            AvailabilityRule.weekday == weekday,
            AvailabilityRule.start_time <= appointment_start,
            AvailabilityRule.end_time >= appointment_end
        )
    )

    if not availability:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Doctor is not available at this time"
        )

    # Check whether the doctor has time off.

    time_off = db.scalar(
        select(TimeOff).where(
            TimeOff.doctor_id == doctor.id,
            TimeOff.starts_at < ends_at,
            TimeOff.ends_at > starts_at
        )
    )

    if time_off:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Doctor is unavailable during this period"
        )

    # Check for appointment conflicts.

    conflict = db.scalar(
        select(Appointment).where(
            Appointment.doctor_id == doctor.id,
            Appointment.status.in_(["booked", "completed"]),
            Appointment.starts_at < ends_at,
            Appointment.ends_at > starts_at
        )
    )

    if conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This appointment time is already booked"
        )

    # Reserve a consultation if this is a video appointment.

    subscription_id = None

    if appointment_data.appointment_type == "video":

        subscription = db.scalar(
            select(Subscription)
            .where(
                Subscription.patient_id == current_user.id,
                Subscription.status == "active",
                Subscription.starts_at <= now,
                Subscription.ends_at > now
            )
            .order_by(Subscription.ends_at.desc())
            .with_for_update()
        )

        if not subscription:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    "An active subscription is required to book a video "
                    "consultation. Individual consultation payments are "
                    "not yet available."
                )
            )

        available_consultations = (
            subscription.video_consultations_included
            - subscription.video_consultations_used
            - subscription.video_consultations_reserved
        )

        if available_consultations <= 0:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You have used all your video consultations in this subscription"
            )

        subscription.video_consultations_reserved += 1
        subscription_id = subscription.id

    # Create the appointment.

    new_appointment = Appointment(
        patient_id=current_user.id,
        doctor_id=doctor.id,
        subscription_id=subscription_id,
        starts_at=starts_at,
        ends_at=ends_at,
        appointment_type=appointment_data.appointment_type,
        reason=appointment_data.reason,
        status="booked"
    )

    db.add(new_appointment)

    commit_changes(
        db,
        "This appointment time is already booked"
    )

    db.refresh(new_appointment)

    return new_appointment


@router.get(
    "/",
    response_model=list[AppointmentResponse]
)
def get_my_appointments(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    statement = select(Appointment)

    if current_user.role == "patient":
        statement = statement.where(
            Appointment.patient_id == current_user.id
        )

    elif current_user.role == "doctor":
        doctor = db.scalar(
            select(Doctor).where(
                Doctor.user_id == current_user.id
            )
        )

        if not doctor:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Doctor profile not found"
            )

        statement = statement.where(
            Appointment.doctor_id == doctor.id
        )

    elif current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to view appointments"
        )

    statement = statement.order_by(Appointment.starts_at)

    return db.scalars(statement).all()


@router.get(
    "/{appointment_id}",
    response_model=AppointmentResponse
)
def get_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    appointment = db.get(Appointment, appointment_id)

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    if current_user.role == "patient":
        if appointment.patient_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access another patient's appointment"
            )

    elif current_user.role == "doctor":
        doctor = db.scalar(
            select(Doctor).where(
                Doctor.user_id == current_user.id
            )
        )

        if not doctor or appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot access this appointment"
            )

    elif current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to access appointments"
        )

    return appointment


@router.patch("/{appointment_id}/cancel")
def cancel_appointment(
    appointment_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    appointment = get_locked_appointment(db, appointment_id)

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    if current_user.role == "patient":
        if appointment.patient_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot cancel another patient's appointment"
            )

    elif current_user.role == "doctor":
        doctor = db.scalar(
            select(Doctor).where(
                Doctor.user_id == current_user.id
            )
        )

        if not doctor or appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot cancel this appointment"
            )

    elif current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not allowed to cancel appointments"
        )

    if appointment.status != "booked":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only booked appointments can be cancelled"
        )

    # Return the reserved consultation if this was a video appointment.

    release_video_reservation(
        db,
        appointment
    )

    appointment.status = "cancelled"

    commit_changes(
        db,
        "Could not cancel this appointment"
    )

    db.refresh(appointment)

    return {
        "message": "Appointment cancelled successfully",
        "appointment": appointment
    }


@router.patch(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse
)
def reschedule_appointment(
    appointment_id: int,
    reschedule_data: AppointmentReschedule,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    appointment = db.get(Appointment, appointment_id)

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    if current_user.role != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can reschedule appointments"
        )

    if appointment.patient_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot reschedule another patient's appointment"
        )

    if appointment.status != "booked":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only booked appointments can be rescheduled"
        )

    doctor = db.get(Doctor, appointment.doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    new_starts_at = reschedule_data.starts_at

    if new_starts_at.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Appointment date must include a timezone"
        )

    if new_starts_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot reschedule an appointment to a date in the past"
        )

    new_ends_at = new_starts_at + timedelta(
        minutes=doctor.slot_minutes
    )

    weekday = new_starts_at.weekday()

    appointment_start = new_starts_at.timetz().replace(tzinfo=None)
    appointment_end = new_ends_at.timetz().replace(tzinfo=None)

    availability = db.scalar(
        select(AvailabilityRule).where(
            AvailabilityRule.doctor_id == doctor.id,
            AvailabilityRule.weekday == weekday,
            AvailabilityRule.start_time <= appointment_start,
            AvailabilityRule.end_time >= appointment_end
        )
    )

    if not availability:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Doctor is not available at this time"
        )

    time_off = db.scalar(
        select(TimeOff).where(
            TimeOff.doctor_id == doctor.id,
            TimeOff.starts_at < new_ends_at,
            TimeOff.ends_at > new_starts_at
        )
    )

    if time_off:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Doctor is unavailable during this period"
        )

    conflict = db.scalar(
        select(Appointment).where(
            Appointment.doctor_id == doctor.id,
            Appointment.id != appointment.id,
            Appointment.status.in_(["booked", "completed"]),
            Appointment.starts_at < new_ends_at,
            Appointment.ends_at > new_starts_at
        )
    )

    if conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This appointment time is already booked"
        )

    appointment.starts_at = new_starts_at
    appointment.ends_at = new_ends_at

    commit_changes(
        db,
        "This appointment time is already booked"
    )

    db.refresh(appointment)

    return appointment


@router.patch(
    "/{appointment_id}/status",
    response_model=AppointmentResponse
)
def update_appointment_status(
    appointment_id: int,
    status_data: AppointmentStatusUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    appointment = get_locked_appointment(db, appointment_id)

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    if current_user.role not in ["doctor", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only doctors and admins can update appointment status"
        )

    if current_user.role == "doctor":
        doctor = db.scalar(
            select(Doctor).where(
                Doctor.user_id == current_user.id
            )
        )

        if not doctor or appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot update this appointment"
            )

    if appointment.status != "booked":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only booked appointments can have their status updated"
        )

    # Completed consultations consume the reservation.
    # No-show consultations release the reservation.

    if status_data.status == "completed":
        release_video_reservation(
            db,
            appointment,
            completed=True
        )

    elif status_data.status == "no_show":
        release_video_reservation(
            db,
            appointment
        )

    appointment.status = status_data.status

    commit_changes(
        db,
        "Could not update this appointment's status"
    )

    db.refresh(appointment)

    return appointment


@router.patch(
    "/{appointment_id}/notes",
    response_model=AppointmentResponse
)
def update_appointment_notes(
    appointment_id: int,
    notes_data: AppointmentNotesUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    appointment = db.get(Appointment, appointment_id)

    if not appointment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment not found"
        )

    if current_user.role not in ["doctor", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only doctors and admins can update appointment notes"
        )

    if current_user.role == "doctor":
        doctor = db.scalar(
            select(Doctor).where(
                Doctor.user_id == current_user.id
            )
        )

        if not doctor or appointment.doctor_id != doctor.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot update notes for this appointment"
            )

    if appointment.status not in ["booked", "completed"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Notes cannot be updated for this appointment"
        )

    appointment.notes = notes_data.notes

    commit_changes(
        db,
        "Could not update appointment notes"
    )

    db.refresh(appointment)

    return appointment