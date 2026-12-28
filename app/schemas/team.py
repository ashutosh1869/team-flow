
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator,EmailStr


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Team name cannot be empty")

        return value


class TeamResponse(BaseModel):
    id: int
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=1000)

class TeamMemberAdd(BaseModel):
    email: EmailStr


class TeamMemberResponse(BaseModel):
    user_id: int
    full_name: str
    email: EmailStr
    role: str
    joined_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TeamMemberRoleUpdate(BaseModel):
    role: Literal["ADMIN", "MEMBER"]