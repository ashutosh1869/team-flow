from sqlalchemy import select

from app.db.session import SessionLocal
from app.db.models import Team


def test_team_persistence():

    # First session: create a team
    with SessionLocal() as db:

        team = Team(name="Persistence Test Team")

        db.add(team)
        db.commit()
        db.refresh(team)

        team_id = team.id

    # First session is now closed.

    # Second session: retrieve the team
    with SessionLocal() as db:

        statement = select(Team).where(
            Team.id == team_id
        )

        saved_team = db.scalar(statement)

        assert saved_team is not None
        assert saved_team.name == "Persistence Test Team"