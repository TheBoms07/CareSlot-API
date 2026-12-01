from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_active_user, get_current_admin_user
from app.database import get_db
from app.models.time_off import TimeOff
from app.models.doctor import Doctor
from app.schemas.time_off import TimeOffCreate, TimeOffResponse


router = APIRouter(
    prefix="/time-off",
    tags=["Time Off"]
)


@router.get("/protected")
def protected_time_off(
    current_user=Depends(get_current_active_user)
):
    return {
        "message": "You are authenticated and can access time-off records!",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role
        }
    }

@router.post(
    "/",
    response_model=TimeOffResponse,
    status_code=status.HTTP_201_CREATED
)
def create_time_off(
    time_off_data: TimeOffCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin_user)
):
    doctor = db.get(Doctor, time_off_data.doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    new_time_off = TimeOff(
        doctor_id=time_off_data.doctor_id,
        starts_at=time_off_data.starts_at,
        ends_at=time_off_data.ends_at,
        reason=time_off_data.reason
    )

    db.add(new_time_off)
    db.commit()
    db.refresh(new_time_off)

    return new_time_off


@router.get(
    "/doctor/{doctor_id}",
    response_model=list[TimeOffResponse]
)
def get_doctor_time_off(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    doctor = db.get(Doctor, doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    statement = (
        select(TimeOff)
        .where(TimeOff.doctor_id == doctor_id)
        .order_by(TimeOff.starts_at)
    )

    return db.scalars(statement).all()


@router.put(
    "/{time_off_id}",
    response_model=TimeOffResponse
)
def update_time_off(
    time_off_id: int,
    time_off_data: TimeOffCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin_user)
):
    existing_time_off = db.get(TimeOff, time_off_id)

    if not existing_time_off:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time-off record not found"
        )

    doctor = db.get(Doctor, time_off_data.doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    existing_time_off.doctor_id = time_off_data.doctor_id
    existing_time_off.starts_at = time_off_data.starts_at
    existing_time_off.ends_at = time_off_data.ends_at
    existing_time_off.reason = time_off_data.reason

    db.commit()
    db.refresh(existing_time_off)

    return existing_time_off


@router.delete("/{time_off_id}")
def delete_time_off(
    time_off_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_admin_user)
):
    existing_time_off = db.get(TimeOff, time_off_id)

    if not existing_time_off:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Time-off record not found"
        )

    db.delete(existing_time_off)
    db.commit()

    return {
        "message": "Time-off record deleted successfully"
    }