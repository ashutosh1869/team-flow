
from sqlalchemy import select

from app.db.models.activity import Activity
from app.db.models import User
from app.db.session import SessionLocal

from tests.test_projects import (
    client,
    create_test_user_and_login,
    create_test_team,
    create_project_request,
    add_test_member,
    cleanup_test_data,
)


# --------------------------------------------------
# Test helpers
# --------------------------------------------------

TASK_PAYLOAD = {
    "title": "Build authentication screen",
    "description": "Implement login and registration UI",
    "status": "TODO",
    "priority": "HIGH",
    "due_date": "2027-02-10",
}


def setup_project():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token)

    project_response = create_project_request(
        owner_token,
        team_id,
    )

    assert project_response.status_code == 201, project_response.text

    project_id = project_response.json()["id"]

    return owner_email, owner_token, team_id, project_id


def create_task_request(token, project_id, payload=None):
    return client.post(
        f"/api/v1/projects/{project_id}/tasks",
        headers={"Authorization": f"Bearer {token}"},
        json=TASK_PAYLOAD if payload is None else payload,
    )


def update_task_request(token, project_id, task_id, payload):
    return client.patch(
        f"/api/v1/projects/{project_id}/tasks/{task_id}",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )


def get_activities(entity_type, entity_id, action=None):
    with SessionLocal() as db:
        query = select(Activity).where(
            Activity.entity_type == entity_type,
            Activity.entity_id == entity_id,
        )

        if action is not None:
            query = query.where(Activity.action == action)

        return db.scalars(query.order_by(Activity.id.asc())).all()


def get_user_id(email):
    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(User.email == email)
        )

        assert user is not None
        return user.id


# --------------------------------------------------
# PROJECT CREATION ACTIVITY
# --------------------------------------------------

def test_project_creation_records_activity():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = create_project_request(token, team_id)

        assert response.status_code == 201, response.text

        project_id = response.json()["id"]
        user_id = get_user_id(email)

        activities = get_activities(
            entity_type="PROJECT",
            entity_id=project_id,
            action="PROJECT_CREATED",
        )

        assert len(activities) == 1

        activity = activities[0]

        assert activity.team_id == team_id
        assert activity.actor_id == user_id
        assert activity.activity_metadata["project_name"] == "Website Redesign"

    finally:
        cleanup_test_data([email], [team_id])


# --------------------------------------------------
# TASK CREATION ACTIVITY
# --------------------------------------------------

def test_task_creation_records_activity():
    email, token, team_id, project_id = setup_project()

    try:
        response = create_task_request(token, project_id)

        assert response.status_code == 201, response.text

        task_id = response.json()["id"]
        user_id = get_user_id(email)

        activities = get_activities(
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_CREATED",
        )

        assert len(activities) == 1

        activity = activities[0]

        assert activity.team_id == team_id
        assert activity.actor_id == user_id
        assert activity.activity_metadata["task_title"] == TASK_PAYLOAD["title"]
        assert activity.activity_metadata["project_id"] == project_id

    finally:
        cleanup_test_data([email], [team_id])


# --------------------------------------------------
# TASK UPDATE ACTIVITY
# --------------------------------------------------

def test_task_title_update_records_task_updated_activity():
    email, token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(token, project_id)

        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            token,
            project_id,
            task_id,
            {"title": "Updated authentication screen"},
        )

        assert response.status_code == 200, response.text

        activities = get_activities(
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_UPDATED",
        )
        print("\nACTIVITY TYPE:", type(activities[0]))
        print("METADATA TYPE:", type(activities[0].activity_metadata))
        print("METADATA VALUE:", repr(activities[0].activity_metadata))
        assert len(activities) == 1

        changes = activities[0].activity_metadata["changes"]

        assert changes["title"]["old"] == TASK_PAYLOAD["title"]
        assert changes["title"]["new"] == "Updated authentication screen"

    finally:
        cleanup_test_data([email], [team_id])


# --------------------------------------------------
# TASK STATUS CHANGE ACTIVITY
# --------------------------------------------------

def test_task_status_change_records_activity():
    email, token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(token, project_id)

        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            token,
            project_id,
            task_id,
            {"status": "IN_PROGRESS"},
        )

        assert response.status_code == 200, response.text

        activities = get_activities(
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_STATUS_CHANGED",
        )

        assert len(activities) == 1

        metadata = activities[0].activity_metadata

        assert metadata["old_status"] == "TODO"
        assert metadata["new_status"] == "IN_PROGRESS"

    finally:
        cleanup_test_data([email], [team_id])


def test_unchanged_task_status_does_not_record_status_activity():
    email, token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(token, project_id)

        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            token,
            project_id,
            task_id,
            {"status": "TODO"},
        )

        assert response.status_code == 200, response.text

        activities = get_activities(
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_STATUS_CHANGED",
        )

        assert len(activities) == 0

    finally:
        cleanup_test_data([email], [team_id])


# --------------------------------------------------
# TASK ASSIGNMENT ACTIVITY
# --------------------------------------------------

def test_task_assignment_records_activity():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(
            owner_token,
            team_id,
            member_email,
            role="MEMBER",
        )

        member_id = get_user_id(member_email)

        create_response = create_task_request(
            owner_token,
            project_id,
        )

        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )

        assert response.status_code == 200, response.text

        activities = get_activities(
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_ASSIGNED",
        )

        assert len(activities) == 1

        metadata = activities[0].activity_metadata

        assert metadata["old_assignee_id"] is None
        assert metadata["new_assignee_id"] == member_id

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


def test_task_unassignment_records_activity():
    owner_email, owner_token, team_id, project_id = setup_project()
    member_email, member_token = create_test_user_and_login()

    try:
        add_test_member(
            owner_token,
            team_id,
            member_email,
            role="MEMBER",
        )

        member_id = get_user_id(member_email)

        create_response = create_task_request(
            owner_token,
            project_id,
        )

        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        assign_response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": member_id},
        )

        assert assign_response.status_code == 200, assign_response.text

        unassign_response = update_task_request(
            owner_token,
            project_id,
            task_id,
            {"assignee_id": None},
        )

        assert unassign_response.status_code == 200, unassign_response.text

        activities = get_activities(
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_ASSIGNED",
        )

        assert len(activities) == 2

        unassignment = activities[1].activity_metadata

        assert unassignment["old_assignee_id"] == member_id
        assert unassignment["new_assignee_id"] is None

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id],
        )


# --------------------------------------------------
# MULTIPLE CHANGES IN ONE PATCH
# --------------------------------------------------

def test_multiple_task_changes_record_correct_activities():
    email, token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(token, project_id)

        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            token,
            project_id,
            task_id,
            {
                "title": "Updated authentication screen",
                "status": "IN_PROGRESS",
            },
        )

        assert response.status_code == 200, response.text

        status_activities = get_activities(
            "TASK",
            task_id,
            "TASK_STATUS_CHANGED",
        )

        update_activities = get_activities(
            "TASK",
            task_id,
            "TASK_UPDATED",
        )

        assert len(status_activities) == 1
        assert len(update_activities) == 1

        assert (
            status_activities[0].activity_metadata["new_status"]
            == "IN_PROGRESS"
        )

        assert (
            update_activities[0].activity_metadata["changes"]["title"]["new"]
            == "Updated authentication screen"
        )

    finally:
        cleanup_test_data([email], [team_id])


# --------------------------------------------------
# FAILED OPERATIONS MUST NOT CREATE ACTIVITIES
# --------------------------------------------------

def test_invalid_task_update_does_not_create_activity():
    email, token, team_id, project_id = setup_project()

    try:
        create_response = create_task_request(token, project_id)

        assert create_response.status_code == 201, create_response.text

        task_id = create_response.json()["id"]

        response = update_task_request(
            token,
            project_id,
            task_id,
            {"status": "INVALID_STATUS"},
        )

        assert response.status_code == 422

        activities = get_activities(
            entity_type="TASK",
            entity_id=task_id,
            action="TASK_STATUS_CHANGED",
        )

        assert len(activities) == 0

    finally:
        cleanup_test_data([email], [team_id])


def test_non_member_cannot_create_task_activity():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        response = create_task_request(
            outsider_token,
            project_id,
        )

        assert response.status_code == 404

        with SessionLocal() as db:
            activities = db.scalars(
                select(Activity).where(
                    Activity.team_id == team_id,
                    Activity.action == "TASK_CREATED",
                )
            ).all()

            assert len(activities) == 0

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id],
        )


# --------------------------------------------------
# ACTIVITY HISTORY API
# --------------------------------------------------

def get_team_activity_request(token, team_id, params=None):
    return client.get(
        f"/api/v1/teams/{team_id}/activities",
        headers={"Authorization": f"Bearer {token}"},
        params=params
    )


def test_team_member_can_view_activity_history():
    email, token, team_id, project_id = setup_project()

    try:
        response = get_team_activity_request(token, team_id)

        assert response.status_code == 200, response.text

        data = response.json()

        assert "items" in data
        assert "total" in data
        assert data["page"] == 1
        assert data["limit"] == 20

        # Project creation should have generated an activity.
        assert data["total"] >= 1

        project_activity = next(
            item for item in data["items"]
            if item["action"] == "PROJECT_CREATED"
        )

        assert project_activity["entity_type"] == "PROJECT"
        assert project_activity["entity_id"] == project_id
        assert "metadata" in project_activity
        assert "activity_metadata" not in project_activity

    finally:
        cleanup_test_data([email], [team_id])


def test_team_member_can_view_paginated_activity_history():
    email, token, team_id, project_id = setup_project()

    try:
        # Project creation already generates one activity.
        # Create three tasks to generate three more.
        for _ in range(3):
            response = create_task_request(token, project_id)
            assert response.status_code == 201, response.text

        first_page = get_team_activity_request(
            token,
            team_id,
            {"page": 1, "limit": 2}
        )

        second_page = get_team_activity_request(
            token,
            team_id,
            {"page": 2, "limit": 2}
        )

        assert first_page.status_code == 200, first_page.text
        assert second_page.status_code == 200, second_page.text

        first_data = first_page.json()
        second_data = second_page.json()

        assert first_data["total"] == 4
        assert second_data["total"] == 4

        assert len(first_data["items"]) == 2
        assert len(second_data["items"]) == 2

        assert first_data["page"] == 1
        assert second_data["page"] == 2

        # No activity should appear on both pages.
        first_ids = {
            item["id"] for item in first_data["items"]
        }
        second_ids = {
            item["id"] for item in second_data["items"]
        }

        assert first_ids.isdisjoint(second_ids)

    finally:
        cleanup_test_data([email], [team_id])


def test_activity_history_is_ordered_newest_first():
    email, token, team_id, project_id = setup_project()

    try:
        for _ in range(3):
            response = create_task_request(token, project_id)
            assert response.status_code == 201, response.text

        response = get_team_activity_request(token, team_id)

        assert response.status_code == 200, response.text

        items = response.json()["items"]

        activity_ids = [item["id"] for item in items]

        assert activity_ids == sorted(activity_ids, reverse=True)

    finally:
        cleanup_test_data([email], [team_id])


def test_non_member_cannot_view_team_activity_history():
    owner_email, owner_token, team_id, project_id = setup_project()
    outsider_email, outsider_token = create_test_user_and_login()

    try:
        response = get_team_activity_request(
            outsider_token,
            team_id
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id]
        )


def test_activity_history_requires_authentication():
    email, token, team_id, project_id = setup_project()

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/activities"
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([email], [team_id])


def test_activity_history_rejects_invalid_pagination():
    email, token, team_id, project_id = setup_project()

    try:
        invalid_page = get_team_activity_request(
            token,
            team_id,
            {"page": 0}
        )

        invalid_limit = get_team_activity_request(
            token,
            team_id,
            {"limit": 101}
        )

        assert invalid_page.status_code == 422
        assert invalid_limit.status_code == 422

    finally:
        cleanup_test_data([email], [team_id])


def test_team_with_no_activities_returns_empty_list():
    email, token = create_test_user_and_login()
    team_id = create_test_team(token)

    try:
        response = get_team_activity_request(token, team_id)

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["items"] == []
        assert data["total"] == 0
        assert data["page"] == 1
        assert data["limit"] == 20

    finally:
        cleanup_test_data([email], [team_id])