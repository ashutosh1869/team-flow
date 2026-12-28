
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app.db.models import Team, TeamMembership
from app.db.models import User
from app.schemas.team import (TeamCreate,
                              TeamResponse,
                              TeamUpdate,
                              TeamMemberAdd)
from sqlalchemy import select
from app.core.exceptions import AppException
from sqlalchemy.exc import IntegrityError,SQLAlchemyError


#helper function
def get_requester_membership(
    db: Session,
    user: User,
    team_id: int
) -> TeamMembership:

    statement = select(TeamMembership).where(
        TeamMembership.team_id == team_id,
        TeamMembership.user_id == user.id
    )

    membership = db.scalar(statement)

    if membership is None:
        raise AppException(
            message="Team not found",
            status_code=404
        )

    return membership

def create_team(
    db: Session,
    user: User,
    team_data: TeamCreate
) -> Team:

    try:
        # 1. Create the team
        new_team = Team(
            name=team_data.name
        )

        db.add(new_team)

        # 2. Save the team temporarily to generate its ID
        db.flush()

        # 3. Create membership for the creator
        owner_membership = TeamMembership(
            user_id=user.id,
            team_id=new_team.id,
            role="OWNER"
        )

        db.add(owner_membership)

        # 4. Commit both records together
        db.commit()

        db.refresh(new_team)

        return new_team

    except Exception:
        db.rollback()
        raise

def get_user_teams(db: Session, user: User) -> list[Team]:
    statement = (
        select(Team)
        .join(TeamMembership)
        .where(TeamMembership.user_id == user.id)
        .order_by(Team.id)
    )

    teams = db.scalars(statement).all()

    return list(teams)


def get_team_details(
    db: Session,
    user: User,
    team_id: int
) -> Team:

    statement = (
        select(Team)
        .join(TeamMembership)
        .where(
            Team.id == team_id,
            TeamMembership.user_id == user.id
        )
    )

    team = db.scalar(statement)

    if team is None:
        raise AppException(
            message="Team not found",
            status_code=404
        )

    return team


def update_team(
    db: Session,
    user: User,
    team_id: int,
    team_data: TeamUpdate
) -> Team:

    # Find the user's membership in this team
    statement = select(TeamMembership).where(
        TeamMembership.team_id == team_id,
        TeamMembership.user_id == user.id
    )

    membership = db.scalar(statement)

    # Hide team existence from non-members
    if membership is None:
        raise AppException(
            message="Team not found",
            status_code=404
        )

    # Only OWNER can update team details
    if membership.role != "OWNER":
        raise AppException(
            message="Only the team owner can update team details",
            status_code=403
        )

    # Find the team
    team = db.get(Team, team_id)

    if team is None:
        raise AppException(
            message="Team not found",
            status_code=404
        )

    # Get only the fields supplied in the request
    update_data = team_data.model_dump(exclude_unset=True)

    if not update_data:
        raise AppException(
            message="At least one field must be provided",
            status_code=400
        )

    # A team name cannot be null
    if "name" in update_data and update_data["name"] is None:
        raise AppException(
            message="Team name cannot be null",
            status_code=422
        )

    # Update supplied fields
    for field, value in update_data.items():
        setattr(team, field, value)

    try:
        db.commit()
        db.refresh(team)

    except Exception:
        db.rollback()
        raise

    return team

def add_team_member(
    db: Session,
    user: User,
    team_id: int,
    member_data: TeamMemberAdd
):

    # Check the requester's membership.
    requester_membership = get_requester_membership(
        db=db,
        user=user,
        team_id=team_id
    )

    # Only OWNER and ADMIN can add members.
    if requester_membership.role not in ["OWNER", "ADMIN"]:
        raise AppException(
            message="You do not have permission to add team members",
            status_code=403
        )

    # Find the existing user account.
    statement = select(User).where(
        User.email == str(member_data.email)
    )

    new_user = db.scalar(statement)

    if new_user is None:
        raise AppException(
            message="User not found",
            status_code=404
        )

    # Check whether the user is already a member.
    existing_membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == new_user.id
        )
    )

    if existing_membership is not None:
        raise AppException(
            message="User is already a member of this team",
            status_code=409
        )

    # Create membership with the default MEMBER role.
    membership = TeamMembership(
        team_id=team_id,
        user_id=new_user.id,
        role="MEMBER"
    )

    try:
        db.add(membership)
        db.commit()
        db.refresh(membership)

    except IntegrityError:
        db.rollback()
        raise AppException(
            message="User is already a member of this team",
            status_code=409
        )

    except Exception:
        db.rollback()
        raise

    return {
        "user_id": new_user.id,
        "full_name": new_user.full_name,
        "email": new_user.email,
        "role": membership.role,
        "joined_at": membership.joined_at
    }



def get_team_members(
    db: Session,
    user: User,
    team_id: int
):

    # Anyone belonging to the team can view its members.
    get_requester_membership(
        db=db,
        user=user,
        team_id=team_id
    )

    statement = (
        select(TeamMembership, User)
        .join(User, TeamMembership.user_id == User.id)
        .where(TeamMembership.team_id == team_id)
        .order_by(TeamMembership.joined_at)
    )

    results = db.execute(statement).all()

    members = []

    for membership, member_user in results:
        members.append({
            "user_id": member_user.id,
            "full_name": member_user.full_name,
            "email": member_user.email,
            "role": membership.role,
            "joined_at": membership.joined_at
        })

    return members


def update_team_member_role(
    db,
    user,
    team_id: int,
    user_id: int,
    new_role: str
):
    # 1. Check requester's membership
    requester_membership = get_requester_membership(
        db, user, team_id
    )

    # 2. Only OWNER can change roles
    if requester_membership.role != "OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the team owner can change member roles"
        )

    # 3. Find the target membership
    target_membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user_id
        )
    )

    if target_membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team member not found"
        )

    # 4. Prevent modifying the OWNER
    if target_membership.role == "OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner role cannot be changed"
        )

    # 5. Update role
    target_membership.role = new_role

    db.commit()
    db.refresh(target_membership)

    return target_membership

def remove_team_member(
    db,
    user,
    team_id: int,
    user_id: int
):
    # 1. Check requester's membership
    requester_membership = get_requester_membership(
        db, user, team_id
    )

    # 2. Only OWNER and ADMIN can remove members
    if requester_membership.role not in ["OWNER", "ADMIN"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to remove members"
        )

    # 3. Find target membership
    target_membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user_id
        )
    )

    if target_membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team member not found"
        )

    # 4. Protect the OWNER
    if target_membership.role == "OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The team owner cannot be removed"
        )

    # 5. Prevent owner self-removal
    if user_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot remove yourself from this team"
        )

    # 6. Delete only the membership
    db.delete(target_membership)
    db.commit()

    return {
        "message": "Team member removed successfully"
    }

#delete team 
def delete_team(
    db: Session,
    user: User,
    team_id: int
) -> None:

    # Check whether requester belongs to the team
    membership = get_requester_membership(
        db,
        user,
        team_id
    )

    # Only OWNER can delete a team
    if membership.role != "OWNER":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the team owner can delete this team"
        )

    team = db.get(Team, team_id)

    try:
        db.delete(team)
        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise





