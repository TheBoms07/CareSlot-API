
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DoctorCreate(BaseModel):
    user_id: int
    specialty: str = Field(min_length=2, max_length=100)
    bio: str | None = Field(default=None, max_length=4000)
    slot_minutes: Literal[15, 30, 60] = 30


class DoctorUserResponse(BaseModel):
    id: int
    name: str


class DoctorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    specialty: str
    bio: str | None
    slot_minutes: int
    user: DoctorUserResponse | None = None


class DoctorUpdate(BaseModel):
    specialty: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )
    bio: str | None = Field(default=None, max_length=4000)
    slot_minutes: Literal[15, 30, 60] | None = None
