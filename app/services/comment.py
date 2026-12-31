from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from app.core.pagination  import paginate_query
from fastapi import HTTPException, status

from app.db.models.project import Project
from app.db.models.task import Task
from app.db.models.comment import Comment
from app.db.models.team_membership import TeamMembership
from app.schemas.comment import CommentCreate,CommentUpdate
from app.db.models.user import User


def get_authorized_task(
    db: Session,
    user,
    project_id: int,
    task_id: int,
):
    # 1. Find project
    project = db.scalar(
        select(Project).where(Project.id == project_id)
    )

    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # 2. Verify team membership
    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == project.team_id,
            TeamMembership.user_id == user.id,
        )
    )

    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    # 3. Verify task belongs to this project
    task = db.scalar(
        select(Task).where(
            Task.id == task_id,
            Task.project_id == project_id,
        )
    )

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )

    return project, task


def create_task_comment(
    db: Session,
    user,
    project_id: int,
    task_id: int,
    payload: CommentCreate,
):
    project, task = get_authorized_task(
        db, user, project_id, task_id
    )

    if project.status == "ARCHIVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot comment on an archived project",
        )

    comment = Comment(
        content=payload.content,
        task_id=task.id,
        author_id=user.id,
    )

    try:
        db.add(comment)
        db.commit()
        db.refresh(comment)

        return comment

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create comment",
        )


def get_task_comments(
    db: Session,
    user,
    project_id: int,
    task_id: int,
    page,
    limit,
):
    _, task = get_authorized_task(
        db, user, project_id, task_id
    )

    query = (
    select(Comment)
    .where(Comment.task_id == task.id)
    .order_by(Comment.created_at.asc(), Comment.id.asc())
)

    return paginate_query(
        db,
        query,
        page=page,
        limit=limit,
    )

def get_authorized_comment(
    db: Session,
    user: User,
    project_id: int,
    task_id: int,
    comment_id: int,
):
    project, task = get_authorized_task(
        db=db,
        user=user,
        project_id=project_id,
        task_id=task_id,
    )

    comment = db.scalar(
        select(Comment).where(
            Comment.id == comment_id,
            Comment.task_id == task.id,
        )
    )

    if comment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Comment not found",
        )

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == project.team_id,
            TeamMembership.user_id == user.id,
        )
    )

    return project, comment, membership

def update_comment(
    db: Session,
    user: User,
    project_id: int,
    task_id: int,
    comment_id: int,
    payload: CommentUpdate,
):
    project, comment, membership = get_authorized_comment(
        db=db,
        user=user,
        project_id=project_id,
        task_id=task_id,
        comment_id=comment_id,
    )

    if project.status == "ARCHIVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify comments in an archived project",
        )

    if comment.author_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only edit your own comments",
        )

    comment.content = payload.content

    try:
        db.commit()
        db.refresh(comment)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update comment",
        )

    return comment


def delete_comment(
    db: Session,
    user: User,
    project_id: int,
    task_id: int,
    comment_id: int,
):
    project, comment, membership = get_authorized_comment(
        db=db,
        user=user,
        project_id=project_id,
        task_id=task_id,
        comment_id=comment_id,
    )

    if project.status == "ARCHIVED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot modify comments in an archived project",
        )

    is_author = comment.author_id == user.id
    is_admin = membership.role in ["OWNER", "ADMIN"]

    if not is_author and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to delete this comment",
        )

    try:
        db.delete(comment)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete comment",
        )