from uuid import uuid4
import pytest
from sqlalchemy import select
from datetime import date, datetime
from app.db.models import Task,User
from app.db.session import SessionLocal

# Reuse the authentication, team, membership, project, and cleanup helpers
# already established in tests/test_projects.py.
from tests.test_projects import (
    add_test_member,
    cleanup_test_data,
    client,
    create_project_request,
    create_test_team,
    create_test_user_and_login,
)


TASK_PAYLOAD = {
    "title": "Build authentication screen",
    "description": "Implement login and registration UI",
    "status": "TODO",
    "priority": "HIGH",
    "due_date": "2027-02-10",
}


def create_project_for_test(owner_token: str, team_id: int) -> int:
    response = create_project_request(owner_token, team_id)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_task_request(
    token: str,
    project_id: int,
    payload: dict | None = None,
):
    return client.post(
        f"/api/v1/projects/{project_id}/tasks",
        headers={"Authorization": f"Bearer {token}"},
        json=TASK_PAYLOAD if payload is None else payload,
    )

def update_task_request(
    token: str,
    project_id: int,
    task_id: int,
    payload: dict,
):
    serialized_payload = {
        key: value.isoformat()
        if isinstance(value, (date, datetime))
        else value
        for key, value in payload.items()
    }

    return client.patch(
        f"/api/v1/projects/{project_id}/tasks/{task_id}",
        headers={"Authorization": f"Bearer {token}"},
        json=serialized_payload,
    )

def setup_project():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)
    project_id = create_project_for_test(owner_token, team_id)

    return owner_email, owner_token, team_id, project_id


def test_owner_can_create_task():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = create_task_request(owner_token, project_id)

        assert response.status_code == 201, response.text
        data = response.json()

        assert data["title"] == TASK_PAYLOAD["title"]
        assert data["description"] == TASK_PAYLOAD["description"]
        assert data["status"] == "TODO"
        assert data["priority"] == "HIGH"
        assert data["due_date"] == "2027-02-10"
        assert data["project_id"] == project_id
        assert data["assignee_id"] is None
        assert data["id"] is not None
    finally:
        cleanup_test_data([owner_email], [team_id])


def test_admin_can_create_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    admin_email, admin_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, admin_email, role="ADMIN")

        response = create_task_request(admin_token, project_id)

        assert response.status_code == 201, response.text
        assert response.json()["project_id"] == project_id
    finally:
        cleanup_test_data([owner_email, admin_email], [team_id])


def test_member_can_create_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")

        response = create_task_request(member_token, project_id)

        assert response.status_code == 201, response.text
        assert response.json()["project_id"] == project_id
    finally:
        cleanup_test_data([owner_email, member_email], [team_id])


def test_non_member_cannot_create_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        response = create_task_request(outsider_token, project_id)

        assert response.status_code == 404
    finally:
        cleanup_test_data([owner_email, outsider_email], [team_id])


def test_task_creation_for_nonexistent_project_returns_404():
    owner_email, owner_token = create_test_user_and_login()

    try:
        response = create_task_request(owner_token, 999999999)

        assert response.status_code == 404
    finally:
        cleanup_test_data([owner_email], [])


def test_cannot_create_task_in_archived_project():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        archive_response = client.post(
            f"/api/v1/teams/{team_id}/projects/{project_id}/archive",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert archive_response.status_code == 200, archive_response.text

        response = create_task_request(owner_token, project_id)

        assert response.status_code == 409
    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize("invalid_status", ["IN_REVIEW", "CANCELLED", "todo", ""])
def test_invalid_task_status_returns_422(invalid_status):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        payload = {**TASK_PAYLOAD, "status": invalid_status}
        response = create_task_request(owner_token, project_id, payload)

        assert response.status_code == 422
    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize("invalid_priority", ["NORMAL", "CRITICAL", "high", ""])
def test_invalid_task_priority_returns_422(invalid_priority):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        payload = {**TASK_PAYLOAD, "priority": invalid_priority}
        response = create_task_request(owner_token, project_id, payload)

        assert response.status_code == 422
    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize("invalid_title", ["", "A"])
def test_invalid_task_title_returns_422(invalid_title):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        payload = {**TASK_PAYLOAD, "title": invalid_title}
        response = create_task_request(owner_token, project_id, payload)

        assert response.status_code == 422
    finally:
        cleanup_test_data([owner_email], [team_id])


def test_unauthenticated_user_cannot_create_task():
    # A valid project is created first so this test specifically checks auth.
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = client.post(
            f"/api/v1/projects/{project_id}/tasks",
            json=TASK_PAYLOAD,
        )

        assert response.status_code == 401
    finally:
        cleanup_test_data([owner_email], [team_id])


def test_created_task_is_persisted_in_database():
    owner_email, owner_token, team_id, project_id = setup_project()
    task_id = None

    try:
        response = create_task_request(owner_token, project_id)
        assert response.status_code == 201, response.text
        task_id = response.json()["id"]

        with SessionLocal() as db:
            saved_task = db.scalar(
                select(Task).where(Task.id == task_id)
            )

            assert saved_task is not None
            assert saved_task.title == TASK_PAYLOAD["title"]
            assert saved_task.project_id == project_id
            assert saved_task.status == "TODO"
            assert saved_task.priority == "HIGH"
    finally:
        cleanup_test_data([owner_email], [team_id])



# ============================================================
# PHASE 5 — CHAPTER 5: TASK LISTING AND RETRIEVAL
# ============================================================

# ============================================================
# TASK LISTING AND RETRIEVAL
# ============================================================


def test_owner_can_list_project_tasks():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        first_task = create_task_request(owner_token, project_id)
        second_task = create_task_request(
            owner_token,
            project_id,
            {**TASK_PAYLOAD, "title": "Build dashboard"},
        )

        assert first_task.status_code == 201
        assert second_task.status_code == 201

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["items"]) == 2
        assert data["total"] == 2
        assert data["page"] == 1
        assert data["limit"] == 20
        assert data["total_pages"] == 1
        assert all(
            task["project_id"] == project_id
            for task in data["items"]
        )

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_admin_can_list_project_tasks():
    owner_email, owner_token, team_id, project_id = setup_project()
    admin_email, admin_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, admin_email, role="ADMIN")

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks",
            headers={"Authorization": f"Bearer {admin_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["items"]) == 1
        assert data["total"] == 1

    finally:
        cleanup_test_data([owner_email, admin_email], [team_id])


def test_member_can_list_project_tasks():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks",
            headers={"Authorization": f"Bearer {member_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["items"]) == 1
        assert data["total"] == 1

    finally:
        cleanup_test_data([owner_email, member_email], [team_id])


def test_empty_project_returns_empty_task_list():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = client.get(
            f"/api/v1/projects/{project_id}/tasks",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["items"] == []
        assert data["total"] == 0
        assert data["page"] == 1
        assert data["limit"] == 20
        assert data["total_pages"] == 0

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_non_member_cannot_list_project_tasks():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        response = client.get(
            f"/api/v1/projects/{project_id}/tasks",
            headers={"Authorization": f"Bearer {outsider_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([owner_email, outsider_email], [team_id])


def test_listing_tasks_for_nonexistent_project_returns_404():
    owner_email, owner_token = create_test_user_and_login()

    try:
        response = client.get(
            "/api/v1/projects/999999999/tasks",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([owner_email], [])


def test_unauthenticated_user_cannot_list_project_tasks():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([owner_email], [team_id])




def test_owner_can_retrieve_project_task():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()
        assert data["id"] == task_id
        assert data["project_id"] == project_id
        assert data["title"] == TASK_PAYLOAD["title"]

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_member_can_retrieve_project_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}",
            headers={"Authorization": f"Bearer {member_token}"},
        )

        assert response.status_code == 200, response.text
        assert response.json()["id"] == task_id

    finally:
        cleanup_test_data([owner_email, member_email], [team_id])


def test_non_member_cannot_retrieve_project_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}",
            headers={"Authorization": f"Bearer {outsider_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([owner_email, outsider_email], [team_id])


def test_retrieving_nonexistent_task_returns_404():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/999999999",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_cannot_retrieve_task_from_another_project():
    owner_email, owner_token, team_id, first_project_id = setup_project()

    try:
        second_project_id = create_project_for_test(
            owner_token,
            team_id,
        )

        create_response = create_task_request(
            owner_token,
            second_project_id,
        )
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        # Request a task belonging to project B through project A.
        response = client.get(
            f"/api/v1/projects/{first_project_id}/tasks/{task_id}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_unauthenticated_user_cannot_retrieve_project_task():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}"
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([owner_email], [team_id])



# ============================================================
# PHASE 5 — CHAPTER 6: TASK UPDATES
# ============================================================


def test_owner_can_update_task():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"title": "Updated login screen"},
        )

        assert response.status_code == 200, response.text
        assert response.json()["title"] == "Updated login screen"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_member_can_update_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            member_token,
            project_id,
            task_id,
            {"priority": "URGENT"},
        )

        assert response.status_code == 200, response.text
        assert response.json()["priority"] == "URGENT"

    finally:
        cleanup_test_data([owner_email, member_email], [team_id])


def test_partial_update_preserves_other_fields():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"priority": "LOW"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["priority"] == "LOW"
        assert data["title"] == TASK_PAYLOAD["title"]
        assert data["description"] == TASK_PAYLOAD["description"]
        assert data["status"] == "TODO"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_can_clear_optional_task_fields():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {
                "description": None,
                "due_date": None,
            },
        )

        assert response.status_code == 200, response.text

        data = response.json()
        assert data["description"] is None
        assert data["due_date"] is None

    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize(
    "invalid_status",
    ["IN_REVIEW", "CANCELLED", "todo", ""],
)
def test_invalid_updated_status_returns_422(invalid_status):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"status": invalid_status},
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize(
    "invalid_priority",
    ["NORMAL", "CRITICAL", "high", ""],
)
def test_invalid_updated_priority_returns_422(invalid_priority):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"priority": invalid_priority},
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {"title": None},
        {"status": None},
        {"priority": None},
        {"title": ""},
        {"title": "A"},
        {},
    ],
)
def test_invalid_or_empty_task_update_returns_422(invalid_payload):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            invalid_payload,
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_non_member_cannot_update_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            outsider_token,
            project_id,
            task_id,
            {"priority": "HIGH"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([owner_email, outsider_email], [team_id])


def test_cannot_update_task_from_another_project():
    owner_email, owner_token, team_id, first_project_id = setup_project()

    try:
        second_project_id = create_project_for_test(
            owner_token,
            team_id,
        )

        create_response = create_task_request(
            owner_token,
            second_project_id,
        )
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            first_project_id,
            task_id,
            {"priority": "HIGH"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_cannot_update_task_in_archived_project():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        archive_response = client.post(
            f"/api/v1/teams/{team_id}/projects/{project_id}/archive",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert archive_response.status_code == 200

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"priority": "HIGH"},
        )

        assert response.status_code == 409

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_unauthenticated_user_cannot_update_task():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201

        task_id = create_response.json()["id"]

        response = client.patch(
            f"/api/v1/projects/{project_id}/tasks/{task_id}",
            json={"priority": "HIGH"},
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([owner_email], [team_id])


def get_user_id(email: str) -> int:
    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(User.email == email)
        )
        assert user is not None
        return user.id


# ============================================================
# PHASE 5 — CHAPTER 7: TASK ASSIGNMENT AND DUE-DATE RULES
# ============================================================


# -------------------------
# TASK ASSIGNMENT TESTS
# -------------------------


def test_owner_can_assign_task_to_team_member():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")

        member_id = get_user_id(member_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )

        assert response.status_code == 200, response.text
        assert response.json()["assignee_id"] == member_id

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_member_can_assign_task_to_another_team_member():
    owner_email, owner_token, team_id, project_id = setup_project()
    member1_email, member1_token = create_test_user_and_login()
    member2_email, member2_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member1_email, role="MEMBER")
        add_test_member(owner_token, team_id, member2_email, role="MEMBER")

        member2_id = get_user_id(member2_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            member1_token,
            project_id,
            task_id,
            {"assignee_id": member2_id},
        )

        assert response.status_code == 200, response.text
        assert response.json()["assignee_id"] == member2_id

    finally:
        cleanup_test_data(
            [owner_email, member1_email, member2_email],
            [team_id],
        )


def test_cannot_assign_task_to_user_outside_project_team():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        outsider_id = get_user_id(outsider_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": outsider_id},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id],
        )


def test_cannot_assign_task_to_nonexistent_user():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": 999999999},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_can_change_task_assignee():
    owner_email, owner_token, team_id, project_id = setup_project()
    first_email, first_token = create_test_user_and_login()
    second_email, second_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, first_email, role="MEMBER")
        add_test_member(owner_token, team_id, second_email, role="MEMBER")

        first_id = get_user_id(first_email)
        second_id = get_user_id(second_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        first_assignment = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": first_id},
        )

        assert first_assignment.status_code == 200, first_assignment.text
        assert first_assignment.json()["assignee_id"] == first_id

        second_assignment = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": second_id},
        )

        assert second_assignment.status_code == 200, second_assignment.text
        assert second_assignment.json()["assignee_id"] == second_id

    finally:
        cleanup_test_data(
            [owner_email, first_email, second_email],
            [team_id],
        )


def test_can_unassign_task_by_setting_assignee_to_null():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")
        member_id = get_user_id(member_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        assignment = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )

        assert assignment.status_code == 200, assignment.text

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": None},
        )

        assert response.status_code == 200, response.text
        assert response.json()["assignee_id"] is None

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_omitting_assignee_id_preserves_existing_assignee():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")
        member_id = get_user_id(member_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        assignment = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )

        assert assignment.status_code == 200, assignment.text

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"priority": "URGENT"},
        )

        assert response.status_code == 200, response.text
        assert response.json()["assignee_id"] == member_id
        assert response.json()["priority"] == "URGENT"

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_non_member_cannot_assign_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")
        member_id = get_user_id(member_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            outsider_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )

        assert response.status_code == 404, response.text

    finally:
        cleanup_test_data(
            [owner_email, outsider_email, member_email],
            [team_id],
        )


def test_cannot_assign_task_in_archived_project():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")
        member_id = get_user_id(member_email)

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        archive_response = client.post(
            f"/api/v1/teams/{team_id}/projects/{project_id}/archive",
            headers={"Authorization": f"Bearer {owner_token}"},
        )
        assert archive_response.status_code == 200, archive_response.text

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )

        assert response.status_code == 409, response.text

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


# -------------------------
# TASK DUE-DATE TESTS
# -------------------------


def test_can_set_task_due_date_within_project_date_range():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(
            owner_token,
            project_id,
            {**TASK_PAYLOAD, "due_date": None},
        )
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"due_date": "2027-02-10"},
        )

        assert response.status_code == 200, response.text
        assert response.json()["due_date"] == "2027-02-10"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_cannot_set_task_due_date_before_project_start_date():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(
            owner_token,
            project_id,
            {**TASK_PAYLOAD, "due_date": None},
        )
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"due_date": "2026-12-31"},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_cannot_set_task_due_date_after_project_due_date():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(
            owner_token,
            project_id,
            {**TASK_PAYLOAD, "due_date": None},
        )
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"due_date": "2027-02-16"},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_can_clear_task_due_date():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"due_date": None},
        )

        assert response.status_code == 200, response.text
        assert response.json()["due_date"] is None

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_past_due_date_is_allowed_when_within_project_date_range():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    try:
        # Create a historical project so its valid task dates are in the past.
        project_response = create_project_request(
            owner_token,
            team_id,
            {
                "name": "Historical Project",
                "description": "Testing overdue tasks",
                "start_date": "2026-01-01",
                "due_date": "2026-02-15",
            },
        )

        assert project_response.status_code == 201, project_response.text
        project_id = project_response.json()["id"]

        response = create_task_request(
            owner_token,
            project_id,
            {**TASK_PAYLOAD, "due_date": "2026-02-10"},
        )

        assert response.status_code == 201, response.text
        assert response.json()["due_date"] == "2026-02-10"

    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize(
    "invalid_due_date",
    ["not-a-date", "2027-13-01", "2027-02-30"],
)
def test_invalid_task_due_date_format_returns_422(invalid_due_date):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = create_task_request(
            owner_token,
            project_id,
            {**TASK_PAYLOAD, "due_date": invalid_due_date},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])

def delete_task_request(
    token: str,
    project_id: int,
    task_id: int,
):
    return client.delete(
        f"/api/v1/projects/{project_id}/tasks/{task_id}",
        headers={"Authorization": f"Bearer {token}"},
    )


# ============================================================
# PHASE 5 — CHAPTER 8: TASK DELETION
# ============================================================


def test_owner_can_delete_task():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = delete_task_request(
            owner_token,
            project_id,
            task_id,
        )

        assert response.status_code == 204, response.text
        assert response.content == b""

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_admin_can_delete_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    admin_email, admin_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, admin_email, role="ADMIN")

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = delete_task_request(
            admin_token,
            project_id,
            task_id,
        )

        assert response.status_code == 204, response.text

    finally:
        cleanup_test_data(
            [owner_email, admin_email],
            [team_id],
        )


def test_member_cannot_delete_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(owner_token, team_id, member_email, role="MEMBER")

        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = delete_task_request(
            member_token,
            project_id,
            task_id,
        )

        assert response.status_code == 403, response.text

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_non_member_cannot_delete_task():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = delete_task_request(
            outsider_token,
            project_id,
            task_id,
        )

        assert response.status_code == 404, response.text

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id],
        )


def test_cannot_delete_task_from_another_project():
    owner_email, owner_token, team_id, first_project_id = setup_project()

    try:
        second_project_id = create_project_for_test(
            owner_token,
            team_id,
        )

        create_response = create_task_request(
            owner_token,
            second_project_id,
        )
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = delete_task_request(
            owner_token,
            first_project_id,
            task_id,
        )

        assert response.status_code == 404, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_deleting_nonexistent_task_returns_404():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = delete_task_request(
            owner_token,
            project_id,
            999999999,
        )

        assert response.status_code == 404, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_cannot_delete_task_in_archived_project():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        archive_response = client.post(
            f"/api/v1/teams/{team_id}/projects/{project_id}/archive",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert archive_response.status_code == 200, archive_response.text

        response = delete_task_request(
            owner_token,
            project_id,
            task_id,
        )

        assert response.status_code == 409, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_unauthenticated_user_cannot_delete_task():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = client.delete(
            f"/api/v1/projects/{project_id}/tasks/{task_id}"
        )

        assert response.status_code == 401, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_deleted_task_is_removed_from_database():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(owner_token, project_id)
        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        delete_response = delete_task_request(
            owner_token,
            project_id,
            task_id,
        )

        assert delete_response.status_code == 204, delete_response.text

        with SessionLocal() as db:
            deleted_task = db.scalar(
                select(Task).where(Task.id == task_id)
            )

            assert deleted_task is None

    finally:
        cleanup_test_data([owner_email], [team_id])

def create_test_task(token, project_id):
    response = client.post(
        f"/api/v1/projects/{project_id}/tasks",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "title": "Comment Test Task",
            "description": "Testing comments",
        },
    )

    assert response.status_code == 201
    return response.json()["id"]

from tests.test_projects import (
    create_test_user_and_login,
    create_test_team,
    create_project_request,
    add_test_member,
    cleanup_test_data,
)


def test_owner_can_create_comment():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        project_id = create_project_request(
            token, team_id
        ).json()["id"]

        task_id = create_test_task(token, project_id)

        response = client.post(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "This task is ready for review"},
        )

        assert response.status_code == 201

        data = response.json()

        assert data["content"] == "This task is ready for review"
        assert data["task_id"] == task_id
        assert data["author_id"] is not None

    finally:
        cleanup_test_data([email], [team_id])


def test_member_can_create_comment():
    owner_email, owner_token = create_test_user_and_login()
    member_email, member_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        add_test_member(
            owner_token, team_id, member_email, "MEMBER"
        )

        project_id = create_project_request(
            owner_token, team_id
        ).json()["id"]

        task_id = create_test_task(owner_token, project_id)

        response = client.post(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {member_token}"},
            json={"content": "I have started working on this"},
        )

        assert response.status_code == 201
        assert response.json()["author_id"] is not None

    finally:
        cleanup_test_data(
            [owner_email, member_email], [team_id]
        )


def test_team_member_can_list_comments():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        project_id = create_project_request(
            token, team_id
        ).json()["id"]

        task_id = create_test_task(token, project_id)

        for content in ["First comment", "Second comment"]:
            client.post(
                f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
                headers={"Authorization": f"Bearer {token}"},
                json={"content": content},
            )

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["items"]) == 2
        assert data["total"] == 2
        assert data["page"] == 1
        assert data["limit"] == 20
        assert data["total_pages"] == 1

    finally:
        cleanup_test_data([email], [team_id])


def test_non_member_cannot_create_comment():
    owner_email, owner_token = create_test_user_and_login()
    outsider_email, outsider_token = create_test_user_and_login()

    team_id = create_test_team(owner_token)

    try:
        project_id = create_project_request(
            owner_token, team_id
        ).json()["id"]

        task_id = create_test_task(owner_token, project_id)

        response = client.post(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {outsider_token}"},
            json={"content": "Unauthorized comment"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email], [team_id]
        )


def test_task_must_belong_to_project():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        project1_id = create_project_request(
            token, team_id
        ).json()["id"]

        project2_id = create_project_request(
            token, team_id
        ).json()["id"]

        task_id = create_test_task(token, project1_id)

        response = client.post(
            f"/api/v1/projects/{project2_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "Wrong project"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data([email], [team_id])


def test_empty_comment_is_rejected():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        project_id = create_project_request(
            token, team_id
        ).json()["id"]

        task_id = create_test_task(token, project_id)

        response = client.post(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {token}"},
            json={"content": "   "},
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])


def test_unauthenticated_user_cannot_create_comment():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        project_id = create_project_request(
            token, team_id
        ).json()["id"]

        task_id = create_test_task(token, project_id)

        response = client.post(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            json={"content": "No authentication"},
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([email], [team_id])


def test_task_pagination_returns_first_page():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for i in range(5):
            response = create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "title": f"Task {i + 1}"},
            )
            assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?page=1&limit=2",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["items"]) == 2
        assert data["total"] == 5
        assert data["page"] == 1
        assert data["limit"] == 2
        assert data["total_pages"] == 3

    finally:
        cleanup_test_data([owner_email], [team_id])

def test_task_pagination_returns_second_page():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for i in range(5):
            response = create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "title": f"Task {i + 1}"},
            )
            assert response.status_code == 201, response.text

        headers = {"Authorization": f"Bearer {owner_token}"}

        first_response = client.get(
            f"/api/v1/projects/{project_id}/tasks?page=1&limit=2",
            headers=headers,
        )

        second_response = client.get(
            f"/api/v1/projects/{project_id}/tasks?page=2&limit=2",
            headers=headers,
        )

        assert first_response.status_code == 200
        assert second_response.status_code == 200

        first_ids = {
            task["id"] for task in first_response.json()["items"]
        }
        second_ids = {
            task["id"] for task in second_response.json()["items"]
        }

        assert len(second_ids) == 2
        assert first_ids.isdisjoint(second_ids)

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_task_pagination_returns_partial_last_page():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for i in range(5):
            create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "title": f"Task {i + 1}"},
            )

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?page=3&limit=2",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["items"]) == 1
        assert data["total"] == 5
        assert data["page"] == 3
        assert data["total_pages"] == 3

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_task_pagination_returns_empty_items_for_out_of_range_page():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id)

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?page=5&limit=2",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["items"] == []
        assert data["total"] == 1
        assert data["page"] == 5
        assert data["total_pages"] == 1

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_task_pagination_uses_default_values():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id)

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["page"] == 1
        assert data["limit"] == 20
        assert data["total"] == 1
        assert len(data["items"]) == 1

    finally:
        cleanup_test_data([owner_email], [team_id])

@pytest.mark.parametrize(
    "query",
    [
        "page=0",
        "page=-1",
        "limit=0",
        "limit=-1",
        "limit=101",
    ],
)
def test_invalid_task_pagination_parameters_return_422(query):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?{query}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_non_member_cannot_access_paginated_tasks():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?page=1&limit=10",
            headers={"Authorization": f"Bearer {outsider_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id],
        )



def test_filter_tasks_by_status():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "TODO task",
            "status": "TODO",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Progress task",
            "status": "IN_PROGRESS",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Done task",
            "status": "DONE",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?status=TODO",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 1
        assert all(task["status"] == "TODO" for task in data["items"])

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_filter_tasks_by_priority():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "High priority task",
            "priority": "HIGH",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Low priority task",
            "priority": "LOW",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?priority=HIGH",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 1
        assert all(task["priority"] == "HIGH" for task in data["items"])

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_filter_tasks_by_due_date_range():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Early due task",
            "due_date": "2027-01-05",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Middle due task",
            "due_date": "2027-01-15",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Late due task",
            "due_date": "2027-02-01",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?due_date_from=2027-01-10&due_date_to=2027-01-20",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["title"] == "Middle due task"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_filter_unassigned_tasks():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Unassigned task",
        })

        assigned_response = create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Assigned task",
        })

        member_email, member_token = create_test_user_and_login()
        add_test_member(owner_token, team_id, member_email, "MEMBER")
        member_id = get_user_id(member_email)

        task_id = assigned_response.json()["id"]

        update_response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )
        assert update_response.status_code == 200

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?unassigned=true",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 1
        assert all(task["assignee_id"] is None for task in data["items"])

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_filter_tasks_by_assignee():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        member_email, member_token = create_test_user_and_login()
        add_test_member(owner_token, team_id, member_email, "MEMBER")
        member_id = get_user_id(member_email)

        task_response = create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Member assigned task",
        })
        task_id = task_response.json()["id"]

        update_response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )
        assert update_response.status_code == 200

        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Another unassigned task",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?assignee_id={member_id}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 1
        assert all(
            task["assignee_id"] == member_id
            for task in data["items"]
        )

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_combined_task_filters_apply_before_pagination():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Matching task one",
            "status": "TODO",
            "priority": "HIGH",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Matching task two",
            "status": "TODO",
            "priority": "HIGH",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Wrong status task",
            "status": "DONE",
            "priority": "HIGH",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Wrong priority task",
            "status": "TODO",
            "priority": "LOW",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?status=TODO&priority=HIGH&page=1&limit=1",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total"] == 2
        assert len(data["items"]) == 1
        assert data["page"] == 1
        assert data["limit"] == 1
        assert data["total_pages"] == 2

        assert data["items"][0]["status"] == "TODO"
        assert data["items"][0]["priority"] == "HIGH"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_invalid_task_filter_combinations():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        headers = {"Authorization": f"Bearer {owner_token}"}

        invalid_queries = [
            "?status=INVALID",
            "?priority=INVALID",
            "?assignee_id=0",
            "?due_date_from=2027-01-20&due_date_to=2027-01-10",
            "?assignee_id=1&unassigned=true",
        ]

        for query in invalid_queries:
            response = client.get(
                f"/api/v1/projects/{project_id}/tasks{query}",
                headers=headers,
            )
            assert response.status_code == 422, (
                f"Expected 422 for {query}, got "
                f"{response.status_code}: {response.text}"
            )

    finally:
        cleanup_test_data([owner_email], [team_id])



# ============================================================
# PHASE 7 — CHAPTER 5: TASK SEARCH
# ============================================================


def test_search_tasks_by_title():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Build authentication module",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Design dashboard",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?search=authentication",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["title"] == "Build authentication module"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_search_tasks_by_description():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Task one",
            "description": "Implement secure login functionality",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Task two",
            "description": "Build the reporting dashboard",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?search=secure login",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["title"] == "Task one"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_task_search_is_case_insensitive():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Build Authentication Module",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?search=AUTHENTICATION",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["total"] == 1

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_task_search_returns_empty_results_when_no_match():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id)

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?search=nonexistent",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["items"] == []
        assert data["total"] == 0
        assert data["total_pages"] == 0

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_task_search_combines_with_existing_filters():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Authentication task one",
            "status": "TODO",
            "priority": "HIGH",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Authentication task two",
            "status": "DONE",
            "priority": "HIGH",
        })
        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Dashboard task",
            "status": "TODO",
            "priority": "HIGH",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?search=authentication&status=TODO",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["total"] == 1
        assert data["items"][0]["title"] == "Authentication task one"

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_task_search_is_applied_before_pagination():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for i in range(5):
            create_task_request(owner_token, project_id, {
                **TASK_PAYLOAD,
                "title": f"Authentication task {i + 1}",
            })

        create_task_request(owner_token, project_id, {
            **TASK_PAYLOAD,
            "title": "Dashboard task",
        })

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?search=authentication&page=1&limit=2",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["total"] == 5
        assert len(data["items"]) == 2
        assert data["total_pages"] == 3

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_search_parameter_cannot_exceed_maximum_length():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        long_search = "a" * 101

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?search={long_search}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])




# ============================================================
# TASK SORTING TESTS
# ============================================================


def test_sort_tasks_by_title_ascending():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for title in ["Zebra task", "Alpha task", "Middle task"]:
            response = create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "title": title},
            )
            assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?sort_by=title&sort_order=asc",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        titles = [
            task["title"]
            for task in response.json()["items"]
        ]

        assert titles == ["Alpha task", "Middle task", "Zebra task"]

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_sort_tasks_by_title_descending():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for title in ["Alpha task", "Middle task", "Zebra task"]:
            response = create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "title": title},
            )
            assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?sort_by=title&sort_order=desc",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        titles = [
            task["title"]
            for task in response.json()["items"]
        ]

        assert titles == ["Zebra task", "Middle task", "Alpha task"]

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_sort_tasks_by_priority_ascending():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for priority in ["LOW", "URGENT", "MEDIUM", "HIGH"]:
            response = create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "priority": priority},
            )
            assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?sort_by=priority&sort_order=asc",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        priorities = [
            task["priority"]
            for task in response.json()["items"]
        ]

        assert priorities == ["URGENT", "HIGH", "MEDIUM", "LOW"]

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_sort_tasks_by_status_ascending():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for status in ["DONE", "TODO", "IN_PROGRESS"]:
            response = create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "status": status},
            )
            assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?sort_by=status&sort_order=asc",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        statuses = [
            task["status"]
            for task in response.json()["items"]
        ]

        assert statuses == ["TODO", "IN_PROGRESS", "DONE"]

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_sort_tasks_by_due_date_ascending_with_nulls_last():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        tasks = [
            ("Late task", "2027-02-10"),
            ("Early task", "2027-01-15"),
            ("No due date", None),
        ]

        for title, due_date in tasks:
            response = create_task_request(
                owner_token,
                project_id,
                {
                    **TASK_PAYLOAD,
                    "title": title,
                    "due_date": due_date,
                },
            )
            assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?sort_by=due_date&sort_order=asc",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        titles = [
            task["title"]
            for task in response.json()["items"]
        ]

        assert titles == [
            "Early task",
            "Late task",
            "No due date",
        ]

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_sorting_combines_with_search_and_pagination():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        for title in [
            "Authentication Z",
            "Authentication A",
            "Authentication M",
            "Dashboard",
        ]:
            response = create_task_request(
                owner_token,
                project_id,
                {**TASK_PAYLOAD, "title": title},
            )
            assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks"
            "?search=authentication"
            "&sort_by=title"
            "&sort_order=asc"
            "&page=1"
            "&limit=2",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["total"] == 3
        assert data["total_pages"] == 2

        titles = [
            task["title"]
            for task in data["items"]
        ]

        assert titles == [
            "Authentication A",
            "Authentication M",
        ]

    finally:
        cleanup_test_data([owner_email], [team_id])


@pytest.mark.parametrize(
    "query",
    [
        "sort_by=invalid_column",
        "sort_order=invalid_order",
    ],
)
def test_invalid_sort_parameters_return_422(query):
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        response = client.get(
            f"/api/v1/projects/{project_id}/tasks?{query}",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 422, response.text

    finally:
        cleanup_test_data([owner_email], [team_id])





def test_comment_listing_is_paginated_oldest_first():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        task_id = create_test_task(owner_token, project_id)

        contents = [
            "First comment",
            "Second comment",
            "Third comment",
            "Fourth comment",
            "Fifth comment",
        ]

        for content in contents:
            response = client.post(
                f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
                headers={"Authorization": f"Bearer {owner_token}"},
                json={"content": content},
            )
            assert response.status_code == 201, response.text

        page_one = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {owner_token}"},
            params={"page": 1, "limit": 2},
        )

        page_two = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {owner_token}"},
            params={"page": 2, "limit": 2},
        )

        page_three = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {owner_token}"},
            params={"page": 3, "limit": 2},
        )

        for response in [page_one, page_two, page_three]:
            assert response.status_code == 200, response.text

        first_data = page_one.json()
        second_data = page_two.json()
        third_data = page_three.json()

        assert [item["content"] for item in first_data["items"]] == contents[:2]
        assert [item["content"] for item in second_data["items"]] == contents[2:4]
        assert [item["content"] for item in third_data["items"]] == contents[4:]

        assert first_data["total"] == 5
        assert first_data["total_pages"] == 3
        assert first_data["page"] == 1
        assert first_data["limit"] == 2

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_empty_comment_listing_returns_empty_paginated_response():
    owner_email, owner_token, team_id, project_id = setup_project()

    try:
        task_id = create_test_task(owner_token, project_id)

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {owner_token}"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["items"] == []
        assert data["total"] == 0
        assert data["page"] == 1
        assert data["limit"] == 20
        assert data["total_pages"] == 0

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_non_member_cannot_list_comments():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        task_id = create_test_task(owner_token, project_id)

        response = client.get(
            f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
            headers={"Authorization": f"Bearer {outsider_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id],
        )
