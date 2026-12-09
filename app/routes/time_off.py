
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_active_user
from app.database import get_db
from app.models.doctor import Doctor
from app.models.time_off import TimeOff
from app.models.user import User
from app.schemas.time_off import (
    TimeOffCreate,
    TimeOffResponse,
)


router = APIRouter(
    prefix="/time-off",
    tags=["Time Off"],
)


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
        detail="You are not allowed to manage this time-off record",
    )


def ensure_no_overlap(
    db: Session,
    doctor_id: int,
    starts_at,
    ends_at,
    exclude_id: int | None = None,
):
    statement = select(TimeOff.id).where(
        TimeOff.doctor_id == doctor_id,
        TimeOff.starts_at < ends_at,
        TimeOff.ends_at > starts_at,
    )

    if exclude_id is not None:
        statement = statement.where(
            TimeOff.id != exclude_id
        )

    overlapping_record = db.scalar(statement.limit(1))

    if overlapping_record:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This time-off period overlaps with an existing record",
        )


def commit_time_off(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not save this time-off record",
        )


@router.get("/protected")
def protected_time_off(
    current_user: User = Depends(get_current_active_user),
):
    return {
        "message": "You are authenticated and can access time-off records!",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role,
        },
    }


@router.post(
    "/",
    response_model=TimeOffResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_time_off(
    time_off_data: TimeOffCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    doctor = get_doctor_or_404(
        db,
        time_off_data.doctor_id,
    )

    ensure_doctor_manager(doctor, current_user)

    ensure_no_overlap(
        db=db,
        doctor_id=doctor.id,
        starts_at=time_off_data.starts_at,
        ends_at=time_off_data.ends_at,
    )

    new_time_off = TimeOff(
        doctor_id=doctor.id,
        starts_at=time_off_data.starts_at,
        ends_at=time_off_data.ends_at,
        reason=time_off_data.reason,
    )

    db.add(new_time_off)
    commit_time_off(db)
    db.refresh(new_time_off)

    return new_time_off


@router.get(
    "/doctor/{doctor_id}",
    response_model=list[TimeOffResponse],
)
def get_doctor_time_off(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    doctor = get_doctor_or_404(db, doctor_id)

    records = db.scalars(
        select(TimeOff)
        .where(TimeOff.doctor_id == doctor_id)
        .order_by(TimeOff.starts_at)
    ).all()

    can_view_reason = (
        current_user.role == "admin"
        or (
            current_user.role == "doctor"
            and doctor.user_id == current_user.id
        )
    )

    return [
        {
            "id": record.id,
            "doctor_id": record.doctor_id,
            "starts_at": record.starts_at,
            "ends_at": record.ends_at,
            "reason": record.reason if can_view_reason else None,
        }
        for record in records
    ]


@router.put(
    "/{time_off_id}",
    response_model=TimeOffResponse,
)
def update_time_off(
    time_off_id: int,
    time_off_data: TimeOffCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    existing_record = db.get(TimeOff, time_off_id)

    if not existing_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time-off record not found",
        )

    existing_doctor = get_doctor_or_404(
        db,
        existing_record.doctor_id,
    )

    ensure_doctor_manager(existing_doctor, current_user)

    new_doctor = get_doctor_or_404(
        db,
        time_off_data.doctor_id,
    )

    ensure_doctor_manager(new_doctor, current_user)

    ensure_no_overlap(
        db=db,
        doctor_id=new_doctor.id,
        starts_at=time_off_data.starts_at,
        ends_at=time_off_data.ends_at,
        exclude_id=existing_record.id,
    )

    existing_record.doctor_id = new_doctor.id
    existing_record.starts_at = time_off_data.starts_at
    existing_record.ends_at = time_off_data.ends_at
    existing_record.reason = time_off_data.reason

    commit_time_off(db)
    db.refresh(existing_record)

    return existing_record


@router.delete("/{time_off_id}")
def delete_time_off(
    time_off_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    existing_record = db.get(TimeOff, time_off_id)

    if not existing_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time-off record not found",
        )

    doctor = get_doctor_or_404(
        db,
        existing_record.doctor_id,
    )

    ensure_doctor_manager(doctor, current_user)

    db.delete(existing_record)
    db.commit()

    return {
        "message": "Time-off record deleted successfully"
    }
