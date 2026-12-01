from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_active_user, get_current_admin_user
from app.database import get_db
from app.models.availability_rule import AvailabilityRule
from app.models.doctor import Doctor
from app.schemas.availability import (
    AvailabilityRuleCreate,
    AvailabilityRuleUpdate,
    AvailabilityRuleResponse
)

router = APIRouter(
    prefix="/availability",
    tags=["Availability"]
)

@router.get("/protected")
def protected_availability(
    current_user=Depends(get_current_active_user)
):
    return {
        "message": "You are authenticated and can access availability!",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role
        }
    }

@router.post(
    "/",
    response_model=AvailabilityRuleResponse,
    status_code=status.HTTP_201_CREATED
)
def create_availability(
    availability_data: AvailabilityRuleCreate,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_user)
):
    doctor = db.scalar(
        select(Doctor).where(
            Doctor.id == availability_data.doctor_id
        )
    )

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    new_availability = AvailabilityRule(
        doctor_id=availability_data.doctor_id,
        weekday=availability_data.weekday,
        start_time=availability_data.start_time,
        end_time=availability_data.end_time
    )

    db.add(new_availability)
    db.commit()
    db.refresh(new_availability)

    return new_availability

@router.get("/doctor/{doctor_id}")
def get_doctor_availability(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    doctor = db.scalar(
        select(Doctor).where(Doctor.id == doctor_id)
    )

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    availability = db.scalars(
        select(AvailabilityRule)
        .where(AvailabilityRule.doctor_id == doctor_id)
        .order_by(
            AvailabilityRule.weekday,
            AvailabilityRule.start_time
        )
    ).all()

    return availability

@router.put("/{availability_id}")
def update_availability(
    availability_id: int,
    availability_data: AvailabilityRuleUpdate,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_user)
):
    availability = db.scalar(
        select(AvailabilityRule).where(
            AvailabilityRule.id == availability_id
        )
    )

    if availability is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Availability schedule not found"
        )

    update_data = availability_data.model_dump(
        exclude_unset=True
    )

    new_start = update_data.get(
        "start_time", availability.start_time
    )
    new_end = update_data.get(
        "end_time", availability.end_time
    )

    if new_start is None or new_end is None or new_end <= new_start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End time must be later than start time"
        )

    for field, value in update_data.items():
        setattr(availability, field, value)

    db.commit()
    db.refresh(availability)

    return availability

@router.delete("/{availability_id}")
def delete_availability(
    availability_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_user)
):
    availability = db.scalar(
        select(AvailabilityRule).where(
            AvailabilityRule.id == availability_id
        )
    )

    if availability is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Availability schedule not found"
        )

    db.delete(availability)
    db.commit()

    return {
        "message": "Availability schedule deleted successfully"
    }