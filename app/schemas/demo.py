from typing import Literal

from pydantic import BaseModel, Field
class TaskCreate(BaseModel):
    title: str = Field(
        min_length=3,
        max_length=100
    )
    description : str | None = None
    priority : Literal["low","medium","high"]="medium"

class TaskResponse(BaseModel):
    id: int
    title: str
    description: str | None
    priority: Literal["low", "medium", "high"]
    status: Literal["todo", "in_progress", "done"]