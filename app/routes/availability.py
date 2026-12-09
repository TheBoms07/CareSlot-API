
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
from app.models.availability_rule import AvailabilityRule
from app.models.doctor import Doctor
from app.models.user import User
from app.schemas.availability import (
    AvailabilityRuleCreate,
    AvailabilityRuleResponse,
    AvailabilityRuleUpdate,
)


router = APIRouter(
    prefix="/availability",
    tags=["Availability"],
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
        detail="You are not allowed to manage this availability schedule",
    )


def ensure_no_overlap(
    db: Session,
    doctor_id: int,
    weekday: int,
    start_time,
    end_time,
    exclude_id: int | None = None,
):
    statement = select(AvailabilityRule.id).where(
        AvailabilityRule.doctor_id == doctor_id,
        AvailabilityRule.weekday == weekday,
        AvailabilityRule.start_time < end_time,
        AvailabilityRule.end_time > start_time,
    )

    if exclude_id is not None:
        statement = statement.where(
            AvailabilityRule.id != exclude_id
        )

    overlapping_rule = db.scalar(statement.limit(1))

    if overlapping_rule:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This availability schedule overlaps with an "
                "existing schedule for the same day"
            ),
        )


def commit_availability(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This availability schedule conflicts with an "
                "existing database record"
            ),
        )


@router.get("/protected")
def protected_availability(
    current_user: User = Depends(get_current_active_user),
):
    return {
        "message": "You are authenticated and can access availability!",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role,
        },
    }


@router.post(
    "/",
    response_model=AvailabilityRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_availability(
    availability_data: AvailabilityRuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    doctor = get_doctor_or_404(
        db,
        availability_data.doctor_id,
    )

    ensure_doctor_manager(doctor, current_user)

    ensure_no_overlap(
        db=db,
        doctor_id=doctor.id,
        weekday=availability_data.weekday,
        start_time=availability_data.start_time,
        end_time=availability_data.end_time,
    )

    new_availability = AvailabilityRule(
        doctor_id=doctor.id,
        weekday=availability_data.weekday,
        start_time=availability_data.start_time,
        end_time=availability_data.end_time,
        slot_minutes=availability_data.slot_minutes,
    )

    db.add(new_availability)
    commit_availability(db)
    db.refresh(new_availability)

    return new_availability


@router.get(
    "/doctor/{doctor_id}",
    response_model=list[AvailabilityRuleResponse],
)
def get_doctor_availability(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    get_doctor_or_404(db, doctor_id)

    availability = db.scalars(
        select(AvailabilityRule)
        .where(AvailabilityRule.doctor_id == doctor_id)
        .order_by(
            AvailabilityRule.weekday,
            AvailabilityRule.start_time,
        )
    ).all()

    return availability


@router.put(
    "/{availability_id}",
    response_model=AvailabilityRuleResponse,
)
def update_availability(
    availability_id: int,
    availability_data: AvailabilityRuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    availability = db.get(
        AvailabilityRule,
        availability_id,
    )

    if not availability:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Availability schedule not found",
        )

    doctor = get_doctor_or_404(
        db,
        availability.doctor_id,
    )

    ensure_doctor_manager(doctor, current_user)

    update_data = availability_data.model_dump(
        exclude_unset=True
    )

    new_weekday = update_data.get(
        "weekday",
        availability.weekday,
    )

    new_start = update_data.get(
        "start_time",
        availability.start_time,
    )

    new_end = update_data.get(
        "end_time",
        availability.end_time,
    )

    if new_start is None or new_end is None or new_end <= new_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End time must be later than start time",
        )

    ensure_no_overlap(
        db=db,
        doctor_id=doctor.id,
        weekday=new_weekday,
        start_time=new_start,
        end_time=new_end,
        exclude_id=availability.id,
    )

    for field, value in update_data.items():
        setattr(availability, field, value)

    commit_availability(db)
    db.refresh(availability)

    return availability


@router.delete("/{availability_id}")
def delete_availability(
    availability_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    availability = db.get(
        AvailabilityRule,
        availability_id,
    )

    if not availability:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Availability schedule not found",
        )

    doctor = get_doctor_or_404(
        db,
        availability.doctor_id,
    )

    ensure_doctor_manager(doctor, current_user)

    db.delete(availability)
    db.commit()

    return {
        "message": "Availability schedule deleted successfully"
    }
