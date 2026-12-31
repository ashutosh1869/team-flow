
from fastapi import APIRouter, Depends, status,Response,Query
from sqlalchemy.orm import Session
from app.schemas.common import PaginatedResponse
from app.api.deps import get_db, get_current_user
from app.db.models import User
from app.schemas.team import (TeamCreate,
                               TeamResponse,
                               TeamUpdate,
                               TeamMemberAdd,
                               TeamMemberResponse,
                               TeamMemberRoleUpdate)
from app.services.team import (create_team,
                               get_user_teams,
                                get_team_details,
                                update_team,
                                add_team_member,
                                get_team_members,
                                update_team_member_role,
                                remove_team_member,
                                delete_team)
from app.schemas.activity import ActivityResponse
from app.services.activity import get_team_activities

router = APIRouter(
    prefix="/teams",
    tags=["Teams"]
)


@router.post(
    "",
    response_model=TeamResponse,
    status_code=status.HTTP_201_CREATED
)
def create_new_team(
    team_data: TeamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return create_team(
        db=db,
        user=current_user,
        team_data=team_data
    )


@router.get("", response_model=list[TeamResponse])
def list_my_teams(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_user_teams(db=db, user=current_user)


@router.get("/{team_id}", response_model=TeamResponse)
def get_team(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_team_details(
        db=db,
        user=current_user,
        team_id=team_id
    )

@router.patch(
    "/{team_id}",
    response_model=TeamResponse
)
def update_existing_team(
    team_id: int,
    team_data: TeamUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return update_team(
        db=db,
        user=current_user,
        team_id=team_id,
        team_data=team_data
    )


@router.post(
    "/{team_id}/members",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_201_CREATED
)
def add_member_to_team(
    team_id: int,
    member_data: TeamMemberAdd,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return add_team_member(
        db=db,
        user=current_user,
        team_id=team_id,
        member_data=member_data
    )


@router.get(
    "/{team_id}/members",
    response_model=list[TeamMemberResponse]
)
def list_team_members(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_team_members(
        db=db,
        user=current_user,
        team_id=team_id
    )

@router.patch(
    "/{team_id}/members/{user_id}/role"
)
def update_member_role(
    team_id: int,
    user_id: int,
    role_data: TeamMemberRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return update_team_member_role(
        db,
        current_user,
        team_id,
        user_id,
        role_data.role
    )


@router.delete(
    "/{team_id}/members/{user_id}"
)
def remove_member(
    team_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return remove_team_member(
        db,
        current_user,
        team_id,
        user_id
    )

@router.delete(
    "/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_team_endpoint(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    delete_team(
        db=db,
        user=current_user,
        team_id=team_id
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)



@router.get(
    "/{team_id}/activities",
    response_model=PaginatedResponse[ActivityResponse]
)
def list_team_activities(
    team_id: int,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    action: str | None = Query(default=None, min_length=1, max_length=100),
    entity_type: str | None = Query(default=None, min_length=1, max_length=50),
):
    return get_team_activities(
        db=db,
        user=current_user,
        team_id=team_id,
        page=page,
        limit=limit,
        action=action,
        entity_type=entity_type
    )