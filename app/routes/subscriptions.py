from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import httpx

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_active_user, get_current_admin_user
from app.database import get_db
from app.models.user import User
from app.models.subscription import Subscription
from app.models.subscription_plan import SubscriptionPlan
from app.schemas.subscription import (
    PaymentInitializationResponse,
    SubscriptionResponse,
)
from app.schemas.subscription_plan import (
    SubscriptionPlanCreate,
    SubscriptionPlanUpdate,
    SubscriptionPlanResponse,
)
from app.utils.paystack import initialize_payment, verify_payment


router = APIRouter(
    prefix="/subscriptions",
    tags=["Subscriptions"]
)


def plan_to_response(plan: SubscriptionPlan):
    """Convert the database price from kobo to Naira."""
    return {
        "id": plan.id,
        "name": plan.name,
        "description": plan.description,
        "price_naira": Decimal(plan.price_kobo) / Decimal("100"),
        "duration_days": plan.duration_days,
        "video_consultations": plan.video_consultations,
        "messaging_enabled": plan.messaging_enabled,
        "is_active": plan.is_active,
    }


def subscription_to_response(subscription: Subscription):
    """Convert subscription database data into an API response."""
    return {
        "id": subscription.id,
        "patient_id": subscription.patient_id,
        "plan_id": subscription.plan_id,
        "price_naira": Decimal(subscription.price_kobo) / Decimal("100"),
        "duration_days": subscription.duration_days,
        "video_consultations_included": subscription.video_consultations_included,
        "video_consultations_used": subscription.video_consultations_used,
        "messaging_enabled": subscription.messaging_enabled,
        "status": subscription.status,
        "payment_reference": subscription.payment_reference,
        "starts_at": subscription.starts_at,
        "ends_at": subscription.ends_at,
        "created_at": subscription.created_at,
    }


# SUBSCRIPTION LIFECYCLE MANAGEMENT

def refresh_patient_subscriptions(
    db: Session,
    patient_id: int
):
    """Activate or expire subscriptions according to their dates."""

    now = datetime.now(timezone.utc)

    # Lock the patient's record to prevent simultaneous updates.
    db.scalar(
        select(User)
        .where(User.id == patient_id)
        .with_for_update()
    )

    subscriptions = db.scalars(
        select(Subscription)
        .where(
            Subscription.patient_id == patient_id,
            Subscription.status.in_(["active", "scheduled"]),
            Subscription.starts_at.is_not(None),
            Subscription.ends_at.is_not(None),
        )
        .order_by(Subscription.starts_at.asc())
    ).all()

    changed = False

    for subscription in subscriptions:

        # Expire subscriptions whose end date has passed.
        if subscription.ends_at <= now:
            if subscription.status != "expired":
                subscription.status = "expired"
                changed = True

        # Activate subscriptions whose start date has arrived.
        elif subscription.starts_at <= now:
            if subscription.status != "active":
                subscription.status = "active"
                changed = True

        # Keep future subscriptions scheduled.
        else:
            if subscription.status != "scheduled":
                subscription.status = "scheduled"
                changed = True

    if changed:
        db.commit()

    return subscriptions


# PATIENT: VIEW MY SUBSCRIPTIONS

@router.get(
    "/my-subscriptions",
    response_model=list[SubscriptionResponse]
)
def get_my_subscriptions(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    if current_user.role != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can view their subscriptions."
        )

    subscriptions = refresh_patient_subscriptions(
        db=db,
        patient_id=current_user.id
    )

    return [
        subscription_to_response(subscription)
        for subscription in subscriptions
    ]


# ADMIN: CREATE SUBSCRIPTION PLAN

@router.post(
    "/plans",
    response_model=SubscriptionPlanResponse,
    status_code=status.HTTP_201_CREATED
)
def create_subscription_plan(
    plan_data: SubscriptionPlanCreate,
    db: Session = Depends(get_db),
    admin=Depends(get_current_admin_user)
):
    plan = SubscriptionPlan(
        name=plan_data.name,
        description=plan_data.description,
        price_kobo=int(plan_data.price_naira * Decimal("100")),
        duration_days=plan_data.duration_days,
        video_consultations=plan_data.video_consultations,
        messaging_enabled=plan_data.messaging_enabled,
    )

    db.add(plan)

    try:
        db.commit()
        db.refresh(plan)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A subscription plan with this name already exists."
        )

    return plan_to_response(plan)


# LIST SUBSCRIPTION PLANS

@router.get(
    "/plans",
    response_model=list[SubscriptionPlanResponse]
)
def list_subscription_plans(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    query = select(SubscriptionPlan)

    if current_user.role != "admin":
        query = query.where(SubscriptionPlan.is_active.is_(True))

    plans = db.scalars(
        query.order_by(SubscriptionPlan.id)
    ).all()

    return [plan_to_response(plan) for plan in plans]


# GET ONE SUBSCRIPTION PLAN

@router.get(
    "/plans/{plan_id}",
    response_model=SubscriptionPlanResponse
)
def get_subscription_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    plan = db.get(SubscriptionPlan, plan_id)

    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription plan not found."
        )

    if not plan.is_active and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription plan not found."
        )

    return plan_to_response(plan)


# ADMIN: UPDATE SUBSCRIPTION PLAN

@router.patch(
    "/plans/{plan_id}",
    response_model=SubscriptionPlanResponse
)
def update_subscription_plan(
    plan_id: int,
    plan_data: SubscriptionPlanUpdate,
    db: Session = Depends(get_db),
    admin=Depends(get_current_admin_user)
):
    plan = db.get(SubscriptionPlan, plan_id)

    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription plan not found."
        )

    updates = plan_data.model_dump(exclude_unset=True)

    required_fields = {
        "name",
        "price_naira",
        "duration_days",
        "video_consultations",
        "messaging_enabled",
    }

    for field in required_fields:
        if field in updates and updates[field] is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field} cannot be null."
            )

    if "price_naira" in updates:
        updates["price_kobo"] = int(
            updates.pop("price_naira") * Decimal("100")
        )

    for field, value in updates.items():
        setattr(plan, field, value)

    try:
        db.commit()
        db.refresh(plan)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A subscription plan with this name already exists."
        )

    return plan_to_response(plan)


# ADMIN: ACTIVATE SUBSCRIPTION PLAN

@router.patch(
    "/plans/{plan_id}/activate",
    response_model=SubscriptionPlanResponse
)
def activate_subscription_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_current_admin_user)
):
    plan = db.get(SubscriptionPlan, plan_id)

    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription plan not found."
        )

    plan.is_active = True

    db.commit()
    db.refresh(plan)

    return plan_to_response(plan)


# ADMIN: DEACTIVATE SUBSCRIPTION PLAN

@router.patch(
    "/plans/{plan_id}/deactivate",
    response_model=SubscriptionPlanResponse
)
def deactivate_subscription_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_current_admin_user)
):
    plan = db.get(SubscriptionPlan, plan_id)

    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription plan not found."
        )

    plan.is_active = False

    db.commit()
    db.refresh(plan)

    return plan_to_response(plan)


# PATIENT: PURCHASE SUBSCRIPTION

@router.post(
    "/subscribe/{plan_id}",
    response_model=PaymentInitializationResponse
)
async def subscribe_to_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    if current_user.role != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can purchase subscriptions."
        )

    plan = db.get(SubscriptionPlan, plan_id)

    if plan is None or not plan.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active subscription plan not found."
        )

    reference = uuid4().hex

    subscription = Subscription(
        patient_id=current_user.id,
        plan_id=plan.id,
        price_kobo=plan.price_kobo,
        duration_days=plan.duration_days,
        video_consultations_included=plan.video_consultations,
        video_consultations_used=0,
        messaging_enabled=plan.messaging_enabled,
        status="pending",
        payment_reference=reference,
    )

    db.add(subscription)

    try:
        db.commit()
        db.refresh(subscription)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create subscription."
        )

    try:
        payment_data = await initialize_payment(
            email=current_user.email,
            amount=subscription.price_kobo,
            reference=reference,
        )

    except (httpx.HTTPError, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Could not initialize payment with Paystack. "
                "Your subscription remains pending."
            )
        )

    return {
        "subscription_id": subscription.id,
        "authorization_url": payment_data["authorization_url"],
        "access_code": payment_data["access_code"],
        "reference": payment_data["reference"],
    }


# PATIENT: VERIFY SUBSCRIPTION PAYMENT

@router.post(
    "/verify/{reference}",
    response_model=SubscriptionResponse
)
async def verify_subscription_payment(
    reference: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_active_user)
):
    if current_user.role != "patient":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only patients can verify subscription payments."
        )

    subscription = db.scalar(
        select(Subscription).where(
            Subscription.payment_reference == reference,
            Subscription.patient_id == current_user.id
        )
    )

    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription payment reference not found."
        )

    if subscription.status in ("active", "scheduled"):
        return subscription_to_response(subscription)

    if subscription.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This subscription cannot be activated."
        )

    # Verify the transaction directly with Paystack.
    try:
        payment_data = await verify_payment(reference)

    except (httpx.HTTPError, RuntimeError):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify payment with Paystack."
        )

    if payment_data.get("status") != "success":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment has not been completed successfully."
        )

    if payment_data.get("reference") != reference:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment reference does not match."
        )

    if payment_data.get("amount") != subscription.price_kobo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment amount does not match subscription price."
        )

    if payment_data.get("currency") != "NGN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment currency is incorrect."
        )

    customer = payment_data.get("customer") or {}

    if (
        not customer.get("email")
        or customer["email"].lower() != current_user.email.lower()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment customer email does not match."
        )

    # Lock this patient's record to prevent simultaneous scheduling.
    db.scalar(
        select(User)
        .where(User.id == current_user.id)
        .with_for_update()
    )

    subscription = db.scalar(
        select(Subscription)
        .where(
            Subscription.id == subscription.id,
            Subscription.patient_id == current_user.id
        )
        .with_for_update()
    )

    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription not found."
        )

    if subscription.status in ("active", "scheduled"):
        return subscription_to_response(subscription)

    if subscription.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This subscription cannot be activated."
        )

    now = datetime.now(timezone.utc)

    existing_subscription = db.scalar(
        select(Subscription)
        .where(
            Subscription.patient_id == current_user.id,
            Subscription.status.in_(["active", "scheduled"]),
            Subscription.ends_at > now
        )
        .order_by(Subscription.ends_at.desc())
    )

    if existing_subscription is not None:
        starts_at = existing_subscription.ends_at
    else:
        starts_at = now

    ends_at = starts_at + timedelta(
        days=subscription.duration_days
    )

    subscription.starts_at = starts_at
    subscription.ends_at = ends_at

    if starts_at > now:
        subscription.status = "scheduled"
    else:
        subscription.status = "active"

    try:
        db.commit()
        db.refresh(subscription)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not activate subscription."
        )

    return subscription_to_response(subscription)