from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db.models.activity import Activity
from app.db.models import TeamMembership
from fastapi.encoders import jsonable_encoder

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

    base_query = select(Activity).where(
        Activity.team_id == team_id
    )

    total = db.scalar(
        select(func.count()).select_from(
            base_query.subquery()
        )
    )

    offset = (page - 1) * limit

    activities = db.scalars(
        base_query
        .order_by(
            Activity.created_at.desc(),
            Activity.id.desc()
        )
        .offset(offset)
        .limit(limit)
    ).all()

    return {
        "items": activities,
        "total": total,
        "page": page,
        "limit": limit
    }