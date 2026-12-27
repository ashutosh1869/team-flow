
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.db.models import User
from app.schemas.auth import (UserRegister,UserLogin,UserProfileUpdate,
                              ChangePasswordRequest)
from app.core.security import (
    verify_password,
    create_access_token,
    hash_password
)
from app.core.exceptions import AppException



def register_user(
    db: Session,
    user_data: UserRegister
) -> User:

    # 1. Check if email already exists
    existing_user = db.scalar(
        select(User).where(
            User.email == user_data.email
        )
    )

    if existing_user:
        raise AppException(
            message="Email is already registered",
            status_code=409
        )

    # 2. Hash the password
    hashed_password = hash_password(
        user_data.password
    )

    # 3. Create user object
    new_user = User(
        full_name=user_data.full_name,
        email=user_data.email,
        hashed_password=hashed_password
    )

    # 4. Persist user in database
    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)

    except IntegrityError:
        db.rollback()

        raise AppException(
            message="Email is already registered",
            status_code=409
        )

    return new_user


def authenticate_user(
    db: Session,
    payload:UserLogin
) -> str:
    email=payload.email
    password= payload.password
    user = db.scalar(
        select(User).where(User.email == email)
    )

    if user is None:
        raise AppException(
            message="Invalid email or password",
            status_code=401
        )

    if not verify_password(
        password,
        user.hashed_password
    ):
        raise AppException(
            message="Invalid email or password",
            status_code=401
        )

    if not user.is_active:
        raise AppException(
            message="Account is inactive",
            status_code=403
        )

    access_token = create_access_token(
        subject=user.id
    )

    return user

def update_user_profile(
    db: Session,
    user: User,
    profile_data: UserProfileUpdate
) -> User:

    update_data = profile_data.model_dump(
        exclude_unset=True
    )

    if not update_data:
        raise AppException(
            message="No profile fields provided",
            status_code=400
        )

    for field, value in update_data.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)

    return user

def change_user_password(
    db: Session,
    user: User,
    password_data: ChangePasswordRequest
) -> None:

    # 1. Verify current password
    if not verify_password(
        password_data.current_password,
        user.hashed_password
    ):
        raise AppException(
            message="Current password is incorrect",
            status_code=400
        )

    # 2. Prevent reusing the same password
    if verify_password(
        password_data.new_password,
        user.hashed_password
    ):
        raise AppException(
            message="New password must be different",
            status_code=400
        )

    # 3. Hash the new password
    new_hashed_password = hash_password(
        password_data.new_password
    )

    # 4. Update database record
    user.hashed_password = new_hashed_password

    db.commit()

        



