from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.main import app
from app.db.session import SessionLocal
from app.db.models import User, Team, TeamMembership
from app.db.models.activity import Activity

client = TestClient(app)

#helper functions
def create_test_user_and_login():

    email = f"{uuid4().hex}@example.com"
    password = "StrongPassword123!"

    register_response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Team Test User",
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

    token = login_response.json()["access_token"]

    return email, token


def create_test_team(token, name):
    response = client.post(
        "/api/v1/teams",
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={"name": name}
    )

    assert response.status_code == 201

    return response.json()["id"]


def cleanup_test_data(emails, team_ids):
    with SessionLocal() as db:

        # Delete teams first.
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

def set_test_membership_role(email, team_id, role):

    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(User.email == email)
        )

        membership = db.scalar(
            select(TeamMembership).where(
                TeamMembership.user_id == user.id,
                TeamMembership.team_id == team_id
            )
        )

        membership.role = role
        db.commit()

def add_member_to_team(owner_token, team_id, email):

    response = client.post(
        f"/api/v1/teams/{team_id}/members",
        headers={
            "Authorization": f"Bearer {owner_token}"
        },
        json={"email": email}
    )

    assert response.status_code == 201
    return response


def get_test_user_id(email):

    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(User.email == email)
        )

        return user.id

def add_team_membership(email, team_id, role):
    with SessionLocal() as db:
        user = db.scalar(
            select(User).where(User.email == email)
        )

        membership = TeamMembership(
            user_id=user.id,
            team_id=team_id,
            role=role
        )

        db.add(membership)
        db.commit()
#team creation tests

def test_authenticated_user_can_create_team():

    email, token = create_test_user_and_login()

    response = client.post(
        "/api/v1/teams",
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "name": "Engineering Team"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "Engineering Team"
    assert "id" in data
    assert "created_at" in data

    with SessionLocal() as db:

        user = db.scalar(
            select(User).where(User.email == email)
        )

        team = db.get(Team, data["id"])

        membership = db.scalar(
            select(TeamMembership).where(
                TeamMembership.user_id == user.id,
                TeamMembership.team_id == team.id
            )
        )

        assert team is not None
        assert membership is not None
        assert membership.role == "OWNER"

        # team_id = team.id
        user_id = user.id

        db.delete(team)
        db.commit()

        # Delete the test user too.
        test_user = db.get(User, user_id)

        if test_user:
            db.delete(test_user)
            db.commit()


def test_team_creation_requires_authentication():

    response = client.post(
        "/api/v1/teams",
        json={
            "name": "Engineering Team"
        }
    )

    assert response.status_code == 401


def test_team_creation_rejects_invalid_name():

    _, token = create_test_user_and_login()

    response = client.post(
        "/api/v1/teams",
        headers={
            "Authorization": f"Bearer {token}"
        },
        json={
            "name": ""
        }
    )

    assert response.status_code == 422

#team access tests
def test_user_can_see_only_their_own_teams():

    email1, token1 = create_test_user_and_login()
    email2, token2 = create_test_user_and_login()

    team1_id = create_test_team(token1, "Engineering")
    team2_id = create_test_team(token1, "Marketing")
    team3_id = create_test_team(token2, "Finance")

    try:
        response = client.get(
            "/api/v1/teams",
            headers={
                "Authorization": f"Bearer {token1}"
            }
        )

        assert response.status_code == 200

        returned_team_ids = {
            team["id"] for team in response.json()
        }

        assert returned_team_ids == {team1_id, team2_id}
        assert team3_id not in returned_team_ids

    finally:
        cleanup_test_data(
            [email1, email2],
            [team1_id, team2_id, team3_id]
        )


def test_user_can_retrieve_their_own_team():

    email, token = create_test_user_and_login()

    team_id = create_test_team(token, "Engineering")

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {token}"
            }
        )

        assert response.status_code == 200
        assert response.json()["id"] == team_id
        assert response.json()["name"] == "Engineering"

    finally:
        cleanup_test_data([email], [team_id])


def test_user_cannot_retrieve_another_users_team():

    email1, token1 = create_test_user_and_login()
    email2, token2 = create_test_user_and_login()

    team_id = create_test_team(token2, "Finance")

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {token1}"
            }
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [email1, email2],
            [team_id]
        )


def test_user_with_no_teams_gets_empty_list():

    email, token = create_test_user_and_login()

    try:
        response = client.get(
            "/api/v1/teams",
            headers={
                "Authorization": f"Bearer {token}"
            }
        )

        assert response.status_code == 200
        assert response.json() == []

    finally:
        cleanup_test_data([email], [])


def test_listing_teams_requires_authentication():

    response = client.get("/api/v1/teams")

    assert response.status_code == 401


def test_retrieving_team_requires_authentication():

    email, token = create_test_user_and_login()

    team_id = create_test_team(token, "Engineering")

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}"
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data([email], [team_id])



#team management tests 

# team management tests


def test_owner_can_update_team():

    email, token = create_test_user_and_login()
    team_id = create_test_team(token, "Engineering")

    try:
        response = client.patch(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {token}"
            },
            json={
                "name": "AI Engineering",
                "description": "Building AI products"
            }
        )

        assert response.status_code == 200

        data = response.json()

        assert data["name"] == "AI Engineering"
        assert data["description"] == "Building AI products"

        # Verify that changes were persisted in PostgreSQL.
        with SessionLocal() as db:
            team = db.get(Team, team_id)

            assert team.name == "AI Engineering"
            assert team.description == "Building AI products"

    finally:
        cleanup_test_data([email], [team_id])


@pytest.mark.parametrize("role", ["ADMIN", "MEMBER"])
def test_non_owner_cannot_update_team(role):

    email, token = create_test_user_and_login()
    team_id = create_test_team(token, "Engineering")

    try:
        # Change the user's role for this test.
        with SessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == email)
            )

            membership = db.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == user.id,
                    TeamMembership.team_id == team_id
                )
            )

            membership.role = role
            db.commit()

        response = client.patch(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {token}"
            },
            json={
                "name": "Unauthorized Update"
            }
        )

        assert response.status_code == 403

        # Verify that the original name remains unchanged.
        with SessionLocal() as db:
            team = db.get(Team, team_id)
            assert team.name == "Engineering"

    finally:
        cleanup_test_data([email], [team_id])


def test_non_member_cannot_update_team():

    owner_email, owner_token = create_test_user_and_login()
    other_email, other_token = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        response = client.patch(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {other_token}"
            },
            json={
                "name": "Unauthorized Update"
            }
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, other_email],
            [team_id]
        )


def test_team_update_requires_authentication():

    response = client.patch(
        "/api/v1/teams/1",
        json={
            "name": "Updated Team"
        }
    )

    assert response.status_code == 401


def test_team_update_rejects_empty_body():

    email, token = create_test_user_and_login()
    team_id = create_test_team(token, "Engineering")

    try:
        response = client.patch(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {token}"
            },
            json={}
        )

        assert response.status_code == 400

    finally:
        cleanup_test_data([email], [team_id])


def test_owner_can_clear_team_description():

    email, token = create_test_user_and_login()
    team_id = create_test_team(token, "Engineering")

    try:
        # First add a description.
        client.patch(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {token}"
            },
            json={
                "description": "Temporary description"
            }
        )

        # Then explicitly clear it.
        response = client.patch(
            f"/api/v1/teams/{team_id}",
            headers={
                "Authorization": f"Bearer {token}"
            },
            json={
                "description": None
            }
        )

        assert response.status_code == 200
        assert response.json()["description"] is None

    finally:
        cleanup_test_data([email], [team_id])

#team members add , get tests
#Owner can add a member
def test_owner_can_add_team_member():

    owner_email, owner_token = create_test_user_and_login()
    member_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        response = client.post(
            f"/api/v1/teams/{team_id}/members",
            headers={
                "Authorization": f"Bearer {owner_token}"
            },
            json={"email": member_email}
        )

        assert response.status_code == 201
        assert response.json()["email"] == member_email
        assert response.json()["role"] == "MEMBER"

        with SessionLocal() as db:
            member = db.scalar(
                select(User).where(User.email == member_email)
            )

            membership = db.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == member.id,
                    TeamMembership.team_id == team_id
                )
            )

            assert membership is not None
            assert membership.role == "MEMBER"

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )

#team member can see all members
def test_team_member_can_list_team_members():

    owner_email, owner_token = create_test_user_and_login()
    member_email, member_token = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_response = client.post(
            f"/api/v1/teams/{team_id}/members",
            headers={
                "Authorization": f"Bearer {owner_token}"
            },
            json={"email": member_email}
        )

        assert add_response.status_code == 201

        response = client.get(
            f"/api/v1/teams/{team_id}/members",
            headers={
                "Authorization": f"Bearer {member_token}"
            }
        )

        assert response.status_code == 200

        returned_emails = {
            member["email"] for member in response.json()
        }

        assert returned_emails == {owner_email, member_email}

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )

# Non-member cannot list team members
def test_non_member_cannot_list_team_members():

    owner_email, owner_token = create_test_user_and_login()
    outsider_email, outsider_token = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/members",
            headers={
                "Authorization": f"Bearer {outsider_token}"
            }
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id]
        )

def test_adding_team_member_requires_authentication():

    response = client.post(
        "/api/v1/teams/1/members",
        json={"email": "test@example.com"}
    )

    assert response.status_code == 401


def test_listing_team_members_requires_authentication():

    response = client.get("/api/v1/teams/1/members")

    assert response.status_code == 401

#role management tests

# membership role management tests

#role change tests

@pytest.mark.parametrize(
    ("initial_role", "new_role"),
    [
        ("MEMBER", "ADMIN"),
        ("ADMIN", "MEMBER"),
    ]
)
def test_owner_can_change_member_role(initial_role, new_role):

    owner_email, owner_token = create_test_user_and_login()
    member_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(owner_token, team_id, member_email)

        if initial_role == "ADMIN":
            set_test_membership_role(
                member_email, team_id, "ADMIN"
            )

        member_id = get_test_user_id(member_email)

        response = client.patch(
            f"/api/v1/teams/{team_id}/members/{member_id}/role",
            headers={
                "Authorization": f"Bearer {owner_token}"
            },
            json={"role": new_role}
        )

        assert response.status_code == 200
        assert response.json()["role"] == new_role

        with SessionLocal() as db:
            membership = db.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == member_id,
                    TeamMembership.team_id == team_id
                )
            )

            assert membership.role == new_role

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )


@pytest.mark.parametrize("requester_role", ["ADMIN", "MEMBER"])
def test_non_owner_cannot_change_member_role(requester_role):

    owner_email, owner_token = create_test_user_and_login()
    requester_email, requester_token = create_test_user_and_login()
    target_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(
            owner_token, team_id, requester_email
        )
        add_member_to_team(
            owner_token, team_id, target_email
        )

        set_test_membership_role(
            requester_email, team_id, requester_role
        )

        target_id = get_test_user_id(target_email)

        response = client.patch(
            f"/api/v1/teams/{team_id}/members/{target_id}/role",
            headers={
                "Authorization": f"Bearer {requester_token}"
            },
            json={"role": "ADMIN"}
        )

        assert response.status_code == 403

    finally:
        cleanup_test_data(
            [owner_email, requester_email, target_email],
            [team_id]
        )


def test_owner_cannot_change_own_role():

    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token, "Engineering")

    try:
        owner_id = get_test_user_id(owner_email)

        response = client.patch(
            f"/api/v1/teams/{team_id}/members/{owner_id}/role",
            headers={
                "Authorization": f"Bearer {owner_token}"
            },
            json={"role": "MEMBER"}
        )

        assert response.status_code == 403

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_owner_cannot_assign_owner_role():

    owner_email, owner_token = create_test_user_and_login()
    member_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(owner_token, team_id, member_email)

        member_id = get_test_user_id(member_email)

        response = client.patch(
            f"/api/v1/teams/{team_id}/members/{member_id}/role",
            headers={
                "Authorization": f"Bearer {owner_token}"
            },
            json={"role": "OWNER"}
        )

        assert response.status_code == 422

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )


def test_owner_cannot_change_non_member_role():

    owner_email, owner_token = create_test_user_and_login()
    outsider_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        outsider_id = get_test_user_id(outsider_email)

        response = client.patch(
            f"/api/v1/teams/{team_id}/members/{outsider_id}/role",
            headers={
                "Authorization": f"Bearer {owner_token}"
            },
            json={"role": "ADMIN"}
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id]
        )


def test_changing_member_role_requires_authentication():

    response = client.patch(
        "/api/v1/teams/1/members/1/role",
        json={"role": "ADMIN"}
    )

    assert response.status_code == 401

#member removal tests

# membership removal tests


@pytest.mark.parametrize("target_role", ["MEMBER", "ADMIN"])
def test_owner_can_remove_member(target_role):

    owner_email, owner_token = create_test_user_and_login()
    member_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(owner_token, team_id, member_email)

        if target_role == "ADMIN":
            set_test_membership_role(
                member_email, team_id, "ADMIN"
            )

        member_id = get_test_user_id(member_email)

        response = client.delete(
            f"/api/v1/teams/{team_id}/members/{member_id}",
            headers={
                "Authorization": f"Bearer {owner_token}"
            }
        )

        assert response.status_code == 200

        with SessionLocal() as db:
            membership = db.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == member_id,
                    TeamMembership.team_id == team_id
                )
            )

            user = db.get(User, member_id)

            assert membership is None
            assert user is not None

    finally:
        cleanup_test_data(
            [owner_email, member_email],
            [team_id]
        )


def test_admin_can_remove_member():

    owner_email, owner_token = create_test_user_and_login()
    admin_email, admin_token = create_test_user_and_login()
    member_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(owner_token, team_id, admin_email)
        add_member_to_team(owner_token, team_id, member_email)

        set_test_membership_role(
            admin_email, team_id, "ADMIN"
        )

        member_id = get_test_user_id(member_email)

        response = client.delete(
            f"/api/v1/teams/{team_id}/members/{member_id}",
            headers={
                "Authorization": f"Bearer {admin_token}"
            }
        )

        assert response.status_code == 200

        with SessionLocal() as db:
            membership = db.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == member_id,
                    TeamMembership.team_id == team_id
                )
            )

            assert membership is None

    finally:
        cleanup_test_data(
            [owner_email, admin_email, member_email],
            [team_id]
        )


def test_admin_can_remove_another_admin():

    owner_email, owner_token = create_test_user_and_login()
    admin1_email, admin1_token = create_test_user_and_login()
    admin2_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(owner_token, team_id, admin1_email)
        add_member_to_team(owner_token, team_id, admin2_email)

        set_test_membership_role(
            admin1_email, team_id, "ADMIN"
        )
        set_test_membership_role(
            admin2_email, team_id, "ADMIN"
        )

        admin2_id = get_test_user_id(admin2_email)

        response = client.delete(
            f"/api/v1/teams/{team_id}/members/{admin2_id}",
            headers={
                "Authorization": f"Bearer {admin1_token}"
            }
        )

        assert response.status_code == 200

    finally:
        cleanup_test_data(
            [owner_email, admin1_email, admin2_email],
            [team_id]
        )


def test_admin_cannot_remove_owner():

    owner_email, owner_token = create_test_user_and_login()
    admin_email, admin_token = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(owner_token, team_id, admin_email)

        set_test_membership_role(
            admin_email, team_id, "ADMIN"
        )

        owner_id = get_test_user_id(owner_email)

        response = client.delete(
            f"/api/v1/teams/{team_id}/members/{owner_id}",
            headers={
                "Authorization": f"Bearer {admin_token}"
            }
        )

        assert response.status_code == 403

    finally:
        cleanup_test_data(
            [owner_email, admin_email],
            [team_id]
        )


def test_member_cannot_remove_another_member():

    owner_email, owner_token = create_test_user_and_login()
    member1_email, member1_token = create_test_user_and_login()
    member2_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        add_member_to_team(owner_token, team_id, member1_email)
        add_member_to_team(owner_token, team_id, member2_email)

        member2_id = get_test_user_id(member2_email)

        response = client.delete(
            f"/api/v1/teams/{team_id}/members/{member2_id}",
            headers={
                "Authorization": f"Bearer {member1_token}"
            }
        )

        assert response.status_code == 403

    finally:
        cleanup_test_data(
            [owner_email, member1_email, member2_email],
            [team_id]
        )


@pytest.mark.parametrize("requester_role", ["OWNER", "ADMIN"])
def test_user_cannot_remove_themselves(requester_role):

    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token, "Engineering")

    try:
        if requester_role == "OWNER":
            requester_email = owner_email
            requester_token = owner_token

        else:
            requester_email, requester_token = (
                create_test_user_and_login()
            )

            add_member_to_team(
                owner_token, team_id, requester_email
            )

            set_test_membership_role(
                requester_email, team_id, "ADMIN"
            )

        requester_id = get_test_user_id(requester_email)

        response = client.delete(
            f"/api/v1/teams/{team_id}/members/{requester_id}",
            headers={
                "Authorization": f"Bearer {requester_token}"
            }
        )

        assert response.status_code == 403

        # The requester must still be a team member.
        with SessionLocal() as db:
            membership = db.scalar(
                select(TeamMembership).where(
                    TeamMembership.user_id == requester_id,
                    TeamMembership.team_id == team_id
                )
            )

            assert membership is not None

    finally:
        emails = [owner_email]

        if requester_role == "ADMIN":
            emails.append(requester_email)

        cleanup_test_data(emails, [team_id])


def test_owner_cannot_remove_non_member():

    owner_email, owner_token = create_test_user_and_login()
    outsider_email, _ = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Engineering")

    try:
        outsider_id = get_test_user_id(outsider_email)

        response = client.delete(
            f"/api/v1/teams/{team_id}/members/{outsider_id}",
            headers={
                "Authorization": f"Bearer {owner_token}"
            }
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id]
        )


def test_removing_team_member_requires_authentication():

    response = client.delete(
        "/api/v1/teams/1/members/1"
    )

    assert response.status_code == 401

#team delete tests

#owner can delete a team
def test_owner_can_delete_team():
    emails = []
    team_ids = []

    try:
        owner_email, owner_token = create_test_user_and_login()
        emails.append(owner_email)

        team_id = create_test_team(
            owner_token,
            "Team To Delete"
        )
        team_ids.append(team_id)

        response = client.delete(
            f"/api/v1/teams/{team_id}",
            headers={"Authorization": f"Bearer {owner_token}"}
        )

        assert response.status_code == 204
        assert response.content == b""

        # Verify team no longer exists
        response = client.get(
            f"/api/v1/teams/{team_id}",
            headers={"Authorization": f"Bearer {owner_token}"}
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(emails, team_ids)

def test_admin_cannot_delete_team():
    emails = []
    team_ids = []

    try:
        owner_email, owner_token = create_test_user_and_login()
        admin_email, admin_token = create_test_user_and_login()

        emails.extend([owner_email, admin_email])

        team_id = create_test_team(owner_token, "Admin Test Team")
        team_ids.append(team_id)

        add_team_membership(admin_email, team_id, "ADMIN")

        response = client.delete(
            f"/api/v1/teams/{team_id}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )

        assert response.status_code == 403

        # Team should still exist
        response = client.get(
            f"/api/v1/teams/{team_id}",
            headers={"Authorization": f"Bearer {owner_token}"}
        )

        assert response.status_code == 200

    finally:
        cleanup_test_data(emails, team_ids)

def test_member_cannot_delete_team():
    emails = []
    team_ids = []

    try:
        owner_email, owner_token = create_test_user_and_login()
        member_email, member_token = create_test_user_and_login()

        emails.extend([owner_email, member_email])

        team_id = create_test_team(owner_token, "Member Test Team")
        team_ids.append(team_id)

        add_team_membership(member_email, team_id, "MEMBER")

        response = client.delete(
            f"/api/v1/teams/{team_id}",
            headers={"Authorization": f"Bearer {member_token}"}
        )

        assert response.status_code == 403

    finally:
        cleanup_test_data(emails, team_ids)

def test_non_member_cannot_delete_team():
    emails = []
    team_ids = []

    try:
        owner_email, owner_token = create_test_user_and_login()
        outsider_email, outsider_token = create_test_user_and_login()

        emails.extend([owner_email, outsider_email])

        team_id = create_test_team(owner_token, "Private Team")
        team_ids.append(team_id)

        response = client.delete(
            f"/api/v1/teams/{team_id}",
            headers={"Authorization": f"Bearer {outsider_token}"}
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(emails, team_ids)

def test_unauthenticated_user_cannot_delete_team():
    emails = []
    team_ids = []

    try:
        owner_email, owner_token = create_test_user_and_login()
        emails.append(owner_email)

        team_id = create_test_team(owner_token, "Protected Team")
        team_ids.append(team_id)

        response = client.delete(
            f"/api/v1/teams/{team_id}"
        )

        assert response.status_code == 401

    finally:
        cleanup_test_data(emails, team_ids)

def test_deleting_team_removes_memberships():
    emails = []
    team_ids = []

    try:
        owner_email, owner_token = create_test_user_and_login()
        member_email, member_token = create_test_user_and_login()

        emails.extend([owner_email, member_email])

        team_id = create_test_team(owner_token, "Cascade Test Team")
        team_ids.append(team_id)

        add_team_membership(member_email, team_id, "MEMBER")

        response = client.delete(
            f"/api/v1/teams/{team_id}",
            headers={"Authorization": f"Bearer {owner_token}"}
        )

        assert response.status_code == 204

        with SessionLocal() as db:
            memberships = db.scalars(
                select(TeamMembership).where(
                    TeamMembership.team_id == team_id
                )
            ).all()

            assert len(memberships) == 0

            # User accounts must remain
            users = db.scalars(
                select(User).where(
                    User.email.in_(emails)
                )
            ).all()

            assert len(users) == 2

    finally:
        cleanup_test_data(emails, team_ids)


def test_team_activity_listing_is_paginated_newest_first():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token, "Activity Test Team")

    try:
        with SessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == owner_email)
            )
            assert user is not None

            activities = [
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="PROJECT",
                    entity_id=101,
                    action="PROJECT_CREATED",
                    activity_metadata={},
                ),
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="TASK",
                    entity_id=201,
                    action="TASK_CREATED",
                    activity_metadata={},
                ),
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="TASK",
                    entity_id=202,
                    action="TASK_UPDATED",
                    activity_metadata={},
                ),
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="TASK",
                    entity_id=203,
                    action="TASK_CREATED",
                    activity_metadata={},
                ),
            ]

            db.add_all(activities)
            db.commit()

            inserted_ids = [activity.id for activity in activities]

        response = client.get(
            f"/api/v1/teams/{team_id}/activities",
            headers={"Authorization": f"Bearer {owner_token}"},
            params={"page": 1, "limit": 2},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert len(data["items"]) == 2
        assert data["total"] == 4
        assert data["page"] == 1
        assert data["limit"] == 2
        assert data["total_pages"] == 2

        returned_ids = [item["id"] for item in data["items"]]

        # Newest first, using ID as the deterministic tie-breaker.
        assert returned_ids == sorted(inserted_ids, reverse=True)[:2]

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_team_activity_can_be_filtered_by_action_and_entity_type():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token, "Activity Filter Team")

    try:
        with SessionLocal() as db:
            user = db.scalar(
                select(User).where(User.email == owner_email)
            )
            assert user is not None

            db.add_all([
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="PROJECT",
                    entity_id=101,
                    action="PROJECT_CREATED",
                    activity_metadata={},
                ),
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="TASK",
                    entity_id=201,
                    action="TASK_CREATED",
                    activity_metadata={},
                ),
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="TASK",
                    entity_id=202,
                    action="TASK_UPDATED",
                    activity_metadata={},
                ),
                Activity(
                    team_id=team_id,
                    actor_id=user.id,
                    entity_type="TASK",
                    entity_id=203,
                    action="TASK_CREATED",
                    activity_metadata={},
                ),
            ])

            db.commit()

        response = client.get(
            f"/api/v1/teams/{team_id}/activities",
            headers={"Authorization": f"Bearer {owner_token}"},
            params={
                "action": "TASK_CREATED",
                "entity_type": "TASK",
            },
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["total"] == 2
        assert data["total_pages"] == 1
        assert len(data["items"]) == 2

        assert all(
            item["action"] == "TASK_CREATED"
            and item["entity_type"] == "TASK"
            for item in data["items"]
        )

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_team_activity_filter_with_no_matches_returns_empty_result():
    owner_email, owner_token = create_test_user_and_login()
    team_id = create_test_team(owner_token, "Empty Activity Filter Team")

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/activities",
            headers={"Authorization": f"Bearer {owner_token}"},
            params={"action": "TASK_DELETED"},
        )

        assert response.status_code == 200, response.text

        data = response.json()

        assert data["items"] == []
        assert data["total"] == 0
        assert data["total_pages"] == 0

    finally:
        cleanup_test_data([owner_email], [team_id])


def test_non_member_cannot_list_team_activities():
    owner_email, owner_token = create_test_user_and_login()
    outsider_email, outsider_token = create_test_user_and_login()

    team_id = create_test_team(owner_token, "Private Activity Team")

    try:
        response = client.get(
            f"/api/v1/teams/{team_id}/activities",
            headers={"Authorization": f"Bearer {outsider_token}"},
        )

        assert response.status_code == 404

    finally:
        cleanup_test_data(
            [owner_email, outsider_email],
            [team_id],
        )


