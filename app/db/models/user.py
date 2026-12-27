from datetime import datetime
from sqlalchemy import DateTime,String,func,true
from sqlalchemy.orm import Mapped,mapped_column,relationship

from app.db.base import Base
from sqlalchemy import Boolean

class User(Base):
    __tablename__= "users"
    id:Mapped[int]=mapped_column(
        primary_key=True,
        index=True
    )
    full_name:Mapped[str]=mapped_column(
        String(150),
        nullable=False
    )
    email:Mapped[str]=mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False
    )
    created_at:Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    hashed_password: Mapped[str] = mapped_column(
    String(255),
    nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
    Boolean,
    default=True,
    server_default=true(),
    nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    #ORM relationship
    team_memberships: Mapped[list["TeamMembership"]]=relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True
    )
    comments: Mapped[list["Comment"]] = relationship(
    back_populates="author"
    )
    activities: Mapped[list["Activity"]] = relationship(
    back_populates="user"
    )
    assigned_tasks: Mapped[list["Task"]] = relationship(
    back_populates="assignee"
    )
