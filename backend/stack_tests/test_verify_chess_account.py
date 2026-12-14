from datetime import datetime
from uuid import UUID

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from app.db import Database
from stack_tests.data import (
    INSUFFICIENT_PRIVILEGE,
    SECOND_SITE,
    UNIQUE_VIOLATION,
    pg_error,
)
from stack_tests.sched_helpers import Users, link

FUNCTION = "private.verify_chess_account(text,text)"
VERIFY = text("select private.verify_chess_account(:site, :username)")
ACL_OF_FUNCTION = text("""
    select a.privilege_type, coalesce(r.rolname, 'PUBLIC')
    from pg_proc p
    cross join lateral aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
    left join pg_roles r on r.oid = a.grantee
    where p.oid = cast(:function as regprocedure) and a.grantee <> p.proowner
""")
OTHER_ROLES = ("anon", "service_role", "app_api")


def verify(database: Database, user_id: UUID, site: str, username: str) -> bool:
    with database.transaction(user_id) as session:
        return bool(
            session.execute(VERIFY, {"site": site, "username": username}).scalar_one()
        )


def verified_at(admin_engine: Engine, user_id: UUID, site: str) -> datetime | None:
    with admin_engine.connect() as connection:
        found: datetime | None = connection.execute(
            text(
                "select verified_at from public.chess_accounts "
                "where user_id = :user_id and site = :site"
            ),
            {"user_id": user_id, "site": site},
        ).scalar_one()
    return found


def test_the_function_is_the_pinned_security_definer_with_an_empty_search_path(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        row = connection.execute(
            text("""
                select p.proowner::regrole::text, p.prosecdef, p.proconfig,
                    p.provolatile, l.lanname, p.proretset, p.pronargs,
                    pg_get_function_arguments(p.oid), pg_get_function_result(p.oid),
                    p.prokind
                from pg_proc p join pg_language l on l.oid = p.prolang
                where p.oid = cast(:function as regprocedure)
            """),
            {"function": FUNCTION},
        ).one()

    assert tuple(row) == (
        "postgres",
        True,
        ['search_path=""'],
        "v",
        "sql",
        False,
        2,
        "site text, username text",
        "boolean",
        "f",
    )


def test_only_authenticated_can_run_it(admin_engine: Engine) -> None:
    with admin_engine.connect() as connection:
        grants = connection.execute(ACL_OF_FUNCTION, {"function": FUNCTION}).all()
        held = {
            role: connection.execute(
                text(
                    "select has_function_privilege(:role, "
                    "cast(:function as regprocedure), 'execute')"
                ),
                {"role": role, "function": FUNCTION},
            ).scalar_one()
            for role in ("authenticated", *OTHER_ROLES)
        }

    assert [tuple(row) for row in grants] == [("EXECUTE", "authenticated")]
    assert held == {
        "authenticated": True,
        "anon": False,
        "service_role": False,
        "app_api": False,
    }


@pytest.mark.parametrize("role", ["anon", "service_role"])
def test_a_role_that_may_not_run_it_is_refused(admin_engine: Engine, role: str) -> None:
    with (
        pytest.raises(DBAPIError) as caught,
        admin_engine.connect() as connection,
    ):
        connection.execute(text(f"set local role {role}"))
        connection.execute(VERIFY, {"site": "lichess", "username": "someone"})

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE


def test_with_no_signed_in_user_it_changes_nothing(
    admin_engine: Engine, users: Users
) -> None:
    [user] = users(1)
    link(admin_engine, user, SECOND_SITE, username="nobody_signed", verified=False)

    with admin_engine.connect() as connection:
        connection.execute(text("set local role authenticated"))
        marked = connection.execute(
            VERIFY, {"site": SECOND_SITE, "username": "nobody_signed"}
        ).scalar_one()
        connection.rollback()

    assert marked is False
    assert verified_at(admin_engine, user, SECOND_SITE) is None


def test_authenticated_has_no_privilege_on_verified_at_and_none_to_update_username(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        held = connection.execute(
            text("""
                select
                    has_column_privilege('authenticated', 'public.chess_accounts',
                        'verified_at', 'insert'),
                    has_column_privilege('authenticated', 'public.chess_accounts',
                        'verified_at', 'update'),
                    has_column_privilege('authenticated', 'public.chess_accounts',
                        'verified_at', 'select'),
                    has_column_privilege('authenticated', 'public.chess_accounts',
                        'username', 'update'),
                    has_column_privilege('authenticated', 'public.chess_accounts',
                        'username', 'insert'),
                    has_column_privilege('authenticated', 'public.chess_accounts',
                        'site', 'insert'),
                    has_column_privilege('authenticated', 'public.chess_accounts',
                        'user_id', 'insert')
            """)
        ).one()

    assert tuple(held) == (False, False, True, False, True, True, True)


@pytest.mark.parametrize(
    "statement",
    [
        "update public.chess_accounts set verified_at = now()",
        "update public.chess_accounts set verified_at = null",
        "update public.chess_accounts set username = 'someone_else'",
        "insert into public.chess_accounts (user_id, site, username, verified_at) "
        "values (auth.uid(), 'chesscom', 'forged_name', now())",
    ],
)
def test_direct_sql_as_the_user_cannot_set_verified_at_or_rename(
    database: Database, admin_engine: Engine, users: Users, statement: str
) -> None:
    [user] = users(1)
    link(admin_engine, user, SECOND_SITE, verified=False)

    with (
        pytest.raises(DBAPIError) as caught,
        database.transaction(user) as session,
    ):
        session.execute(text(statement))

    assert pg_error(caught.value)["C"] == INSUFFICIENT_PRIVILEGE
    assert verified_at(admin_engine, user, SECOND_SITE) is None


def test_a_user_can_still_link_with_the_three_granted_columns(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    [user] = users(1)

    with database.transaction(user) as session:
        session.execute(
            text(
                "insert into public.chess_accounts (user_id, site, username) "
                "values (:user_id, 'lichess', 'plain_link')"
            ),
            {"user_id": user},
        )

    assert verified_at(admin_engine, user, SECOND_SITE) is None


def test_a_user_verifies_their_own_row_only_when_site_and_name_match(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    a, b = users(2)
    link(admin_engine, a, SECOND_SITE, username="alice_one", verified=False)
    link(admin_engine, b, SECOND_SITE, username="bobby_one", verified=False)

    assert verify(database, a, SECOND_SITE, "bobby_one") is False
    assert verify(database, a, SECOND_SITE, "nobody_here") is False
    assert verify(database, a, "chesscom", "alice_one") is False
    assert verified_at(admin_engine, a, SECOND_SITE) is None
    assert verified_at(admin_engine, b, SECOND_SITE) is None

    assert verify(database, a, SECOND_SITE, "alice_one") is True

    assert verified_at(admin_engine, a, SECOND_SITE) is not None
    assert verified_at(admin_engine, b, SECOND_SITE) is None


def test_user_b_cannot_verify_user_as_row_by_naming_it(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    a, b = users(2)
    link(admin_engine, a, SECOND_SITE, username="alice_two", verified=False)

    assert verify(database, b, SECOND_SITE, "alice_two") is False

    assert verified_at(admin_engine, a, SECOND_SITE) is None


def test_a_second_user_cannot_verify_an_account_someone_else_verified(
    database: Database, admin_engine: Engine, users: Users
) -> None:
    a, b = users(2)
    link(admin_engine, a, SECOND_SITE, username="shared_name", verified=False)
    link(admin_engine, b, SECOND_SITE, username="shared_name", verified=False)
    assert verify(database, a, SECOND_SITE, "shared_name") is True

    with pytest.raises(DBAPIError) as caught:
        verify(database, b, SECOND_SITE, "shared_name")

    assert pg_error(caught.value)["C"] == UNIQUE_VIOLATION
    assert verified_at(admin_engine, b, SECOND_SITE) is None


def test_the_unique_index_covers_only_verified_rows_of_one_site_and_name(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        definition = connection.execute(
            text(
                "select indexdef from pg_indexes where schemaname = 'public' "
                "and indexname = 'chess_accounts_verified_owner_idx'"
            )
        ).scalar_one()

    assert definition.startswith("CREATE UNIQUE INDEX")
    assert "(site, username)" in definition
    assert "WHERE (verified_at IS NOT NULL)" in definition
