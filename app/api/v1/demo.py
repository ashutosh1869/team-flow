from fastapi import APIRouter,Depends
from app.schemas.demo import TaskCreate,TaskResponse
from app.api.deps import get_app_info
from app.services.demo import create_demo_task
from app.core.exceptions import AppException

router = APIRouter()


@router.get("/hello", tags=["Demo"])
def hello():
    return {
        "message": "Hello from TeamFlow!"
    }

@router.get("/info",tags =["Demo"])
def get_info(app_info:dict = Depends(get_app_info)):
    return app_info

@router.post(
    "/tasks",
    response_model=TaskResponse,
    status_code=201
)
def create_task(task:TaskCreate):
    return create_demo_task(task)

@router.get("/error",tags=["Demo"])
def trigger_error():
    raise AppException(
        message="This is a demonstration error",
        status_code=400
    )