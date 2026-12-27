import hashlib
import secrets
import uuid

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import RefreshToken, User


def get_current_time():
    return datetime.now(timezone.utc)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(64)


def issue_refresh_token(
    db: Session,
    user_id: int,
    family_id: uuid.UUID | None = None
) -> str:
    settings = get_settings()

    raw_token = generate_refresh_token()

    token_record = RefreshToken(
        user_id=user_id,
        token_hash=hash_refresh_token(raw_token),
        family_id=family_id or uuid.uuid4(),
        expires_at=get_current_time() + timedelta(
            days=settings.refresh_token_expire_days
        )
    )

    db.add(token_record)
    db.commit()

    return raw_token


def rotate_refresh_token(db: Session, raw_token: str):
    token_hash = hash_refresh_token(raw_token)
    now = get_current_time()

    token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )

    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )

    # A previously consumed token has been reused.
    # Revoke every token belonging to this login session.
    if token.used_at is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == token.family_id)
            .values(revoked_at=now)
        )
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Please log in again."
        )

    if token.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked"
        )

    if token.expires_at <= now:
        token.revoked_at = now
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired"
        )

    user = db.get(User, token.user_id)

    if user is None or not user.is_active:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == token.family_id)
            .values(revoked_at=now)
        )
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable"
        )

    # Consume the old token.
    token.used_at = now
    token.revoked_at = now

    # Issue a replacement in the same family.
    new_raw_token = generate_refresh_token()

    replacement = RefreshToken(
        user_id=token.user_id,
        token_hash=hash_refresh_token(new_raw_token),
        family_id=token.family_id,
        expires_at=now + timedelta(
            days=get_settings().refresh_token_expire_days
        )
    )

    db.add(replacement)
    db.commit()

    return new_raw_token, token.user_id


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    token_hash = hash_refresh_token(raw_token)
    now = get_current_time()

    token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )

    # Logout is idempotent: an unknown/already revoked token
    # does not need to produce a different result.
    if token is None:
        return

    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == token.family_id)
        .values(revoked_at=now)
    )

    db.commit()