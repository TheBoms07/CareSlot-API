from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import get_current_admin_user, get_current_active_user
from app.database import get_db
from app.models.doctor import Doctor
from app.models.user import User
from app.schemas.doctor import DoctorCreate, DoctorResponse, DoctorUpdate


router = APIRouter(
    prefix="/doctors",
    tags=["Doctors"]
)

@router.get("/protected")
def protected_doctors(
    current_user=Depends(get_current_active_user)
):
    return {
        "message": "You are authenticated!",
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role
        }
    }

@router.post(
    "/",
    response_model=DoctorResponse,
    status_code=status.HTTP_201_CREATED
)
def create_doctor(
    doctor_data: DoctorCreate,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_user)
):
    user = db.scalar(
        select(User).where(User.id == doctor_data.user_id)
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    if user.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An admin cannot be registered as a doctor"
        )

    existing_doctor = db.scalar(
        select(Doctor).where(Doctor.user_id == user.id)
    )

    if existing_doctor:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This user is already registered as a doctor"
        )

    new_doctor = Doctor(
        user_id=user.id,
        specialty=doctor_data.specialty,
        bio=doctor_data.bio,
        slot_minutes=doctor_data.slot_minutes
    )

    user.role = "doctor"

    db.add(new_doctor)
    db.commit()
    db.refresh(new_doctor)

    return new_doctor

@router.get("/{doctor_id}", response_model=DoctorResponse)
def get_doctor(
    doctor_id: int,
    db: Session = Depends(get_db)
):
    doctor = db.scalar(
        select(Doctor).where(Doctor.id == doctor_id)
    )

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    return doctor

@router.get("/", response_model=list[DoctorResponse])
def get_all_doctors(
    db: Session = Depends(get_db)
):
    doctors = db.scalars(
        select(Doctor)
    ).all()

    return doctors

@router.put("/{doctor_id}", response_model=DoctorResponse)
def update_doctor(
    doctor_id: int,
    doctor_data: DoctorUpdate,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_user)
):
    doctor = db.scalar(
        select(Doctor).where(Doctor.id == doctor_id)
    )

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    update_data = doctor_data.model_dump(exclude_unset=True)

    for field, value in update_data.items():
        setattr(doctor, field, value)

    db.commit()
    db.refresh(doctor)

    return doctor

@router.delete("/{doctor_id}")
def delete_doctor(
    doctor_id: int,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin_user)
):
    doctor = db.scalar(
        select(Doctor).where(Doctor.id == doctor_id)
    )

    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doctor not found"
        )

    db.delete(doctor)
    db.commit()

    return {
        "message": "Doctor profile deleted successfully"
    }