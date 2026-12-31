from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db.models.activity import Activity
from app.db.models import TeamMembership
from fastapi.encoders import jsonable_encoder
from app.core.pagination import paginate_query

def record_activity(
    db,
    *,
    team_id: int,
    actor_id: int,
    entity_type: str,
    entity_id: int,
    action: str,
    metadata: dict | None = None,
) -> Activity:
    activity = Activity(
        team_id=team_id,
        actor_id=actor_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        activity_metadata=jsonable_encoder(metadata) or {},
    )

    db.add(activity)

    return activity


def get_team_activities(
    db: Session,
    *,
    user,
    team_id: int,
    page: int = 1,
    limit: int = 20,
    action: str | None = None,
    entity_type: str | None = None,
):
    membership = db.scalar(
        select(TeamMembership.id).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=404,
            detail="Team not found"
        )

    query = select(Activity).where(Activity.team_id == team_id)

    if action is not None:
        query = query.where(Activity.action == action)

    if entity_type is not None:
        query = query.where(Activity.entity_type == entity_type)

    query = query.order_by(
        Activity.created_at.desc(),
        Activity.id.desc(),
    )

    return paginate_query(
        db,
        query,
        page=page,
        limit=limit,
    )