from datetime import datetime

from sqlalchemy import DateTime, String, func,Text
from sqlalchemy.orm import Mapped, mapped_column,relationship

from app.db.base import Base

class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True
    )
    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
    #ORM relationships

    team_memberships: Mapped[list["TeamMembership"]] = relationship(
        back_populates="team",
        cascade="all, delete-orphan",
        passive_deletes=True
    )
    projects: Mapped[list["Project"]] = relationship(
        back_populates="team",
        cascade="all, delete-orphan",
        passive_deletes=True
    )
    activities: Mapped[list["Activity"]] = relationship(
    back_populates="team",
    cascade="all, delete-orphan",
    passive_deletes=True
    )
