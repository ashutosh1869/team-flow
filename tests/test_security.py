
from datetime import timedelta

import jwt
import pytest

from app.core.security import (
    create_access_token,
    decode_access_token
)


def test_access_token_contains_user_identity():

    token = create_access_token(subject=42)

    payload = decode_access_token(token)

    assert payload["sub"] == "42"
    assert payload["token_type"] == "access"


def test_expired_token_is_rejected():

    token = create_access_token(
        subject=42,
        expires_delta=timedelta(seconds=-1)
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_modified_token_is_rejected():

    token = create_access_token(subject=42)

    parts = token.split(".")
    parts[2] = ("a" if parts[2][0] != "a" else "b") + parts[2][1:]
    modified_token = ".".join(parts)

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(modified_token)
