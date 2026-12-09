
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (
    get_current_active_user,
    get_current_admin_user,
)
from app.database import get_db
from app.models.appointment import Appointment
from app.models.availability_rule import AvailabilityRule
from app.models.doctor import Doctor
from app.models.time_off import TimeOff
from app.models.user import User
from app.schemas.doctor import (
    DoctorCreate,
    DoctorResponse,
    DoctorUpdate,
)


router = APIRouter(
    prefix="/doctors",
    tags=["Doctors"],
)


def build_doctor_response(doctor: Doctor, user: User) -> dict:
    return {
        "id": doctor.id,
        "user_id": doctor.user_id,
        "specialty": doctor.specialty,
        "bio": doctor.bio,
        "slot_minutes": doctor.slot_minutes,
        "user": {
            "id": user.id,
            "name": user.name,
        },
    }


def get_doctor_or_404(db: Session, doctor_id: int) -> Doctor:
    doctor = db.get(Doctor, doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found",
        )

    return doctor


def ensure_doctor_manager(
    doctor: Doctor,
    current_user: User,
):
    if current_user.role == "admin":
        return

    if (
        current_user.role == "doctor"
        and doctor.user_id == current_user.id
    ):
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You are not allowed to manage this doctor profile",
    )


@router.get("/protected")
def protected_doctors(
    current_user: User = Depends(get_current_active_user),
):
    return {
        "message": "You are authenticated!",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role,
        },
    }


@router.get(
    "/me",
    response_model=DoctorResponse,
)
def get_my_doctor_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if current_user.role != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is only available to doctors",
        )

    doctor = db.scalar(
        select(Doctor).where(Doctor.user_id == current_user.id)
    )

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found",
        )

    return build_doctor_response(doctor, current_user)


@router.patch(
    "/me",
    response_model=DoctorResponse,
)
def update_my_doctor_profile(
    doctor_data: DoctorUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if current_user.role != "doctor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only doctors can update their doctor profile",
        )

    doctor = db.scalar(
        select(Doctor).where(Doctor.user_id == current_user.id)
    )

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor profile not found",
        )

    update_data = doctor_data.model_dump(exclude_unset=True)

    if "specialty" in update_data:
        if update_data["specialty"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Specialty cannot be empty",
            )

        update_data["specialty"] = update_data["specialty"].strip()

    for field, value in update_data.items():
        setattr(doctor, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not update the doctor profile",
        )

    db.refresh(doctor)

    return build_doctor_response(doctor, current_user)


@router.post(
    "/",
    response_model=DoctorResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_doctor(
    doctor_data: DoctorCreate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    user = db.get(User, doctor_data.user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if user.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An admin cannot be registered as a doctor",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An inactive user cannot be registered as a doctor",
        )

    existing_doctor = db.scalar(
        select(Doctor).where(Doctor.user_id == user.id)
    )

    if existing_doctor:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This user is already registered as a doctor",
        )

    new_doctor = Doctor(
        user_id=user.id,
        specialty=doctor_data.specialty.strip(),
        bio=doctor_data.bio,
        slot_minutes=doctor_data.slot_minutes,
    )

    user.role = "doctor"

    db.add(new_doctor)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create the doctor profile",
        )

    db.refresh(new_doctor)

    return build_doctor_response(new_doctor, user)


@router.get(
    "/",
    response_model=list[DoctorResponse],
)
def get_all_doctors(
    specialty: str | None = Query(default=None, max_length=100),
    q: str | None = Query(default=None, max_length=100),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    statement = (
        select(Doctor, User)
        .join(User, Doctor.user_id == User.id)
        .where(
            User.is_active.is_(True),
            User.is_email_verified.is_(True),
        )
    )

    if specialty and specialty.strip():
        statement = statement.where(
            Doctor.specialty.ilike(f"%{specialty.strip()}%")
        )

    if q and q.strip():
        search_term = f"%{q.strip()}%"

        statement = statement.where(
            (Doctor.specialty.ilike(search_term))
            | (Doctor.bio.ilike(search_term))
            | (User.name.ilike(search_term))
        )

    rows = db.execute(
        statement
        .order_by(Doctor.specialty, User.name)
        .offset(skip)
        .limit(limit)
    ).all()

    return [
        build_doctor_response(doctor, user)
        for doctor, user in rows
    ]


@router.get(
    "/{doctor_id}",
    response_model=DoctorResponse,
)
def get_doctor(
    doctor_id: int,
    db: Session = Depends(get_db),
):
    row = db.execute(
        select(Doctor, User)
        .join(User, Doctor.user_id == User.id)
        .where(
            Doctor.id == doctor_id,
            User.is_active.is_(True),
            User.is_email_verified.is_(True),
        )
    ).first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found",
        )

    doctor, user = row

    return build_doctor_response(doctor, user)


@router.put(
    "/{doctor_id}",
    response_model=DoctorResponse,
)
def update_doctor(
    doctor_id: int,
    doctor_data: DoctorUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    doctor = get_doctor_or_404(db, doctor_id)
    user = db.get(User, doctor.user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated user not found",
        )

    update_data = doctor_data.model_dump(exclude_unset=True)

    if "specialty" in update_data:
        if update_data["specialty"] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Specialty cannot be empty",
            )

        update_data["specialty"] = update_data["specialty"].strip()

    for field, value in update_data.items():
        setattr(doctor, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not update the doctor profile",
        )

    db.refresh(doctor)

    return build_doctor_response(doctor, user)


@router.delete("/{doctor_id}")
def delete_doctor(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    doctor = get_doctor_or_404(db, doctor_id)
    user = db.get(User, doctor.user_id)

    existing_appointment = db.scalar(
        select(Appointment.id)
        .where(Appointment.doctor_id == doctor.id)
        .limit(1)
    )

    if existing_appointment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This doctor has appointment records and cannot be "
                "permanently deleted. Deactivate the associated user instead."
            ),
        )

    if user:
        user.role = "patient"

    db.execute(
        delete(AvailabilityRule).where(
            AvailabilityRule.doctor_id == doctor.id
        )
    )

    db.execute(
        delete(TimeOff).where(
            TimeOff.doctor_id == doctor.id
        )
    )

    db.delete(doctor)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Doctor profile could not be deleted because related records exist",
        )

    return {
        "message": "Doctor profile deleted successfully"
    }
