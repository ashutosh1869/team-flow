from datetime import datetime,date
from sqlalchemy import DateTime,String,func,ForeignKey,Text,Date
from sqlalchemy.orm import Mapped,mapped_column,relationship

from app.db.base import Base

class Project(Base):
    __tablename__= "projects"
    id:Mapped[int]=mapped_column(
        primary_key=True
    )
    name:Mapped[str]=mapped_column(
        String(150),
        nullable=False
    )
    description:Mapped[str |  None]=mapped_column(
        String(500),
        nullable=True
    )
    team_id: Mapped[int]=mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    start_date: Mapped[date | None] = mapped_column(
    Date,
    nullable=True
    )
    created_at:Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at:Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    due_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True
    )
    created_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False
    )
    status: Mapped[str] = mapped_column(
    String(20),
    default="ACTIVE",
    nullable=False
    )

    #ORM relationship
    team: Mapped["Team"] = relationship(
        back_populates="projects"
    )
    tasks: Mapped[list["Task"]]= relationship(
        back_populates="projects",
        cascade="all, delete-orphan",
        passive_deletes=True
    )

    
    
