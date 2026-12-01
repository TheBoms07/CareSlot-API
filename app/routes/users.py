import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import create_access_token
from app.database import get_db
from app.models.user import User
from app.schemas.user import UserCreate, UserResponse, UserLogin
from app.security import hash_password, verify_password
from app.utils.email import send_verification_email
from app.utils.verification import (
    generate_verification_token,
    hash_verification_token,
)


router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register_user(
    user: UserCreate,
    db: Session = Depends(get_db)
):
    existing_user = db.scalar(
        select(User).where(User.email == user.email)
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )

    # Generate a new verification token.
    token = generate_verification_token()
    token_hash = hash_verification_token(token)

    # Debugging: print only the hash prefix, never the raw token.
    print("REGISTRATION TOKEN LENGTH:", len(token))
    print("REGISTRATION TOKEN HASH:", token_hash[:12])

    new_user = User(
        name=user.name,
        email=str(user.email),
        phone=user.phone,
        hashed_password=hash_password(user.password),
        is_email_verified=False,
        email_verification_token_hash=token_hash,
        email_verification_expires_at=(
            datetime.now(timezone.utc) + timedelta(minutes=30)
        )
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    base_url = os.getenv(
        "APP_BASE_URL",
        "http://127.0.0.1:8000"
    ).rstrip("/")

    verification_link = (
        f"{base_url}/users/verify-email?token={token}"
    )

    try:
        send_verification_email(
            to_email=new_user.email,
            verification_link=verification_link
        )

    except Exception as error:
        print("EMAIL SENDING ERROR:", repr(error))

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Account created, but verification email could not "
                "be sent. Please check the server terminal."
            )
        )

    return new_user


@router.get("/verify-email")
def verify_email(
    token: str,
    db: Session = Depends(get_db)
):
    # Clean the token received from the URL.
    token = token.strip()

    token_hash = hash_verification_token(token)

    # Debugging: print only the hash prefix.
    print("VERIFICATION TOKEN LENGTH:", len(token))
    print("VERIFICATION TOKEN HASH:", token_hash[:12])

    # Find the matching user.
    user = db.scalar(
        select(User).where(
            User.email_verification_token_hash == token_hash
        )
    )

    print("USER FOUND:", user is not None)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification link"
        )

    # Check expiry.
    if (
        user.email_verification_expires_at is None
        or user.email_verification_expires_at <= datetime.now(timezone.utc)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification link has expired"
        )

    # Mark the email as verified.
    user.is_email_verified = True

    # Remove the token so it cannot be reused.
    user.email_verification_token_hash = None
    user.email_verification_expires_at = None

    db.commit()

    return {
        "message": "Email verified successfully. You can now log in."
    }


@router.post("/login")
def login_user(
    user: UserLogin,
    db: Session = Depends(get_db)
):
    existing_user = db.scalar(
        select(User).where(User.email == user.email)
    )

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    if not verify_password(
        user.password,
        existing_user.hashed_password
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    if not existing_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated"
        )

    if not existing_user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before logging in"
        )

    access_token = create_access_token(
        data={"sub": str(existing_user.id)}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "message": "Login successful",
        "user": {
            "id": existing_user.id,
            "name": existing_user.name,
            "email": existing_user.email,
            "role": existing_user.role
        }
    }