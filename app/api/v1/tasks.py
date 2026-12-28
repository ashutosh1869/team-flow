from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.db.models import User
from app.schemas.task import TaskCreate, TaskResponse,TaskUpdate
from app.services.task import (create_task as create_task_service,
                                        get_project_tasks,
                                            get_project_task_by_id,
                                            update_project_task,
                                            delete_project_task)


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
    response_model=list[TaskResponse]
)
def list_project_tasks(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return get_project_tasks(
        db=db,
        user=current_user,
        project_id=project_id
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


