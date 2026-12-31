from sqlalchemy import select,func,or_,case
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from datetime import date
from app.core.exceptions import AppException
from app.db.models import Project, TeamMembership, Task, User
from app.schemas.task import TaskCreate,TaskUpdate
from app.services.activity import record_activity
from app.core.pagination import paginate_query
#TODO: add cross-resource rule in update_tasks

def create_task(
    db: Session,
    user: User,
    project_id: int,
    task_data: TaskCreate
) -> Task:

    project = db.scalar(
        select(Project).where(Project.id == project_id)
    )

    if project is None:
        raise AppException(
            message="Project not found",
            status_code=404
        )

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == project.team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(
            message="Project not found",
            status_code=404
        )

    if project.status == "ARCHIVED":
        raise AppException(
            message="Cannot create tasks in an archived project",
            status_code=409
        )
    validate_task_due_date(project, task_data.due_date)

    new_task = Task(
        title=task_data.title,
        description=task_data.description,
        status=task_data.status,
        priority=task_data.priority,
        due_date=task_data.due_date,
        project_id=project.id
    )

    try:
        db.add(new_task)
        db.flush()

        record_activity(
            db,
            team_id=project.team_id,
            actor_id=user.id,
            entity_type="TASK",
            entity_id=new_task.id,
            action="TASK_CREATED",
            metadata={
                "task_title": new_task.title,
                "project_id": project.id,
            },
        )
        db.commit()
        db.refresh(new_task)

    except SQLAlchemyError:
        db.rollback()
        raise

    return new_task

def get_project_tasks(
    db: Session,
    user: User,
    project_id: int,
    *,
    page: int = 1,
    limit: int = 20,
    status: str | None = None,
    priority: str | None = None,
    assignee_id: int | None = None,
    unassigned: bool = False,
    due_date_from: date | None = None,
    due_date_to: date | None = None,
    search: str | None = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
):
    project = db.scalar(
        select(Project).where(Project.id == project_id)
    )

    if project is None:
        raise AppException(
            status_code=404,
            message="Project not found",
        )

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == project.team_id,
            TeamMembership.user_id == user.id,
        )
    )

    if membership is None:
        raise AppException(
            status_code=404,
            message="Project not found",
        )

    if assignee_id is not None and unassigned:
        raise AppException(
            status_code=422,
            message="Cannot combine assignee_id with unassigned=true",
        )

    if (
        due_date_from is not None
        and due_date_to is not None
        and due_date_from > due_date_to
    ):
        raise AppException(
            status_code=422,
            message="due_date_from cannot be after due_date_to",
        )

    sort_columns = {
        "created_at": Task.created_at,
        "updated_at": Task.updated_at,
        "due_date": Task.due_date,
        "title": Task.title,
        "priority":case(
        (Task.priority == "URGENT", 1),
        (Task.priority == "HIGH", 2),
        (Task.priority == "MEDIUM", 3),
        (Task.priority == "LOW", 4),
    ),
        "status": case(
        (Task.status == "TODO", 1),
        (Task.status == "IN_PROGRESS", 2),
        (Task.status == "DONE", 3),
    ),
    }
    
    query = (
    select(Task)
    .where(Task.project_id == project_id)
    
    )
    if status is not None:
        query = query.where(Task.status == status)

    if priority is not None:
        query = query.where(Task.priority == priority)

    if assignee_id is not None:
        query = query.where(Task.assignee_id == assignee_id)

    if unassigned:
        query = query.where(Task.assignee_id.is_(None))

    if due_date_from is not None:
        query = query.where(Task.due_date >= due_date_from)

    if due_date_to is not None:
        query = query.where(Task.due_date <= due_date_to)

    if search and search.strip():
        search_pattern = f"%{search.strip()}%"

        query = query.where(
            or_(
                Task.title.ilike(search_pattern),
                Task.description.ilike(search_pattern),
            )
        )

    sort_column = sort_columns[sort_by]

    if sort_order == "asc":
        query = query.order_by(
            sort_column.asc().nulls_last(),
            Task.id.asc(),
        )
    else:
        query = query.order_by(
            sort_column.desc().nulls_last(),
            Task.id.desc(),
        )
    

    

    return paginate_query(
        db,
        query,
        page=page,
        limit=limit,
    )


def get_project_task_by_id(
    db: Session,
    user: User,
    project_id: int,
    task_id: int
) -> Task:

    project = db.scalar(
        select(Project).where(Project.id == project_id)
    )

    if project is None:
        raise AppException(
            message="Project not found",
            status_code=404
        )

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == project.team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(
            message="Project not found",
            status_code=404
        )

    task = db.scalar(
        select(Task).where(
            Task.id == task_id,
            Task.project_id == project_id
        )
    )

    if task is None:
        raise AppException(
            message="Task not found",
            status_code=404
        )

    return task



def update_project_task(
    db: Session,
    user: User,
    project_id: int,
    task_id: int,
    task_data: TaskUpdate,
) -> Task:

    # 1. Find project
    project = db.scalar(
        select(Project).where(Project.id == project_id)
    )

    if project is None:
        raise AppException(
            message="Project not found",
            status_code=404,
        )

    # 2. Verify team membership
    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == project.team_id,
            TeamMembership.user_id == user.id,
        )
    )

    if membership is None:
        raise AppException(
            message="Project not found",
            status_code=404,
        )

    # 3. Find task within this project
    task = db.scalar(
        select(Task).where(
            Task.id == task_id,
            Task.project_id == project_id,
        )
    )

    if task is None:
        raise AppException(
            message="Task not found",
            status_code=404,
        )

    # 4. Reject updates in archived projects
    if project.status == "ARCHIVED":
        raise AppException(
            message="Cannot update tasks in an archived project",
            status_code=409,
        )

    # 5. Extract explicitly supplied fields
    update_data = task_data.model_dump(exclude_unset=True)

    if not update_data:
        raise AppException(
            message="At least one field must be provided",
            status_code=422,
        )

    # 6. Validate requested changes before applying them
    if "assignee_id" in update_data:
        assignee_id = update_data["assignee_id"]

        if assignee_id is not None:
            validate_task_assignee(
                db=db,
                team_id=project.team_id,
                assignee_id=assignee_id,
            )

    if "due_date" in update_data:
        validate_task_due_date(
            project=project,
            due_date=update_data["due_date"],
        )

    # 7. Capture old values
    old_values = {
        field: getattr(task, field)
        for field in update_data
    }

    # 8. Apply updates once
    for field, value in update_data.items():
        setattr(task, field, value)

    # 9. Identify actual changes
    changes = {
        field: {
            "old": old_values[field],
            "new": getattr(task, field),
        }
        for field in update_data
        if old_values[field] != getattr(task, field)
    }

    try:
        # 10. Record specific status change
        if "status" in changes:
            record_activity(
                db,
                team_id=project.team_id,
                actor_id=user.id,
                entity_type="TASK",
                entity_id=task.id,
                action="TASK_STATUS_CHANGED",
                metadata={
                    "old_status": changes["status"]["old"],
                    "new_status": changes["status"]["new"],
                },
            )

        # 11. Record assignment or unassignment
        if "assignee_id" in changes:
            record_activity(
                db,
                team_id=project.team_id,
                actor_id=user.id,
                entity_type="TASK",
                entity_id=task.id,
                action="TASK_ASSIGNED",
                metadata={
                    "old_assignee_id": changes["assignee_id"]["old"],
                    "new_assignee_id": changes["assignee_id"]["new"],
                },
            )

        # 12. Record other meaningful task updates
        other_changes = {
            field: change
            for field, change in changes.items()
            if field not in ("status", "assignee_id")
        }

        if other_changes:
            record_activity(
                db,
                team_id=project.team_id,
                actor_id=user.id,
                entity_type="TASK",
                entity_id=task.id,
                action="TASK_UPDATED",
                metadata=({
                    "changes": other_changes,
                },)
            )

        # 13. Commit business update and activities together
        db.commit()
        db.refresh(task)

    except SQLAlchemyError:
        db.rollback()
        raise

    return task

def validate_task_assignee(
    db: Session,
    team_id: int,
    assignee_id: int
) -> None:
    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == assignee_id
        )
    )

    if membership is None:
        raise AppException(
            message="Assignee must be a member of this team",
            status_code=422
        )

def validate_task_due_date(
    project: Project,
    due_date: date | None
) -> None:
    if due_date is None:
        return

    if (
        project.start_date is not None
        and due_date < project.start_date
    ):
        raise AppException(
            message="Task due date cannot be before project start date",
            status_code=422
        )

    if (
        project.due_date is not None
        and due_date > project.due_date
    ):
        raise AppException(
            message="Task due date cannot be after project due date",
            status_code=422
        )

def delete_project_task(
    db: Session,
    user: User,
    project_id: int,
    task_id: int,
) -> None:
    # 1. Find project
    project = db.scalar(
        select(Project).where(Project.id == project_id)
    )

    if project is None:
        raise AppException(
            message="Project not found",
            status_code=404
        )

    # 2. Verify team membership
    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == project.team_id,
            TeamMembership.user_id == user.id
        )
    )

    if membership is None:
        raise AppException(
            message="Project not found",
            status_code=404
        )

    # 3. Find task within the specified project
    task = db.scalar(
        select(Task).where(
            Task.id == task_id,
            Task.project_id == project_id
        )
    )

    if task is None:
        raise AppException(
            message="Task not found",
            status_code=404
        )

    # 4. Check permissions
    if membership.role not in ("OWNER", "ADMIN"):
        raise AppException(
            message="You do not have permission to delete tasks",
            status_code=403
        )

    # 5. Prevent modification of archived projects
    if project.status == "ARCHIVED":
        raise AppException(
            message="Cannot delete tasks in an archived project",
            status_code=409
        )

    # 6. Delete task
    try:
        db.delete(task)
        db.commit()

    except SQLAlchemyError:
        db.rollback()
        raise
