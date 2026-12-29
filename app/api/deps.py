from app.core.config import get_settings
from collections.abc import Generator
from fastapi import Query
from app.db.session import SessionLocal
from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
from sqlalchemy import select
from sqlalchemy.orm import Session

import jwt

from app.db.models import User
from app.core.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)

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

def get_current_user(
        credentials:HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        db: Session=Depends(get_db)
        ) -> User:

        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication credentials are required",
                headers={"WWW-Authenticate": "Bearer"}
            )
        token = credentials.credentials

        # 2. Verify token signature, expiry and claims.
        try:
            payload = decode_access_token(token)
            user_id = int(payload["sub"])

        except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication token",
                headers={"WWW-Authenticate": "Bearer"}
            )
            # 3. Retrieve the user from the database.
        user = db.scalar(
            select(User).where(User.id == user_id)
        )

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User associated with token no longer exists",
                headers={"WWW-Authenticate": "Bearer"}
            )

        # 4. Prevent inactive accounts from accessing protected APIs.
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is inactive"
            )

        return user




class PaginationParams:
    def __init__(
        self,
        page: int = Query(default=1, ge=1),
        limit: int = Query(default=20, ge=1, le=100),
    ):
        self.page = page
        self.limit = limit