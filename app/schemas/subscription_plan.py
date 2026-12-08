from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SubscriptionPlanCreate(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    description: str | None = None
    price_naira: Decimal = Field(
        ge=0,
        max_digits=12,
        decimal_places=2
    )
    duration_days: int = Field(default=30, gt=0)
    video_consultations: int = Field(ge=0)
    messaging_enabled: bool = True


class SubscriptionPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=50)
    description: str | None = None
    price_naira: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=12,
        decimal_places=2
    )
    duration_days: int | None = Field(default=None, gt=0)
    video_consultations: int | None = Field(default=None, ge=0)
    messaging_enabled: bool | None = None


class SubscriptionPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    price_naira: Decimal
    duration_days: int
    video_consultations: int
    messaging_enabled: bool
    is_active: bool