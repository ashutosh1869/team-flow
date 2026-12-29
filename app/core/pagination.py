from sqlalchemy import select, func
from sqlalchemy.orm import Session


def paginate_query(
    db: Session,
    query,
    *,
    page: int,
    limit: int,
):
    total = db.scalar(
        select(func.count()).select_from(
            query.order_by(None).subquery()
        )
    ) or 0

    offset = (page - 1) * limit

    items = db.scalars(
        query
        .offset(offset)
        .limit(limit)
    ).all()

    total_pages = (
        (total + limit - 1) // limit
        if total
        else 0
    )

    return {
        "items": items,
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
    }