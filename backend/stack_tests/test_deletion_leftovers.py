from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, bindparam, text
from sqlalchemy.sql.elements import TextClause

from app.db import Database
from stack_tests.api import ApiProcess
from stack_tests.data import FIRST_SITE, SECOND_SITE, seed
from stack_tests.journey import Journey
from stack_tests.leftovers import holders
from stack_tests.people import call, counts

pytestmark = pytest.mark.usefixtures("clean_limits")
FOUND_BEFORE = {
    "auth.users.id",
    "auth.users.email",
    "auth.identities.user_id",
    "auth.identities.identity_data",
    "auth.sessions.user_id",
    "auth.flow_state.user_id",
    "public.chess_accounts.user_id",
    "public.account_ratings.user_id",
    "public.rating_goals.user_id",
    "public.games.user_id",
    "public.analyses.user_id",
    "public.explanations.user_id",
    "public.puzzle_progress.user_id",
    "public.board_vision_progress.user_id",
    "public.sync_jobs.user_id",
    "public.bot_games.user_id",
}
FLOW_ROWS = text("select count(*) from auth.flow_state")
FLOW_ROWS_OF = text(
    "select count(*) from auth.flow_state "
    "where user_id = :id or linking_target_id = :id"
)
LOG_ROWS = text("select count(*) from auth.audit_log_entries")
USER_ROWS = text("select count(*) from auth.users where id = :id")
ADD_FLOW_ROW = text(
    "insert into auth.flow_state "
    "(id, user_id, linking_target_id, provider_type, authentication_method) "
    "values (:id, :user_id, :linking_target_id, 'email', 'recovery')"
)
DROP_FLOW_ROWS = text("delete from auth.flow_state where id in :ids").bindparams(
    bindparam("ids", expanding=True)
)


def number(admin_engine: Engine, statement: TextClause, **params: Any) -> int:
    with admin_engine.connect() as connection:
        return int(connection.execute(statement, params).scalar_one())


@contextmanager
def flow_rows_of(admin_engine: Engine, user_id: UUID) -> Iterator[None]:
    """One row for the user, one linking to the user, and one for nobody."""
    rows = [
        {"id": uuid4(), "user_id": user_id, "linking_target_id": None},
        {"id": uuid4(), "user_id": None, "linking_target_id": user_id},
        {"id": uuid4(), "user_id": None, "linking_target_id": None},
    ]
    with admin_engine.begin() as connection:
        for row in rows:
            connection.execute(ADD_FLOW_ROW, row)
    try:
        yield
    finally:
        with admin_engine.begin() as connection:
            connection.execute(DROP_FLOW_ROWS, {"ids": [row["id"] for row in rows]})


def test_after_deletion_no_column_in_auth_public_or_private_holds_the_users_id_or_email(
    api: ApiProcess,
    database: Database,
    admin_engine: Engine,
    new_journey: Callable[[], Journey],
    new_user: Callable[[], UUID],
) -> None:
    leaving = new_journey().person
    bystander = new_user()
    for user_id in (leaving.user_id, bystander):
        seed(database, user_id, FIRST_SITE)
        seed(database, user_id, SECOND_SITE)
    with flow_rows_of(admin_engine, bystander):
        found = holders(admin_engine, leaving.user_id, leaving.email)
        assert FOUND_BEFORE <= found, FOUND_BEFORE - found
        all_flow_rows = number(admin_engine, FLOW_ROWS)
        leaving_flow_rows = number(admin_engine, FLOW_ROWS_OF, id=leaving.user_id)
        assert leaving_flow_rows >= 2
        staying = counts(admin_engine, bystander)

        response = call(api, "DELETE", "/account", leaving.token)

        assert response.status_code == 200
        assert holders(admin_engine, leaving.user_id, leaving.email) == set()
        assert number(admin_engine, LOG_ROWS) == 0
        assert number(admin_engine, FLOW_ROWS) == all_flow_rows - leaving_flow_rows
        assert number(admin_engine, FLOW_ROWS_OF, id=bystander) == 2
        assert counts(admin_engine, bystander) == staying
        assert number(admin_engine, USER_ROWS, id=bystander) == 1
