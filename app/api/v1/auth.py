
from fastapi import APIRouter, Depends, status,Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.auth import UserRegister, UserResponse ,UserLogin,TokenResponse
from app.services.auth import register_user,authenticate_user
from app.services.refresh_tokens import issue_refresh_token
from app.schemas.auth import RefreshRequest
from app.services.refresh_tokens import rotate_refresh_token
from app.core.security import create_access_token
from app.services.refresh_tokens import revoke_refresh_token

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register(
    user_data: UserRegister,
    db: Session = Depends(get_db)
):
    new_user = register_user(
        db=db,
        user_data=user_data
    )

    return new_user

@router.post("/login", response_model=TokenResponse)
def login(
    payload: UserLogin,
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, payload)

    access_token = create_access_token(
        subject=user.id
    )

    refresh_token = issue_refresh_token(
        db=db,
        user_id=user.id
    )

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token
    )

@router.post("/refresh", response_model=TokenResponse)
def refresh_access_token(
    payload: RefreshRequest,
    db: Session = Depends(get_db)
):
    new_refresh_token, user_id = rotate_refresh_token(
        db=db,
        raw_token=payload.refresh_token
    )

    new_access_token = create_access_token(
        subject=user_id
    )

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    payload: RefreshRequest,
    db: Session = Depends(get_db)
):
    revoke_refresh_token(
        db=db,
        raw_token=payload.refresh_token
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
