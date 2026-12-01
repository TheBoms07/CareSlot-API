from pydantic import BaseModel, ConfigDict


class DoctorCreate(BaseModel):
    user_id: int
    specialty: str
    bio: str | None = None
    slot_minutes: int = 30


class DoctorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    specialty: str
    bio: str | None
    slot_minutes: int

class DoctorUpdate(BaseModel):
    specialty: str | None = None
    bio: str | None = None
    slot_minutes: int | None = None