from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class AppointmentCreate(BaseModel):
    doctor_id: int
    starts_at: datetime
    appointment_type: Literal["in_person", "video"] = "in_person"
    reason: str | None = None


class AppointmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    doctor_id: int
    subscription_id: int | None
    starts_at: datetime
    ends_at: datetime
    status: str
    appointment_type: Literal["in_person", "video"]
    reason: str | None
    notes: str | None
    created_at: datetime


class AppointmentReschedule(BaseModel):
    starts_at: datetime


class AppointmentStatusUpdate(BaseModel):
    status: Literal["completed", "no_show"]


class AppointmentNotesUpdate(BaseModel):
    notes: str