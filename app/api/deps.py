from app.core.config import get_settings
from collections.abc import Generator

from sqlalchemy.orm import Session

from app.db.session import SessionLocal


def get_app_info():
    settings=get_settings()

    return{
        "app_name": settings.app_name,
        "environment": settings.environment,
        "api_version": settings.api_version
    }

def get_db()-> Generator[Session,None,None]:
    db=SessionLocal()
    try:
        yield db
    finally:
        db.close()