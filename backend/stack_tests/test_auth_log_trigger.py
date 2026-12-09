from collections.abc import Callable

from sqlalchemy import Engine, text

from stack_tests.journey import Journey

FUNCTION = "private.discard_auth_log_row()"
AUTH_ROLE = "supabase_auth_admin"
TRIGGER = text("""
    select t.tgname, t.tgtype & 1 = 1, t.tgtype & 2 = 2, t.tgtype & 4 = 4,
        t.tgtype & (8 | 16 | 32 | 64) = 0, t.tgenabled::text,
        t.tgfoid::regprocedure::text
    from pg_trigger t
    where t.tgrelid = 'auth.audit_log_entries'::regclass and not t.tgisinternal
""")
FUNCTION_ROW = text("""
    select prosecdef, proconfig, pronargs, proowner::regrole::text,
        prorettype::regtype::text
    from pg_proc where oid = 'private.discard_auth_log_row()'::regprocedure
""")
GRANTEES = text("""
    select coalesce(r.rolname, 'PUBLIC')
    from pg_proc p
    cross join lateral aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a
    left join pg_roles r on r.oid = a.grantee
    where p.oid = 'private.discard_auth_log_row()'::regprocedure
""")
EXECUTORS = text("""
    select rolname from pg_roles
    where not rolsuper and has_function_privilege(oid, :function, 'execute')
""")
CAN_EXECUTE = text("select has_function_privilege(:role, :function, 'execute')")
INSERT_LOG_ROW = text(
    "insert into auth.audit_log_entries (instance_id, id, payload, created_at) "
    "values (gen_random_uuid(), gen_random_uuid(), cast(:payload as json), now())"
)
LOG_ROWS = text("select count(*) from auth.audit_log_entries")


def test_one_trigger_on_the_auth_log_runs_before_each_insert_and_nothing_else(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        triggers = connection.execute(TRIGGER).all()

    assert [tuple(row) for row in triggers] == [
        ("discard_auth_log_rows", True, True, True, True, "O", FUNCTION)
    ]


def test_the_log_function_returns_nothing_and_belongs_to_the_owner_alone(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        function = connection.execute(FUNCTION_ROW).one()
        grantees = set(connection.execute(GRANTEES).scalars())
        executors = set(connection.execute(EXECUTORS, {"function": FUNCTION}).scalars())
        usable_by = {
            role: connection.execute(
                CAN_EXECUTE, {"role": role, "function": FUNCTION}
            ).scalar_one()
            for role in ("anon", "authenticated", "service_role", "app_api")
        }

    assert tuple(function) == (
        False,
        ['search_path=""'],
        0,
        "postgres",
        "trigger",
    )
    assert grantees <= {"postgres", AUTH_ROLE}, grantees
    assert executors <= {"postgres", AUTH_ROLE}, executors
    assert usable_by == dict.fromkeys(usable_by, False)


def test_a_row_written_to_the_auth_log_by_anyone_is_never_stored(
    admin_engine: Engine,
) -> None:
    payload = '{"actor_username": "someone@example.com"}'

    with admin_engine.begin() as connection:
        written = connection.execute(INSERT_LOG_ROW, {"payload": payload})

        assert written.rowcount == 0
        assert connection.execute(LOG_ROWS).scalar_one() == 0


def test_sign_up_confirm_sign_in_refresh_reset_and_sign_out_work_and_log_nothing(
    admin_engine: Engine, new_journey: Callable[[], Journey]
) -> None:
    journey = new_journey()

    refused = {name: journey.replies[name] for name in journey.refused()}
    assert refused == {}
    assert list(journey.replies) == [
        "sign_up",
        "confirm",
        "sign_in",
        "refresh",
        "reset_request",
        "reset_link",
        "new_password",
        "sign_in_with_new_password",
        "second_sign_in",
        "sign_out",
    ]
    with admin_engine.connect() as connection:
        assert connection.execute(LOG_ROWS).scalar_one() == 0
