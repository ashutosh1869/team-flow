from fastapi import APIRouter, Depends, status,Query
from sqlalchemy.orm import Session
from typing import Literal
from datetime import date
from app.api.deps import get_db, get_current_user
from app.db.models import User
from app.schemas.task import TaskCreate, TaskResponse,TaskUpdate,TaskListResponse
from app.api.deps import PaginationParams
from app.services.task import (create_task as create_task_service,
                                        get_project_tasks,
                                            get_project_task_by_id,
                                            update_project_task,
                                            delete_project_task)
from app.schemas.comment import CommentCreate, CommentResponse,CommentUpdate
from app.services.comment import (
    create_task_comment,
    get_task_comments,
    delete_comment,
    update_comment
)
from app.schemas.common import PaginatedResponse

router = APIRouter(
    prefix="/projects",
    tags=["Tasks"]
)


@router.post(
    "/{project_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED
)
def create_new_task(
    project_id: int,
    task_data: TaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return create_task_service(
        db=db,
        user=current_user,
        project_id=project_id,
        task_data=task_data
    )

@router.get(
    "/{project_id}/tasks",
    response_model=TaskListResponse
)
def list_project_tasks(
    project_id: int,
    pagination: PaginationParams = Depends(),
    status: Literal["TODO", "IN_PROGRESS", "DONE"] | None = None,
    priority: Literal["LOW", "MEDIUM", "HIGH", "URGENT"] | None = None,
    assignee_id: int | None = Query(default=None, ge=1),
    unassigned: bool = False,
    due_date_from: date | None = None,
    due_date_to: date | None = None,
    search: str | None = Query(default=None, max_length=100),
    sort_by: Literal[
        "created_at",
        "updated_at",
        "due_date",
        "title",
        "priority",
        "status",
    ] = "created_at",
    sort_order: Literal["asc", "desc"] = "desc",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return get_project_tasks(
        db,
        user,
        project_id,
        page=pagination.page,
        limit=pagination.limit,
        status=status,
        priority=priority,
        assignee_id=assignee_id,
        unassigned=unassigned,
        due_date_from=due_date_from,
        due_date_to=due_date_to,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get(
    "/{project_id}/tasks/{task_id}",
    response_model=TaskResponse
)
def retrieve_project_task(
    project_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_project_task_by_id(
        db=db,
        user=current_user,
        project_id=project_id,
        task_id=task_id
    )


@router.patch(
    "/{project_id}/tasks/{task_id}",
    response_model=TaskResponse
)
def update_task(
    project_id: int,
    task_id: int,
    task_data: TaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return update_project_task(
        db=db,
        user=current_user,
        project_id=project_id,
        task_id=task_id,
        task_data=task_data
    )

@router.delete(
    "/{project_id}/tasks/{task_id}",
    status_code=204
)
def delete_task(
    project_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    delete_project_task(
        db=db,
        user=current_user,
        project_id=project_id,
        task_id=task_id
    )

@router.post(
    "/{project_id}/tasks/{task_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    project_id: int,
    task_id: int,
    payload: CommentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return create_task_comment(
        db=db,
        user=current_user,
        project_id=project_id,
        task_id=task_id,
        payload=payload,
    )


@router.get(
    "/{project_id}/tasks/{task_id}/comments",
    response_model=PaginatedResponse[CommentResponse],
)
def list_comments(
    project_id: int,
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    pagination: PaginationParams = Depends(),
):
    return get_task_comments(
        db=db,
        user=current_user,
        project_id=project_id,
        task_id=task_id,
        page=pagination.page,
        limit=pagination.limit
    )

@router.patch(
    "/{project_id}/tasks/{task_id}/comments/{comment_id}",
    response_model=CommentResponse,
)
def edit_comment(
    project_id: int,
    task_id: int,
    comment_id: int,
    payload: CommentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return update_comment(
        db=db,
        user=current_user,
        project_id=project_id,
        task_id=task_id,
        comment_id=comment_id,
        payload=payload,
    )

@router.delete(
    "/{project_id}/tasks/{task_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_comment(
    project_id: int,
    task_id: int,
    comment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delete_comment(
        db=db,
        user=current_user,
        project_id=project_id,
        task_id=task_id,
        comment_id=comment_id,
    )
