
import os
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.auth import (
    create_access_token,
    get_current_active_user,
    get_current_admin_user,
)
from app.database import get_db
from app.models.doctor import Doctor
from app.models.user import User
from app.schemas.user import (
    EmailVerificationRequest,
    UserCreate,
    UserLogin,
    UserProfileUpdate,
    UserResponse,
    UserStatusUpdate,
)
from app.security import hash_password, verify_password
from app.utils.email import send_verification_email
from app.utils.verification import (
    generate_verification_token,
    hash_verification_token,
)


router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


def build_user_response(db: Session, user: User) -> dict:
    """Return safe user information with the real doctor profile ID."""

    doctor_id = db.scalar(
        select(Doctor.id).where(Doctor.user_id == user.id)
    )

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "is_active": user.is_active,
        "is_email_verified": user.is_email_verified,
        "doctor_id": doctor_id,
    }


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_user(
    user: UserCreate,
    db: Session = Depends(get_db),
):
    email = str(user.email).lower().strip()

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    token = generate_verification_token()
    token_hash = hash_verification_token(token)

    new_user = User(
        name=user.name.strip(),
        email=email,
        phone=user.phone,
        hashed_password=hash_password(user.password),
        is_email_verified=False,
        email_verification_token_hash=token_hash,
        email_verification_expires_at=(
            datetime.now(timezone.utc) + timedelta(minutes=30)
        ),
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    base_url = os.getenv(
        "APP_BASE_URL",
        "http://127.0.0.1:8000",
    ).rstrip("/")

    verification_link = (
        f"{base_url}/users/verify-email?token={token}"
    )

    try:
        send_verification_email(
            to_email=new_user.email,
            verification_link=verification_link,
        )

    except Exception:
        # The account has already been created.
        # Email delivery will be improved in the email/notification phase.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Your account was created, but the verification email "
                "could not be sent. Please try again later."
            ),
        )

    return build_user_response(db, new_user)


@router.get("/verify-email")
def verify_email(
    token: str,
    db: Session = Depends(get_db),
):
    token = token.strip()
    token_hash = hash_verification_token(token)

    user = db.scalar(
        select(User).where(
            User.email_verification_token_hash == token_hash
        )
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification link",
        )

    if (
        user.email_verification_expires_at is None
        or user.email_verification_expires_at <= datetime.now(timezone.utc)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link has expired",
        )

    user.is_email_verified = True
    user.email_verification_token_hash = None
    user.email_verification_expires_at = None

    db.commit()

    return {
        "message": "Email verified successfully. You can now log in."
    }


@router.post("/login")
def login_user(
    user: UserLogin,
    db: Session = Depends(get_db),
):
    email = str(user.email).lower().strip()

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not verify_password(
        user.password,
        existing_user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not existing_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated",
        )

    if not existing_user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before logging in",
        )

    access_token = create_access_token(
        data={"sub": str(existing_user.id)}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "message": "Login successful",
        "user": build_user_response(db, existing_user),
    }


@router.get(
    "/me",
    response_model=UserResponse,
)
def get_my_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return build_user_response(db, current_user)


@router.patch(
    "/me",
    response_model=UserResponse,
)
def update_my_profile(
    profile_data: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    update_data = profile_data.model_dump(exclude_unset=True)

    if "name" in update_data:
        update_data["name"] = update_data["name"].strip()

        if len(update_data["name"]) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Name must contain at least two characters",
            )

    if "phone" in update_data and update_data["phone"] is not None:
        update_data["phone"] = update_data["phone"].strip() or None

    for field, value in update_data.items():
        setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)

    return build_user_response(db, current_user)


@router.get(
    "/",
    response_model=list[UserResponse],
)
def get_all_users(
    q: str | None = Query(default=None, max_length=100),
    role: Literal["patient", "doctor", "admin"] | None = None,
    is_active: bool | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    statement = select(User)

    if role:
        statement = statement.where(User.role == role)

    if is_active is not None:
        statement = statement.where(User.is_active == is_active)

    if q and q.strip():
        search_term = f"%{q.strip()}%"

        statement = statement.where(
            or_(
                User.name.ilike(search_term),
                User.email.ilike(search_term),
                User.phone.ilike(search_term),
            )
        )

    users = db.scalars(
        statement
        .order_by(User.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()

    user_ids = [user.id for user in users]

    doctor_map = {}

    if user_ids:
        doctor_rows = db.execute(
            select(Doctor.user_id, Doctor.id).where(
                Doctor.user_id.in_(user_ids)
            )
        ).all()

        doctor_map = {
            user_id: doctor_id
            for user_id, doctor_id in doctor_rows
        }

    return [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "role": user.role,
            "is_active": user.is_active,
            "is_email_verified": user.is_email_verified,
            "doctor_id": doctor_map.get(user.id),
        }
        for user in users
    ]


@router.patch(
    "/{user_id}/status",
    response_model=UserResponse,
)
def update_user_status(
    user_id: int,
    status_data: UserStatusUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    user = db.get(User, user_id)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if user.id == current_admin.id and not status_data.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own admin account",
        )

    if (
        user.role == "admin"
        and user.is_active
        and not status_data.is_active
    ):
        active_admin_count = db.scalar(
            select(func.count(User.id)).where(
                User.role == "admin",
                User.is_active.is_(True),
            )
        ) or 0

        if active_admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The last active admin account cannot be deactivated",
            )

    user.is_active = status_data.is_active

    db.commit()
    db.refresh(user)

    return build_user_response(db, user)
