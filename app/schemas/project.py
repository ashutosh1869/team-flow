from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    due_date: date | None = None

    @model_validator(mode="after")    #this means a validator validating f=multiple fields
    def validate_project_dates(self):
        if (
            self.start_date is not None
            and self.due_date is not None
            and self.due_date < self.start_date
        ):
            raise ValueError("Due date cannot be earlier than start date")

        return self


class ProjectResponse(BaseModel):
    id: int
    name: str
    description: str | None
    team_id: int
    status: str
    start_date: date | None
    due_date: date | None
    created_by_id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=500)
    start_date: date | None = None
    due_date: date | None = None