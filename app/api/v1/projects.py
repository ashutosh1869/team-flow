from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.db.models import User
from app.schemas.project import ProjectCreate, ProjectResponse,ProjectUpdate
from app.services.project import (create_project as create_project_service,
                                    get_team_projects,
                                    get_project_by_id,
                                     update_project as update_project_service,
                                    archive_project as archive_project_service,)


router = APIRouter(
    prefix="/teams",
    tags=["Projects"]
)


@router.post(
    "/{team_id}/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED
)
def create_new_project(
    team_id: int,
    project_data: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return create_project_service(
        db=db,
        user=current_user,
        team_id=team_id,
        project_data=project_data
    )

@router.get(
    "/{team_id}/projects",
    response_model=list[ProjectResponse]
)
def list_team_projects(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_team_projects(
        db=db,
        user=current_user,
        team_id=team_id
    )


@router.get(
    "/{team_id}/projects/{project_id}",
    response_model=ProjectResponse
)
def retrieve_project(
    team_id: int,
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_project_by_id(
        db=db,
        user=current_user,
        team_id=team_id,
        project_id=project_id
    )

@router.patch(
    "/{team_id}/projects/{project_id}",
    response_model=ProjectResponse
)
def update_existing_project(
    team_id: int,
    project_id: int,
    project_data: ProjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return update_project_service(
        db=db,
        user=current_user,
        team_id=team_id,
        project_id=project_id,
        project_data=project_data
    )


@router.post(
    "/{team_id}/projects/{project_id}/archive",
    response_model=ProjectResponse
)
def archive_existing_project(
    team_id: int,
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return archive_project_service(
        db=db,
        user=current_user,
        team_id=team_id,
        project_id=project_id
    )

