
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from pwdlib import PasswordHash
from app.core.config import get_settings


password_hash = PasswordHash.recommended()

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    hashed_password = password_hash.hash(password)
    return hashed_password


def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    return password_hash.verify(
        plain_password,
        hashed_password
    )


def create_access_token(
    subject: int | str,
    expires_delta: timedelta | None = None
) -> str:

    settings = get_settings()

    now = datetime.now(timezone.utc)

    if expires_delta is None:
        expires_delta = timedelta(
            minutes=settings.access_token_expire_minutes
        )

    expire = now + expires_delta

    payload = {
        "sub": str(subject),
        "iat": now,
        "exp": expire,
        "token_type": "access"
    }

    encoded_token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=ALGORITHM
    )

    return encoded_token


def decode_access_token(token: str) -> dict[str, Any]:

    settings = get_settings()

    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[ALGORITHM],
        options={
            "require": ["sub", "iat", "exp", "token_type"]
        }
    )

    if payload.get("token_type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")

    return payload
