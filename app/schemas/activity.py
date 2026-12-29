
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ActivityResponse(BaseModel):
    id: int
    team_id: int
    actor_id: int
    entity_type: str
    entity_id: int
    action: str

    metadata: dict = Field(
        validation_alias="activity_metadata",
        serialization_alias="metadata",
    )

    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ActivityListResponse(BaseModel):
    items: list[ActivityResponse]
    total: int
    page: int
    limit: int