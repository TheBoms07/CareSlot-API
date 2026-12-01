from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class TimeOffCreate(BaseModel):
    doctor_id: int
    starts_at: datetime
    ends_at: datetime
    reason: str | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.ends_at <= self.starts_at:
            raise ValueError(
                "End date must be later than start date"
            )
        return self


class TimeOffResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doctor_id: int
    starts_at: datetime
    ends_at: datetime
    reason: str | None
