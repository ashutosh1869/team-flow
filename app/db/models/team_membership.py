from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TeamMembership(Base):
    __tablename__="team_memberships"
    __table__args__=(
        UniqueConstraint()
        "user_id",
        "team_id",
        name="uq_user_team_membership".
    )

    id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int]=mapped_column(
        ForeignKey("users.id",ondelete="CASCADE"),
        nullable=False
    )
    team_id: Mapped[int]=mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="MEMBER",
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
