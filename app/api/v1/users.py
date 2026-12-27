
from fastapi import APIRouter, Depends,Response,status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.db.models import User
from app.schemas.auth import UserResponse,UserProfileUpdate,ChangePasswordRequest
from app.services.auth import update_user_profile,change_user_password
from app.api.deps import get_current_user, get_db

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


@router.get(
    "/me",
    response_model=UserResponse
)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user


@router.patch(
    "/me",
    response_model=UserResponse
)
def update_my_profile(
    profile_data: UserProfileUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return update_user_profile(
        db=db,
        user=current_user,
        profile_data=profile_data
    )


@router.post(
    "/me/change-password",
    status_code=status.HTTP_204_NO_CONTENT
)
def change_my_password(
    password_data: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    change_user_password(
        db=db,
        user=current_user,
        password_data=password_data
    )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )

