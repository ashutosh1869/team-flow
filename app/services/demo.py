from app.schemas.demo import TaskCreate,TaskResponse

def create_demo_task(task:TaskCreate)-> TaskResponse:
    return TaskResponse(
        id=1,
        title=task.title,
        description=task.description,
        priority=task.priority,
        status="todo"
    )