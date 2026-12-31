from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.core.exceptions import AppException
from app.db.models import Project, TeamMembership, User
from app.schemas.project import ProjectCreate,ProjectUpdate
from app.services.activity import record_activity
from datetime import date
from sqlalchemy import select, or_

from app.core.pagination import paginate_query

def create_project(
    db: Session,
    user: User,
    team_id: int,
    project_data: ProjectCreate
) -> Project:

    # 1. Verify that the requester belongs to the team.
    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(
            message="Team not found",
            status_code=404
        )

    # 2. Only OWNER and ADMIN can create projects.
    if membership.role not in ["OWNER", "ADMIN"]:
        raise AppException(
            message="You do not have permission to create projects",
            status_code=403
        )

    # 3. Create the project.
    new_project = Project(
        name=project_data.name,
        description=project_data.description,
        team_id=team_id,
        start_date=project_data.start_date,
        due_date=project_data.due_date,
        created_by_id=user.id
    )

    try:
        db.add(new_project)
        db.flush()

        record_activity(
            db,
            team_id=new_project.team_id,
            actor_id=user.id,
            entity_type="PROJECT",
            entity_id=new_project.id,
            action="PROJECT_CREATED",
            metadata={
                "project_name": new_project.name,
            },
        )

        db.commit()
        db.refresh(new_project)

    except SQLAlchemyError:
        db.rollback()
        raise

    return new_project


def get_team_projects(
    db: Session,
    user: User,
    team_id: int,
    page: int = 1,
    limit: int = 20,
    status: str | None = None,
    search: str | None = None,
    due_date_from: date | None = None,
    due_date_to: date | None = None
):
    # 1. Verify team membership
    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(
            message="Team not found",
            status_code=404
        )

    # 2. Validate date range
    if (
        due_date_from is not None
        and due_date_to is not None
        and due_date_from > due_date_to
    ):
        raise AppException(
            message="due_date_from cannot be later than due_date_to",
            status_code=422
        )

    # 3. Build base query
    query = select(Project).where(
        Project.team_id == team_id
    )

    # 4. Apply status filter
    if status is not None:
        query = query.where(
            Project.status == status
        )

    # 5. Apply keyword search
    if search and search.strip():
        search_pattern = f"%{search.strip()}%"

        query = query.where(
            or_(
                Project.name.ilike(search_pattern),
                Project.description.ilike(search_pattern)
            )
        )

    # 6. Apply due-date range
    if due_date_from is not None:
        query = query.where(
            Project.due_date >= due_date_from
        )

    if due_date_to is not None:
        query = query.where(
            Project.due_date <= due_date_to
        )

    # 7. Stable ordering
    query = query.order_by(
        Project.created_at.desc(),
        Project.id.desc()
    )

    # 8. Shared pagination
    return paginate_query(
        db=db,
        query=query,
        page=page,
        limit=limit
    )


def get_project_by_id(
    db: Session,
    user: User,
    team_id: int,
    project_id: int
) -> Project:

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(
            message="Team not found",
            status_code=404
        )

    project = db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.team_id == team_id
        )
    )

    if project is None:
        raise AppException(
            message="Project not found",
            status_code=404
        )

    return project


def update_project(
    db: Session,
    user: User,
    team_id: int,
    project_id: int,
    project_data: ProjectUpdate
) -> Project:

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(message="Team not found", status_code=404)

    if membership.role not in ["OWNER", "ADMIN"]:
        raise AppException(
            message="You do not have permission to update projects",
            status_code=403
        )

    project = db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.team_id == team_id
        )
    )

    if project is None:
        raise AppException(message="Project not found", status_code=404)

    if project.status == "ARCHIVED":
        raise AppException(
            message="Archived projects cannot be updated",
            status_code=409
        )

    update_data = project_data.model_dump(exclude_unset=True)
    if not update_data:
        raise AppException(
            message="At least one field must be provided",
            status_code=422
        )

    if "name" in update_data:
        
        name = update_data["name"]

        if not isinstance(name, str) or not name.strip():
            raise AppException(
                message="Project name cannot be empty",
                status_code=422
            )
    new_start_date = update_data.get("start_date", project.start_date)
    new_due_date = update_data.get("due_date", project.due_date)

    if (
        new_start_date is not None
        and new_due_date is not None
        and new_due_date < new_start_date
    ):
        raise AppException(
            message="Due date cannot be earlier than start date",
            status_code=422
        )

    
    old_values = {
    "name": project.name,
    "description": project.description,
    "start_date": project.start_date,
    "due_date": project.due_date,
    }



    for field, value in update_data.items():
        setattr(project, field, value)

    
    new_values = {
        "name": project.name,
        "description": project.description,
        "start_date": project.start_date,
        "due_date": project.due_date,
    }
    changes = {
        field: {
            "old": old_values[field],
            "new": new_values[field],
        }
        for field in old_values
        if old_values[field] != new_values[field]
    }
    if changes:
        record_activity(
            db,
            team_id=project.team_id,
            actor_id=user.id,
            entity_type="PROJECT",
            entity_id=project.id,
            action="PROJECT_UPDATED",
            metadata={
                "changes": changes,
            },
        )
    try:
        db.commit()
        db.refresh(project)
    except SQLAlchemyError:
        db.rollback()
        raise

    return project

def archive_project(
    db: Session,
    user: User,
    team_id: int,
    project_id: int
) -> Project:

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(message="Team not found", status_code=404)

    if membership.role not in ["OWNER", "ADMIN"]:
        raise AppException(
            message="You do not have permission to archive projects",
            status_code=403
        )

    project = db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.team_id == team_id
        )
    )

    if project is None:
        raise AppException(message="Project not found", status_code=404)

    if project.status == "ARCHIVED":
        return project

    project.status = "ARCHIVED"

    try:
        db.commit()
        db.refresh(project)
    except SQLAlchemyError:
        db.rollback()
        raise

    return project
