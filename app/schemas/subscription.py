from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class SubscriptionCreate(BaseModel):
    plan_id: int


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    plan_id: int
    price_naira: Decimal
    duration_days: int
    video_consultations_included: int
    video_consultations_used: int
    messaging_enabled: bool
    status: str
    payment_reference: str | None
    starts_at: datetime | None
    ends_at: datetime | None
    created_at: datetime

class PaymentInitializationResponse(BaseModel):
    subscription_id: int
    authorization_url: str
    access_code: str
    reference: str