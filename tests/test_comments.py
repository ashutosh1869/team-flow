
from sqlalchemy import select
import pytest
from app.db.session import SessionLocal
from app.db.models import User
from app.services.comment import get_authorized_task

from tests.test_projects import (
    client,
    create_test_user_and_login,
    create_test_team,
    create_project_request,
    add_test_member,
    cleanup_test_data,
)
def test_authorized_task_uses_two_queries(
    comment_context,
    query_counter,
):
    context = comment_context

    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(
                User.email == context["owner_email"]
            )
        )

        with query_counter() as statements:
            project, task, membership = get_authorized_task(
                db=db,
                user=user,
                project_id=context["project_id"],
                task_id=context["task_id"],
            )

        assert project.id == context["project_id"]
        assert task.id == context["task_id"]
        assert membership.user_id == user.id

    assert len(statements) == 2

def auth_headers(token):
    return {"Authorization": f"Bearer {token}"}


def create_test_task(token, project_id):
    """Create a task and return its ID."""
    response = client.post(
        f"/api/v1/projects/{project_id}/tasks",
        headers=auth_headers(token),
        json={
            "title": "Test task for comments",
            "description": "Comment testing task",
        },
    )

    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_test_comment(token, project_id, task_id, content="Test comment"):
    """Create a comment and return the response."""
    return client.post(
        f"/api/v1/projects/{project_id}/tasks/{task_id}/comments",
        headers=auth_headers(token),
        json={"content": content},
    )


@pytest.fixture
def comment_context():
    """
    Creates an isolated owner, team, project and task for each test.
    Cleans up the created users and team after the test.
    """
    emails = []
    team_ids = []

    try:
        owner_email, owner_token = create_test_user_and_login()
        emails.append(owner_email)

        team_id = create_test_team(owner_token)
        team_ids.append(team_id)

        project_response = create_project_request(owner_token, team_id)
        assert project_response.status_code == 201, project_response.text
        project_id = project_response.json()["id"]

        task_id = create_test_task(owner_token, project_id)

        yield {
            "owner_email": owner_email,
            "owner_token": owner_token,
            "team_id": team_id,
            "project_id": project_id,
            "task_id": task_id,
            "emails": emails,
            "team_ids": team_ids,
        }

    finally:
        cleanup_test_data(emails, team_ids)


def add_member_to_context(context, role="MEMBER"):
    """Create a registered user and add them to the test team."""
    email, token = create_test_user_and_login()
    context["emails"].append(email)

    add_test_member(
        context["owner_token"],
        context["team_id"],
        email,
        role=role,
    )

    return email, token


def archive_test_project(context):
    response = client.post(
        (
            f"/api/v1/teams/{context['team_id']}"
            f"/projects/{context['project_id']}/archive"
        ),
        headers=auth_headers(context["owner_token"]),
    )

    assert response.status_code in (200, 204), response.text


# ============================================================
# CHAPTER 1 — COMMENT CREATION AND RETRIEVAL
# ============================================================


def test_owner_can_create_comment(comment_context):
    context = comment_context

    response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "Owner's comment",
    )

    assert response.status_code == 201
    data = response.json()

    assert data["content"] == "Owner's comment"
    assert data["task_id"] == context["task_id"]
    assert data["author_id"] is not None
    assert data["id"] is not None


def test_team_member_can_create_comment(comment_context):
    context = comment_context
    _, member_token = add_member_to_context(context)

    response = create_test_comment(
        member_token,
        context["project_id"],
        context["task_id"],
        "Member's comment",
    )

    assert response.status_code == 201
    assert response.json()["content"] == "Member's comment"


def test_team_member_can_list_comments(comment_context):
    context = comment_context
    _, member_token = add_member_to_context(context)

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "First comment",
    )
    assert create_response.status_code == 201

    response = client.get(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments"
        ),
        headers=auth_headers(member_token),
    )

    assert response.status_code == 200
    data = response.json()
    print(data)
    assert len(data["items"]) == 1
    assert data["total"] == 1
    assert data["items"][0]["content"] == "First comment"


def test_list_comments_returns_empty_list_when_no_comments_exist(
    comment_context,
):
    context = comment_context

    response = client.get(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments"
        ),
        headers=auth_headers(context["owner_token"]),
    )

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


def test_non_member_cannot_create_comment(comment_context):
    context = comment_context
    _, outsider_token = create_test_user_and_login()
    context["emails"].append(_)

    response = create_test_comment(
        outsider_token,
        context["project_id"],
        context["task_id"],
    )

    assert response.status_code == 404


def test_non_member_cannot_list_comments(comment_context):
    context = comment_context
    outsider_email, outsider_token = create_test_user_and_login()
    context["emails"].append(outsider_email)

    response = client.get(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments"
        ),
        headers=auth_headers(outsider_token),
    )

    assert response.status_code == 404


def test_cannot_create_comment_with_whitespace_only_content(
    comment_context,
):
    context = comment_context

    response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "     ",
    )

    assert response.status_code == 422


def test_cannot_create_comment_for_nonexistent_task(comment_context):
    context = comment_context

    response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        999999,
    )

    assert response.status_code == 404


def test_cannot_create_comment_using_task_from_another_project(
    comment_context,
):
    context = comment_context

    second_project_response = create_project_request(
        context["owner_token"],
        context["team_id"],
    )
    assert second_project_response.status_code == 201
    second_project_id = second_project_response.json()["id"]

    response = create_test_comment(
        context["owner_token"],
        second_project_id,
        context["task_id"],
    )

    assert response.status_code == 404


def test_unauthenticated_user_cannot_create_comment(comment_context):
    context = comment_context

    response = client.post(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments"
        ),
        json={"content": "Unauthenticated comment"},
    )

    assert response.status_code == 401


def test_unauthenticated_user_cannot_list_comments(comment_context):
    context = comment_context

    response = client.get(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments"
        ),
    )

    assert response.status_code == 401


def test_cannot_create_comment_on_archived_project(comment_context):
    context = comment_context
    archive_test_project(context)

    response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "This should not be allowed",
    )

    assert response.status_code == 409


def test_can_list_comments_on_archived_project(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "Existing comment",
    )
    assert create_response.status_code == 201

    archive_test_project(context)

    response = client.get(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments"
        ),
        headers=auth_headers(context["owner_token"]),
    )

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1


# ============================================================
# CHAPTER 2 — COMMENT UPDATES AND DELETION
# ============================================================


def test_author_can_edit_own_comment(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "Original comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(context["owner_token"]),
        json={"content": "Updated comment"},
    )

    assert response.status_code == 200
    assert response.json()["content"] == "Updated comment"


def test_author_can_delete_own_comment(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "Comment to delete",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(context["owner_token"]),
    )

    assert response.status_code == 204

    list_response = client.get(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments"
        ),
        headers=auth_headers(context["owner_token"]),
    )

    assert list_response.status_code == 200
    assert all(
    comment["id"] != comment_id
    for comment in list_response.json()["items"]
)


def test_member_can_edit_own_comment(comment_context):
    context = comment_context
    _, member_token = add_member_to_context(context)

    create_response = create_test_comment(
        member_token,
        context["project_id"],
        context["task_id"],
        "Member's original comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(member_token),
        json={"content": "Member's edited comment"},
    )

    assert response.status_code == 200
    assert response.json()["content"] == "Member's edited comment"


def test_member_can_delete_own_comment(comment_context):
    context = comment_context
    _, member_token = add_member_to_context(context)

    create_response = create_test_comment(
        member_token,
        context["project_id"],
        context["task_id"],
        "Member's comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(member_token),
    )

    assert response.status_code == 204


@pytest.mark.parametrize("role", ["OWNER", "ADMIN"])
def test_owner_and_admin_can_delete_another_members_comment(
    comment_context,
    role,
):
    context = comment_context
    _, member_token = add_member_to_context(context)

    create_response = create_test_comment(
        member_token,
        context["project_id"],
        context["task_id"],
        "Comment created by another member",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    if role == "OWNER":
        moderator_token = context["owner_token"]
    else:
        _, moderator_token = add_member_to_context(context, role="ADMIN")

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(moderator_token),
    )

    assert response.status_code == 204


def test_member_cannot_edit_another_members_comment(comment_context):
    context = comment_context
    _, first_member_token = add_member_to_context(context)
    _, second_member_token = add_member_to_context(context)

    create_response = create_test_comment(
        first_member_token,
        context["project_id"],
        context["task_id"],
        "First member's comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(second_member_token),
        json={"content": "Unauthorized edit"},
    )

    assert response.status_code == 403


def test_member_cannot_delete_another_members_comment(comment_context):
    context = comment_context
    _, first_member_token = add_member_to_context(context)
    _, second_member_token = add_member_to_context(context)

    create_response = create_test_comment(
        first_member_token,
        context["project_id"],
        context["task_id"],
        "First member's comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(second_member_token),
    )

    assert response.status_code == 403


def test_non_member_cannot_edit_comment(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    outsider_email, outsider_token = create_test_user_and_login()
    context["emails"].append(outsider_email)

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(outsider_token),
        json={"content": "Unauthorized edit"},
    )

    assert response.status_code == 404


def test_non_member_cannot_delete_comment(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    outsider_email, outsider_token = create_test_user_and_login()
    context["emails"].append(outsider_email)

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(outsider_token),
    )

    assert response.status_code == 404


def test_cannot_edit_comment_belonging_to_another_task(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "Original comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    another_task_id = create_test_task(
        context["owner_token"],
        context["project_id"],
    )

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{another_task_id}/comments/{comment_id}"
        ),
        headers=auth_headers(context["owner_token"]),
        json={"content": "Trying to edit another task's comment"},
    )

    assert response.status_code == 404


def test_cannot_delete_comment_belonging_to_another_task(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "Original comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    another_task_id = create_test_task(
        context["owner_token"],
        context["project_id"],
    )

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{another_task_id}/comments/{comment_id}"
        ),
        headers=auth_headers(context["owner_token"]),
    )

    assert response.status_code == 404


def test_editing_nonexistent_comment_returns_404(comment_context):
    context = comment_context

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/999999"
        ),
        headers=auth_headers(context["owner_token"]),
        json={"content": "Updated content"},
    )

    assert response.status_code == 404


def test_deleting_nonexistent_comment_returns_404(comment_context):
    context = comment_context

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/999999"
        ),
        headers=auth_headers(context["owner_token"]),
    )

    assert response.status_code == 404


def test_cannot_update_comment_with_whitespace_only_content(
    comment_context,
):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        headers=auth_headers(context["owner_token"]),
        json={"content": "     "},
    )

    assert response.status_code == 422


def test_unauthenticated_user_cannot_edit_comment(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.patch(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
        json={"content": "Unauthorized edit"},
    )

    assert response.status_code == 401


def test_unauthenticated_user_cannot_delete_comment(comment_context):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    response = client.delete(
        (
            f"/api/v1/projects/{context['project_id']}"
            f"/tasks/{context['task_id']}/comments/{comment_id}"
        ),
    )

    assert response.status_code == 401


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_cannot_modify_comments_on_archived_project(
    comment_context,
    method,
):
    context = comment_context

    create_response = create_test_comment(
        context["owner_token"],
        context["project_id"],
        context["task_id"],
        "Existing comment",
    )
    assert create_response.status_code == 201
    comment_id = create_response.json()["id"]

    archive_test_project(context)

    url = (
        f"/api/v1/projects/{context['project_id']}"
        f"/tasks/{context['task_id']}/comments/{comment_id}"
    )

    if method == "patch":
        response = client.patch(
            url,
            headers=auth_headers(context["owner_token"]),
            json={"content": "Trying to edit archived comment"},
        )
    else:
        response = client.delete(
            url,
            headers=auth_headers(context["owner_token"]),
        )

    assert response.status_code == 409
