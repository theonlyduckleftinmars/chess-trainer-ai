import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from stack_tests.data import INSUFFICIENT_PRIVILEGE, pg_error

FUNCTION = "sched.due_auto_syncs(integer)"
OTHER_ROLES = ("authenticated", "anon", "service_role")

ACL_OF_FUNCTION = text("""
    select a.privilege_type, coalesce(r.rolname, 'PUBLIC')
    from pg_proc p
    cross join lateral aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
    left join pg_roles r on r.oid = a.grantee
    where p.oid = cast(:function as regprocedure) and a.grantee <> p.proowner
""")
ACL_OF_SCHEMA = text("""
    select a.privilege_type, coalesce(r.rolname, 'PUBLIC')
    from pg_namespace n
    cross join lateral aclexplode(coalesce(n.nspacl, acldefault('n', n.nspowner))) a
    left join pg_roles r on r.oid = a.grantee
    where n.nspname = 'sched' and a.grantee <> n.nspowner
""")


def test_the_sched_schema_holds_one_function_and_nothing_else(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        functions = (
            connection.execute(
                text("""
                    select p.oid::regprocedure::text from pg_proc p
                    join pg_namespace n on n.oid = p.pronamespace
                    where n.nspname = 'sched'
                """)
            )
            .scalars()
            .all()
        )
        relations_and_types = connection.execute(
            text("""
                select count(*) from (
                    select c.oid from pg_class c
                    join pg_namespace n on n.oid = c.relnamespace
                    where n.nspname = 'sched'
                    union all
                    select t.oid from pg_type t
                    join pg_namespace n on n.oid = t.typnamespace
                    where n.nspname = 'sched' and t.typrelid = 0
                ) found
            """)
        ).scalar_one()
        owner = connection.execute(
            text(
                "select nspowner::regrole::text from pg_namespace "
                "where nspname = 'sched'"
            )
        ).scalar_one()

    assert functions == [FUNCTION]
    assert relations_and_types == 0
    assert owner == "postgres"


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
        "s",
        "sql",
        True,
        1,
        "max_rows integer",
        "TABLE(user_id uuid, site text)",
        "f",
    )


def test_the_only_grantee_of_the_schema_and_of_the_function_is_app_api(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        schema = connection.execute(ACL_OF_SCHEMA).all()
        function = connection.execute(ACL_OF_FUNCTION, {"function": FUNCTION}).all()

    assert [tuple(row) for row in schema] == [("USAGE", "app_api")]
    assert [tuple(row) for row in function] == [("EXECUTE", "app_api")]


def test_no_other_role_can_use_the_schema_or_run_the_function(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        held = {
            role: tuple(
                connection.execute(
                    text("""
                        select has_schema_privilege(:role, 'sched', 'usage'),
                            has_schema_privilege(:role, 'sched', 'create'),
                            has_function_privilege(:role,
                                cast(:function as regprocedure), 'execute')
                    """),
                    {"role": role, "function": FUNCTION},
                ).one()
            )
            for role in (*OTHER_ROLES, "app_api")
        }

    assert held == {
        "authenticated": (False, False, False),
        "anon": (False, False, False),
        "service_role": (False, False, False),
        "app_api": (True, False, True),
    }


@pytest.mark.parametrize("role", OTHER_ROLES)
def test_a_role_that_is_given_the_schema_still_cannot_run_the_function(
    admin_engine: Engine, role: str
) -> None:
    with (
        pytest.raises(DBAPIError) as caught,
        admin_engine.connect() as connection,
    ):
        connection.execute(text(f"grant usage on schema sched to {role}"))
        connection.execute(text(f"set local role {role}"))
        connection.execute(text("select * from sched.due_auto_syncs(1)"))

    error = pg_error(caught.value)
    assert error["C"] == INSUFFICIENT_PRIVILEGE
    assert "permission denied for function due_auto_syncs" in error["M"]
