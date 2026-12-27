from fastapi import APIRouter

from app.api.v1 import health, demo,auth,users


api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(demo.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)