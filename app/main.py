
from fastapi import FastAPI,Request
from app.api.router import api_router
from app.core.config import get_settings
from fastapi.responses import JSONResponse
from app.core.exceptions import AppException

settings=get_settings()
app = FastAPI(
    title=settings.app_name,
    description="Backend API for TeamFlow",
    version="1.0.0"
)
@app.exception_handler(AppException) #--> central registration.
async def app_exception_handler(request:Request,exc: AppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success":False,
            "error":{
                "message":exc.message
            }
        }
    )



app.include_router(
    api_router,
    prefix=f"/api/{settings.api_version}"
)
