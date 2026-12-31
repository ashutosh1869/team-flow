
from urllib import response
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.db.session import SessionLocal
from app.db.models import User, Team, TeamMembership
from app.db.models.project import Project


client = TestClient(app)


# -------------------------
# Helper functions
# -------------------------

def create_test_user_and_login():
    email = f"{uuid4().hex}@example.com"
    password = "StrongPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Project Test User",
            "email": email,
            "password": password,
        },
    )

    assert register_response.status_code == 201

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    return email, token


def create_test_team(token):
    response = client.post(
        "/api/v1/teams",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Project Test Team"},
    )

    assert response.status_code == 201

    return response.json()["id"]


def add_test_member(owner_token, team_id, member_email, role):
    response = client.post(
        f"/api/v1/teams/{team_id}/members",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"email": member_email},
    )

    assert response.status_code == 201

    if role != "MEMBER":
        with SessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == member_email)
            )

            membership = db.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == user.id,
                    TeamMembership.team_id == team_id,
                )
            )

            membership.role = role
            db.commit()


def cleanup_test_data(emails, team_ids):
    with SessionLocal() as db:
        # Delete teams first. Their projects are team-owned.
        for team_id in team_ids:
            team = db.get(Team, team_id)

            if team:
                db.delete(team)

        db.commit()

        # Then delete users.
        for email in emails:
            user = db.scalar(
                select(User).where(User.email == email)
            )

            if user:
                db.delete(user)

        db.commit()


def create_project_request(token, team_id, payload=None):
    if payload is None:
        payload = {
            "name": "Website Redesign",
            "description": "Redesign the company website",
            "start_date": "2027-01-01",
            "due_date": "2027-02-15",
        }

    return client.post(
        f"/api/v1/teams/{team_id}/projects",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )


# -------------------------
# Project creation tests
# -------------------------

def test_owner_can_create_project():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = create_project_request(token, team_id)

        assert response.status_code == 201

        data = response.json()

        assert data["name"] == "Website Redesign"
        assert data["description"] == "Redesign the company website"
        assert data["team_id"] == team_id
        assert data["status"] == "ACTIVE"
        assert data["start_date"] == "2027-01-01"
        assert data["due_date"] == "2027-02-15"
        assert "created_by_id" in data
        assert "created_at" in data
        assert "updated_at" in data

        # Verify persistence in PostgreSQL.
        with SessionLocal() as db:
            project = db.get(Project, data["id"])
            user = db.scalar(
                select(User).where(User.email == email)
            )

            assert project is not None
            assert project.name == "Website Redesign"
            assert project.team_id == team_id
            assert project.created_by_id == user.id

    finally:
        cleanup_test_data([email], [team_id])


def test_admin_can_create_project():
    owner_email, owner_token = create_test_user_and_login()
    admin_email, admin_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        add_test_member(
            owner_token, team_id, admin_email, "ADMIN"
        )

        response = create_project_request(admin_token, team_id)

        assert response.status_code == 201
        assert response.json()["team_id"] == team_id

    finally:
        cleanup_test_data(
            [owner_email, admin_email],
            [team_id],
        )


def test_member_cannot_create_project():
    owner_email, owner_token = create_test_user_and_login()
    member_email, member_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        add_test_member(
            owner_token, team_id, member_email, "MEMBER"
        )

        response = create_project_request(member_token, team_id)

        assert response.status_code == 403

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_non_member_cannot_create_project():
    owner_email, owner_token = create_test_user_and_login()
    outsider_email, outsider_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        response = create_project_request(outsider_token, team_id)

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id],
        )


def test_project_creation_requires_authentication():
    response = client.post(
        "/api/v1/teams/1/projects",
        json={
            "name": "Website Redesign",
            "start_date": "2027-01-01",
            "due_date": "2027-02-15",
        },
    )

    assert response.status_code == 401


# -------------------------
# Project input validation
# -------------------------

def test_project_creation_rejects_invalid_name():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = create_project_request(
            token,
            team_id,
            {
                "name": "",
                "description": "Invalid project",
                "start_date": "2027-01-01",
                "due_date": "2027-02-15",
            },
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])


def test_project_creation_rejects_invalid_start_date():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = create_project_request(
            token,
            team_id,
            {
                "name": "Website Redesign",
                "start_date": "not-a-date",
                "due_date": "2027-02-15",
            },
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])


def test_project_due_date_cannot_be_before_start_date():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = create_project_request(
            token,
            team_id,
            {
                "name": "Website Redesign",
                "start_date": "2027-02-15",
                "due_date": "2027-01-01",
            },
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])



#project listing tests


# ============================================================
# PHASE 7 - CHAPTER 4: PROJECT LISTING, FILTERING AND SEARCH
# ============================================================


def test_owner_can_list_team_projects():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        create_project_request(token, team_id)
        create_project_request(token, team_id)

        response = client.get(
            f"/api/v1/teams/{team_id}/projects",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        data = response.json()

        assert len(data["items"]) == 2
        assert data["total"] == 2
        assert data["page"] == 1
        assert data["limit"] == 20
        assert data["total_pages"] == 1
        assert all(
            project["team_id"] == team_id
            for project in data["items"]
        )

    finally:
        cleanup_test_data([email], [team_id])


def test_admin_can_list_team_projects():
    owner_email, owner_token = create_test_user_and_login()
    admin_email, admin_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        add_test_member(owner_token, team_id, admin_email, "ADMIN")
        create_project_request(owner_token, team_id)

        response = client.get(
            f"/api/v1/teams/{team_id}/projects",
            headers={"Authorization": f"Bearer {admin_token}"}
        )

        assert response.status_code == 200
        assert len(response.json()["items"]) == 1

    finally:
        cleanup_test_data(
            [owner_email, admin_email],
            [team_id]
        )


def test_member_can_list_team_projects():
    owner_email, owner_token = create_test_user_and_login()
    member_email, member_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        add_test_member(owner_token, team_id, member_email, "MEMBER")
        create_project_request(owner_token, team_id)

        response = client.get(
            f"/api/v1/teams/{team_id}/projects",
            headers={"Authorization": f"Bearer {member_token}"}
        )

        assert response.status_code == 200
        assert len(response.json()["items"]) == 1

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )


def test_team_with_no_projects_returns_empty_paginated_response():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/projects",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        assert response.json() == {
            "items": [],
            "total": 0,
            "page": 1,
            "limit": 20,
            "total_pages": 0
        }

    finally:
        cleanup_test_data([email], [team_id])


def test_non_member_cannot_list_team_projects():
    owner_email, owner_token = create_test_user_and_login()
    outsider_email, outsider_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/projects",
            headers={"Authorization": f"Bearer {outsider_token}"}
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id]
        )


def test_listing_projects_requires_authentication():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/projects"
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([email], [team_id])


def test_project_list_only_contains_projects_from_requested_team():
    email, token = create_test_user_and_login()
    first_team_id = create_test_team(token)
    second_team_id = create_test_team(token)

    try:
        create_project_request(token, first_team_id)
        create_project_request(token, second_team_id)

        response = client.get(
            f"/api/v1/teams/{first_team_id}/projects",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["team_id"] == first_team_id

    finally:
        cleanup_test_data(
            [email],
            [first_team_id, second_team_id]
        )


# ============================================================
# PAGINATION TESTS
# ============================================================


def test_project_listing_supports_pagination():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        for index in range(3):
            create_project_request(
                token,
                team_id,
                {
                    "name": f"Project {index}",
                    "description": f"Description {index}",
                    "start_date": "2027-01-01",
                    "due_date": "2027-02-15"
                }
            )

        first_response = client.get(
            f"/api/v1/teams/{team_id}/projects?page=1&limit=2",
            headers={"Authorization": f"Bearer {token}"}
        )

        second_response = client.get(
            f"/api/v1/teams/{team_id}/projects?page=2&limit=2",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert first_response.status_code == 200
        assert second_response.status_code == 200

        first_data = first_response.json()
        second_data = second_response.json()

        assert len(first_data["items"]) == 2
        assert len(second_data["items"]) == 1

        assert first_data["total"] == 3
        assert first_data["total_pages"] == 2
        assert first_data["page"] == 1

        assert second_data["page"] == 2
        assert second_data["total"] == 3

        first_ids = {
            project["id"] for project in first_data["items"]
        }
        second_ids = {
            project["id"] for project in second_data["items"]
        }

        assert first_ids.isdisjoint(second_ids)

    finally:
        cleanup_test_data([email], [team_id])


def test_project_listing_rejects_invalid_pagination():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        invalid_urls = [
            f"/api/v1/teams/{team_id}/projects?page=0",
            f"/api/v1/teams/{team_id}/projects?limit=0",
            f"/api/v1/teams/{team_id}/projects?limit=101"
        ]

        for url in invalid_urls:
            response = client.get(
                url,
                headers={"Authorization": f"Bearer {token}"}
            )

            assert response.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])


# ============================================================
# PROJECT STATUS FILTER TESTS
# ============================================================


def test_project_listing_can_filter_by_status():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        active_project_id = create_project_and_get_id(token, team_id)
        archived_project_id = create_project_and_get_id(token, team_id)

        archive_response = archive_project_request(
            token, team_id, archived_project_id
        )
        assert archive_response.status_code == 200

        response = client.get(
            f"/api/v1/teams/{team_id}/projects?status=ACTIVE",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["id"] == active_project_id
        assert data["items"][0]["status"] == "ACTIVE"

    finally:
        cleanup_test_data([email], [team_id])


def test_project_listing_can_filter_archived_projects():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        project_id = create_project_and_get_id(token, team_id)

        archive_response = archive_project_request(
            token, team_id, project_id
        )
        assert archive_response.status_code == 200

        response = client.get(
            f"/api/v1/teams/{team_id}/projects?status=ARCHIVED",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["id"] == project_id
        assert data["items"][0]["status"] == "ARCHIVED"

    finally:
        cleanup_test_data([email], [team_id])


def test_project_listing_rejects_invalid_status_filter():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/projects?status=COMPLETED",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])


# ============================================================
# PROJECT SEARCH TESTS
# ============================================================


def test_project_search_matches_project_name():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        create_project_request(
            token,
            team_id,
            {
                "name": "Website Redesign",
                "description": "Company website work",
                "start_date": "2027-01-01",
                "due_date": "2027-02-15"
            }
        )

        create_project_request(
            token,
            team_id,
            {
                "name": "Mobile Application",
                "description": "Android development",
                "start_date": "2027-01-01",
                "due_date": "2027-02-15"
            }
        )

        response = client.get(
            f"/api/v1/teams/{team_id}/projects?search=website",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["name"] == "Website Redesign"

    finally:
        cleanup_test_data([email], [team_id])


def test_project_search_matches_description():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        create_project_request(
            token,
            team_id,
            {
                "name": "Project Alpha",
                "description": "Build an internal dashboard",
                "start_date": "2027-01-01",
                "due_date": "2027-02-15"
            }
        )

        create_project_request(
            token,
            team_id,
            {
                "name": "Project Beta",
                "description": "Improve mobile experience",
                "start_date": "2027-01-01",
                "due_date": "2027-02-15"
            }
        )

        response = client.get(
            f"/api/v1/teams/{team_id}/projects?search=dashboard",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["name"] == "Project Alpha"

    finally:
        cleanup_test_data([email], [team_id])


def test_project_search_is_case_insensitive():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        create_project_request(
            token,
            team_id,
            {
                "name": "Website Redesign",
                "description": "Company website work",
                "start_date": "2027-01-01",
                "due_date": "2027-02-15"
            }
        )

        response = client.get(
            f"/api/v1/teams/{team_id}/projects?search=WEBSITE",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200
        assert response.json()["total"] == 1

    finally:
        cleanup_test_data([email], [team_id])


# ============================================================
# PROJECT DUE-DATE FILTER TESTS
# ============================================================


def test_project_listing_can_filter_by_due_date_range():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        create_project_request(
            token,
            team_id,
            {
                "name": "January Project",
                "description": "January work",
                "start_date": "2027-01-01",
                "due_date": "2027-01-20"
            }
        )

        create_project_request(
            token,
            team_id,
            {
                "name": "February Project",
                "description": "February work",
                "start_date": "2027-01-01",
                "due_date": "2027-02-15"
            }
        )

        response = client.get(
            f"/api/v1/teams/{team_id}/projects"
            "?due_date_from=2027-02-01&due_date_to=2027-02-28",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 200

        data = response.json()
        print("STATUS:", response.status_code)
        print("RESPONSE:", response.text)
        assert data["total"] == 1
        assert data["items"][0]["name"] == "February Project"

    finally:
        cleanup_test_data([email], [team_id])


def test_project_listing_rejects_invalid_due_date_range():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/projects"
            "?due_date_from=2027-02-15&due_date_to=2027-01-01",
            headers={"Authorization": f"Bearer {token}"}
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])

#
# ============================================================
# PHASE 5 - CHAPTER 3: PROJECT UPDATE AND ARCHIVING TESTS
# ============================================================


# -------------------------
# Additional request helpers
# -------------------------

def update_project_request(token, team_id, project_id, payload):
    return client.patch(
        f"/api/v1/teams/{team_id}/projects/{project_id}",
        json=payload,
        headers={"Authorization": f"Bearer {token}"}
    )


def archive_project_request(token, team_id, project_id):
    return client.post(
        f"/api/v1/teams/{team_id}/projects/{project_id}/archive",
        headers={"Authorization": f"Bearer {token}"}
    )


def create_project_and_get_id(token, team_id):
    response = create_project_request(token, team_id)
    assert response.status_code == 201
    return response.json()["id"]


# ============================================================
# PROJECT UPDATE TESTS
# ============================================================


def test_owner_can_update_project():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            owner_token,
            team_id,
            project_id,
            {"name": "Updated Website Redesign"}
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Updated Website Redesign"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_admin_can_update_project():
    owner_email, owner_token = create_test_user_and_login()
    admin_email, admin_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        add_test_member(owner_token, team_id, admin_email, "ADMIN")

        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            admin_token,
            team_id,
            project_id,
            {"name": "Admin Updated Project"}
        )

        assert response.status_code == 200
        assert response.json()["name"] == "Admin Updated Project"

    finally:
        cleanup_test_data(
            [owner_email, admin_email],
            [team_id]
        )


def test_member_cannot_update_project():
    owner_email, owner_token = create_test_user_and_login()
    member_email, member_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        add_test_member(owner_token, team_id, member_email, "MEMBER")

        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            member_token,
            team_id,
            project_id,
            {"name": "Unauthorized Update"}
        )

        assert response.status_code == 403

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )


def test_non_member_cannot_update_project():
    owner_email, owner_token = create_test_user_and_login()
    outsider_email, outsider_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            outsider_token,
            team_id,
            project_id,
            {"name": "Unauthorized Update"}
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id]
        )


def test_update_project_preserves_unsent_fields():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            owner_token,
            team_id,
            project_id,
            {"name": "Only Name Changed"}
        )

        assert response.status_code == 200

        data = response.json()

        assert data["name"] == "Only Name Changed"
        assert data["description"] == "Redesign the company website"
        assert data["start_date"] == "2027-01-01"
        assert data["due_date"] == "2027-02-15"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_update_project_can_clear_description():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            owner_token,
            team_id,
            project_id,
            {"description": None}
        )

        assert response.status_code == 200
        assert response.json()["description"] is None

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_update_project_rejects_empty_payload():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            owner_token,
            team_id,
            project_id,
            {}
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_update_project_rejects_null_name():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            owner_token,
            team_id,
            project_id,
            {"name": None}
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_update_project_rejects_invalid_date_range():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = update_project_request(
            owner_token,
            team_id,
            project_id,
            {"due_date": "2026-12-31"}
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_update_project_cannot_access_project_from_another_team():
    owner1_email, owner1_token = create_test_user_and_login()
    owner2_email, owner2_token = create_test_user_and_login()

    team1_id = create_test_team(owner1_token)
    team2_id = create_test_team(owner2_token)

    try:
        project2_id = create_project_and_get_id(owner2_token, team2_id)

        response = update_project_request(
            owner1_token,
            team1_id,
            project2_id,
            {"name": "Cross Team Update"}
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner1_email, owner2_email],
            [team1_id, team2_id]
        )


def test_update_project_requires_authentication():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = client.patch(
            f"/api/v1/teams/{team_id}/projects/{project_id}",
            json={"name": "Unauthenticated Update"}
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([owner_email], [team_id])


# ============================================================
# PROJECT ARCHIVING TESTS
# ============================================================


def test_owner_can_archive_project():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = archive_project_request(
            owner_token,
            team_id,
            project_id
        )

        assert response.status_code == 200
        assert response.json()["status"] == "ARCHIVED"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_admin_can_archive_project():
    owner_email, owner_token = create_test_user_and_login()
    admin_email, admin_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        add_test_member(owner_token, team_id, admin_email, "ADMIN")

        project_id = create_project_and_get_id(owner_token, team_id)

        response = archive_project_request(
            admin_token,
            team_id,
            project_id
        )

        assert response.status_code == 200
        assert response.json()["status"] == "ARCHIVED"

    finally:
        cleanup_test_data(
            [owner_email, admin_email],
            [team_id]
        )


def test_member_cannot_archive_project():
    owner_email, owner_token = create_test_user_and_login()
    member_email, member_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        add_test_member(owner_token, team_id, member_email, "MEMBER")

        project_id = create_project_and_get_id(owner_token, team_id)

        response = archive_project_request(
            member_token,
            team_id,
            project_id
        )

        assert response.status_code == 403

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )


def test_non_member_cannot_archive_project():
    owner_email, owner_token = create_test_user_and_login()
    outsider_email, outsider_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = archive_project_request(
            outsider_token,
            team_id,
            project_id
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id]
        )


def test_archiving_project_is_idempotent():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        first_response = archive_project_request(
            owner_token,
            team_id,
            project_id
        )

        second_response = archive_project_request(
            owner_token,
            team_id,
            project_id
        )

        assert first_response.status_code == 200
        assert second_response.status_code == 200
        assert second_response.json()["status"] == "ARCHIVED"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_archived_project_cannot_be_updated():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        archive_response = archive_project_request(
            owner_token,
            team_id,
            project_id
        )

        assert archive_response.status_code == 200

        update_response = update_project_request(
            owner_token,
            team_id,
            project_id,
            {"name": "Should Not Update"}
        )

        assert update_response.status_code == 409

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_archiving_project_does_not_delete_it():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        archive_response = archive_project_request(
            owner_token,
            team_id,
            project_id
        )

        assert archive_response.status_code == 200

        retrieve_response = client.get(
            f"/api/v1/teams/{team_id}/projects/{project_id}",
            headers={"Authorization": f"Bearer {owner_token}"}
        )

        assert retrieve_response.status_code == 200
        assert retrieve_response.json()["id"] == project_id
        assert retrieve_response.json()["status"] == "ARCHIVED"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_archive_project_requires_authentication():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_and_get_id(owner_token, team_id)

        response = client.post(
            f"/api/v1/teams/{team_id}/projects/{project_id}/archive"
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([owner_email], [team_id])


