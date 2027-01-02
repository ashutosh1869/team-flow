from contextlib import contextmanager

import pytest
from sqlalchemy import event

from app.db.session import engine


@pytest.fixture
def query_counter():

    @contextmanager
    def count_queries():
        statements = []

        def before_cursor_execute(
            conn,
            cursor,
            statement,
            parameters,
            context,
            executemany,
        ):
            statements.append(statement)

        event.listen(
            engine,
            "before_cursor_execute",
            before_cursor_execute,
        )

        try:
            yield statements
        finally:
            event.remove(
                engine,
                "before_cursor_execute",
                before_cursor_execute,
            )

    return count_queries