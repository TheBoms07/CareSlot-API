from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

class AppointmentCreate(BaseModel):
    doctor_id: int
    starts_at: datetime
    reason: str | None = None

class AppointmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    doctor_id: int
    starts_at: datetime
    ends_at: datetime
    status: str
    reason: str | None
    notes: str | None
    created_at: datetime

class AppointmentReschedule(BaseModel):
    starts_at: datetime

class AppointmentStatusUpdate(BaseModel):
    status: Literal["completed", "no_show"]

class AppointmentNotesUpdate(BaseModel):
    notes: str