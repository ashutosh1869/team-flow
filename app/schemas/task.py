from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from pydantic import model_validator
from app.schemas.common import PaginatedResponse


class TaskCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = None
    status: Literal["TODO", "IN_PROGRESS", "DONE"] = "TODO"
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] = "MEDIUM"
    due_date: date | None = None
    


class TaskResponse(BaseModel):
    id: int
    title: str
    description: str | None
    status: str
    priority: str
    due_date: date | None
    project_id: int
    assignee_id: int | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TaskUpdate(BaseModel):
    title: str | None = Field(
        default=None,
        min_length=2,
        max_length=200
    )
    description: str | None = None

    status: Literal["TODO", "IN_PROGRESS", "DONE"] | None = None

    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] | None = None

    due_date: date | None = None
    assignee_id: int | None = None

    @model_validator(mode="after")
    def validate_required_fields(self):
        required_fields = {"title", "status", "priority"}

        for field in required_fields:
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null")

        return self



TaskListResponse = PaginatedResponse[TaskResponse]