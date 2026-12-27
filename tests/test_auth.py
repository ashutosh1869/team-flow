
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.db.session import SessionLocal
from app.db.models import User
from app.core.security import verify_password
from app.core.security import decode_access_token
from datetime import timedelta

from app.core.security import create_access_token

client = TestClient(app)


def create_test_user_and_login():
    email = f"{uuid4().hex}@example.com"
    password = "StrongPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Refresh Test User",
            "email": email,
            "password": password
        }
    )

    assert register_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password
        }
    )

    assert login_response.status_code == 200

    data = login_response.json()

    assert "access_token" in data
    assert "refresh_token" in data

    return data


def refresh_token(token):
    return client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": token}
    )

def test_user_registration():

    email = f"{uuid4().hex}@example.com"
    password = "StrongPassword123!"

    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": email,
            "password": password
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["full_name"] == "Test User"
    assert data["email"] == email
    assert data["is_active"] is True

    # Password must not be exposed
    assert "password" not in data
    assert "hashed_password" not in data

    # Verify actual database persistence
    with SessionLocal() as db:

        user = db.scalar(
            select(User).where(User.email == email)
        )

        assert user is not None
        assert user.hashed_password != password

        assert verify_password(
            password,
            user.hashed_password
        )

        user_id = user.id

    # Duplicate registration must fail
    duplicate_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Another User",
            "email": email,
            "password": password
        }
    )

    assert duplicate_response.status_code == 409

    # Clean up test record
    with SessionLocal() as db:
        user = db.get(User, user_id)

        if user:
            db.delete(user)
            db.commit()


def test_registration_rejects_short_password():

    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test User",
            "email": "shortpass@example.com",
            "password": "123"
        }
    )

    assert response.status_code == 422

#login and authentication tests

def test_user_can_login_after_registration():

    email = f"{uuid4().hex}@example.com"
    password = "StrongPassword123!"

    registration_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Login Test User",
            "email": email,
            "password": password
        }
    )

    assert registration_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password
        }
    )

    assert login_response.status_code == 200

    data = login_response.json()

    assert data["token_type"] == "bearer"
    assert "access_token" in data

    payload = decode_access_token(data["access_token"])

    assert payload["sub"] == str(
        registration_response.json()["id"]
    )


def test_login_fails_with_wrong_password():

    email = f"{uuid4().hex}@example.com"
    password = "StrongPassword123!"

    registration_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Wrong Password User",
            "email": email,
            "password": password
        }
    )

    assert registration_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": "WrongPassword123!"
        }
    )

    assert login_response.status_code == 401


def test_login_fails_for_unknown_email():

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": f"{uuid4().hex}@example.com",
            "password": "StrongPassword123!"
        }
    )

    assert login_response.status_code == 401

# getting user tests


from uuid import uuid4


def test_authenticated_user_can_view_profile():

    email = f"{uuid4().hex}@example.com"
    password = "StrongPassword123!"

    # Register user.
    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Profile Test User",
            "email": email,
            "password": password
        }
    )

    assert register_response.status_code == 201

    user_id = register_response.json()["id"]

    # Log in.
    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password
        }
    )

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    # Access protected endpoint.
    profile_response = client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": f"Bearer {token}"
        }
    )

    assert profile_response.status_code == 200

    profile = profile_response.json()

    assert profile["id"] == user_id
    assert profile["email"] == email
    assert profile["full_name"] == "Profile Test User"

    # Sensitive information must never be returned.
    assert "password" not in profile
    assert "hashed_password" not in profile


def test_profile_requires_authentication():

    response = client.get("/api/v1/users/me")

    assert response.status_code == 401

def test_profile_rejects_invalid_token():

    response = client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": "Bearer invalid.token.value"
        }
    )

    assert response.status_code == 401

def test_profile_rejects_expired_token():

    expired_token = create_access_token(
        subject=1,
        expires_delta=timedelta(seconds=-1)
    )

    response = client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": f"Bearer {expired_token}"
        }
    )

    assert response.status_code == 401


#refresh tokens test 
def test_user_can_refresh_tokens():

    login_data = create_test_user_and_login()

    old_refresh_token = login_data["refresh_token"]

    response = refresh_token(old_refresh_token)

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert "refresh_token" in data

    assert data["refresh_token"] != old_refresh_token
    assert data["token_type"] == "bearer"

#old refresh token can not be reused.

def test_old_refresh_token_cannot_be_reused():

    login_data = create_test_user_and_login()

    old_refresh_token = login_data["refresh_token"]

    first_response = refresh_token(old_refresh_token)

    assert first_response.status_code == 200

    second_response = refresh_token(old_refresh_token)

    assert second_response.status_code == 401

#Invalid refresh token rejected
def test_invalid_refresh_token_is_rejected():

    response = refresh_token("invalid-random-refresh-token")

    assert response.status_code == 401

#Access token cannot be used as a refresh token

def test_access_token_cannot_be_used_as_refresh_token():

    login_data = create_test_user_and_login()

    access_token = login_data["access_token"]

    response = refresh_token(access_token)

    assert response.status_code == 401


#logout

def test_user_can_logout():

    login_data = create_test_user_and_login()

    response = client.post(
        "/api/v1/auth/logout",
        json={
            "refresh_token": login_data["refresh_token"]
        }
    )

    assert response.status_code == 204

# refresh token can not be used after logout

def test_refresh_token_fails_after_logout():

    login_data = create_test_user_and_login()

    old_refresh_token = login_data["refresh_token"]

    logout_response = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": old_refresh_token}
    )

    assert logout_response.status_code == 204

    refresh_response = refresh_token(old_refresh_token)

    assert refresh_response.status_code == 401


#reusing an old token revokes the entire token family

def test_refresh_token_reuse_revokes_token_family():

    login_data = create_test_user_and_login()

    old_refresh_token = login_data["refresh_token"]

    # First refresh: R1 becomes R2.
    first_response = refresh_token(old_refresh_token)

    assert first_response.status_code == 200

    new_refresh_token = first_response.json()["refresh_token"]

    # Replay the already-used R1.
    replay_response = refresh_token(old_refresh_token)

    assert replay_response.status_code == 401

    # R2 should also fail because the family was revoked.
    family_response = refresh_token(new_refresh_token)

    assert family_response.status_code == 401