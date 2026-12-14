from sqlalchemy import Engine, bindparam, text

from stack_tests.acl import GRANTS_OF_ROLE
from stack_tests.data import DELETABLE, INSERTABLE_COLUMNS, TABLES, UPDATABLE_COLUMNS

EXPECTED_POLICY_EXPRESSION = "(( SELECT auth.uid() AS uid) = user_id)"
APP_API = "app_api"
SCHEDULER_GRANTS = [
    ("function", "sched.due_auto_syncs(integer)", "EXECUTE"),
    ("schema", "sched", "USAGE"),
]

RELATIONS_IN_PUBLIC = text("""
    select c.relname
    from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm', 'f')
""")

GRANTS_IN_SCHEMA = text("""
    select g.name, g.privilege, coalesce(r.rolname, 'PUBLIC') as grantee
    from (
        select c.relname as name, a.privilege_type as privilege, a.grantee
        from pg_class c
        join pg_namespace n on n.oid = c.relnamespace
        cross join lateral aclexplode(coalesce(c.relacl, acldefault(
            (case when c.relkind = 'S' then 's' else 'r' end)::"char", c.relowner
        ))) a
        where n.nspname = :schema
        union all
        select c.relname || '.' || t.attname, a.privilege_type, a.grantee
        from pg_class c
        join pg_namespace n on n.oid = c.relnamespace
        join pg_attribute t on t.attrelid = c.oid
        cross join lateral aclexplode(t.attacl) a
        where n.nspname = :schema
        union all
        select p.proname, a.privilege_type, a.grantee
        from pg_proc p
        join pg_namespace n on n.oid = p.pronamespace
        cross join lateral aclexplode(
            coalesce(p.proacl, acldefault('f', p.proowner))
        ) a
        where n.nspname = :schema
    ) g
    left join pg_roles r on r.oid = g.grantee
    where g.grantee = 0 or r.rolname in :roles
""").bindparams(bindparam("roles", expanding=True))

AUTHENTICATED_PRIVILEGES = text("""
    select c.relname,
        has_table_privilege('authenticated', c.oid, 'select'),
        has_table_privilege('authenticated', c.oid, 'insert'),
        has_table_privilege('authenticated', c.oid, 'update'),
        has_table_privilege('authenticated', c.oid, 'delete'),
        has_table_privilege('authenticated', c.oid, 'truncate'),
        has_table_privilege('authenticated', c.oid, 'trigger'),
        has_any_column_privilege('authenticated', c.oid, 'references'),
        array(
            select a.attname::text from pg_attribute a
            where a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped
            and has_column_privilege('authenticated', c.oid, a.attnum, 'update')
        ),
        array(
            select a.attname::text from pg_attribute a
            where a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped
            and has_column_privilege('authenticated', c.oid, a.attnum, 'insert')
        )
    from pg_class c join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind in ('r', 'p')
""")


def test_the_tables_in_public_are_the_ones_the_tests_know(admin_engine: Engine) -> None:
    with admin_engine.connect() as connection:
        found = connection.execute(RELATIONS_IN_PUBLIC).scalars().all()

    assert sorted(found) == sorted(TABLES), (
        "A relation was added or removed. Add it to stack_tests/data.py and "
        "decide its grants and policies."
    )


def test_every_table_has_row_level_security_on_and_a_policy(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        rows = connection.execute(
            text("""
                select c.relname, c.relrowsecurity,
                    (select count(*) from pg_policy p where p.polrelid = c.oid)
                from pg_class c join pg_namespace n on n.oid = c.relnamespace
                where n.nspname = 'public' and c.relkind in ('r', 'p')
            """)
        ).all()

    assert len(rows) == len(TABLES)
    for name, row_security, policies in rows:
        assert row_security is True, f"{name} has Row Level Security off"
        assert policies >= 1, f"{name} has no policy"


def test_every_policy_is_for_authenticated_and_checks_the_user(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        rows = connection.execute(
            text("""
                select tablename, policyname, cmd, roles, permissive, qual, with_check
                from pg_policies where schemaname = 'public'
            """)
        ).all()

    commands: dict[str, set[str]] = {}
    for table, name, command, roles, permissive, using, check in rows:
        assert roles == ["authenticated"], f"{name} applies to {roles}"
        assert permissive == "PERMISSIVE", name
        if command in ("SELECT", "UPDATE", "DELETE"):
            assert using == EXPECTED_POLICY_EXPRESSION, f"{name} uses {using}"
        if command in ("INSERT", "UPDATE"):
            assert check == EXPECTED_POLICY_EXPRESSION, f"{name} checks {check}"
        commands.setdefault(table, set()).add(command)
    for table in TABLES:
        expected = {"SELECT", "INSERT"}
        if UPDATABLE_COLUMNS[table]:
            expected.add("UPDATE")
        if table in DELETABLE:
            expected.add("DELETE")
        assert commands.get(table) == expected, table


def test_every_table_has_a_user_id_that_cascades_from_auth_users(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        rows = connection.execute(
            text("""
                select c.relname, a.atttypid::regtype::text, a.attnotnull,
                    (select count(*) from pg_constraint k
                     where k.conrelid = c.oid and k.contype = 'f'
                     and k.conkey = array[a.attnum]
                     and k.confrelid = 'auth.users'::regclass
                     and k.confkey = (
                         select array[attnum] from pg_attribute
                         where attrelid = 'auth.users'::regclass and attname = 'id')
                     and k.confdeltype = 'c')
                from pg_class c
                join pg_namespace n on n.oid = c.relnamespace
                join pg_attribute a on a.attrelid = c.oid and a.attname = 'user_id'
                where n.nspname = 'public' and c.relkind in ('r', 'p')
            """)
        ).all()

    assert sorted(tuple(row) for row in rows) == sorted(
        (table, "uuid", True, 1) for table in TABLES
    )


def test_nothing_in_public_is_granted_to_anon_or_public(admin_engine: Engine) -> None:
    with admin_engine.connect() as connection:
        grants = connection.execute(
            GRANTS_IN_SCHEMA, {"schema": "public", "roles": ["anon"]}
        ).all()

    assert grants == []


def test_service_role_and_anon_and_public_hold_nothing_on_the_board_vision_table(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        grants = connection.execute(
            GRANTS_IN_SCHEMA,
            {"schema": "public", "roles": ["anon", "service_role"]},
        ).all()
        held = (
            connection.execute(
                text("""
                select has_table_privilege(r.rolname, 'public.board_vision_progress',
                        'select, insert, update, delete, truncate, references, trigger')
                    or has_any_column_privilege(r.rolname,
                        'public.board_vision_progress',
                        'select, insert, update, references')
                from pg_roles r where r.rolname in ('anon', 'service_role')
            """)
            )
            .scalars()
            .all()
        )

    assert [g for g in grants if g.name.startswith("board_vision_progress")] == []
    assert held == [False, False]


def test_authenticated_holds_exactly_the_planned_grants(admin_engine: Engine) -> None:
    with admin_engine.connect() as connection:
        rows = connection.execute(AUTHENTICATED_PRIVILEGES).all()

    held = {name: tuple(rest) for name, *rest in rows}
    assert sorted(held) == sorted(TABLES)
    for table, (
        select,
        insert,
        update,
        delete,
        truncate,
        trigger,
        refs,
        columns,
        insertable,
    ) in held.items():
        assert (select, insert, update, delete) == (
            True,
            table not in INSERTABLE_COLUMNS,
            False,
            table in DELETABLE,
        )
        if table in INSERTABLE_COLUMNS:
            assert set(insertable) == INSERTABLE_COLUMNS[table], table
        assert (truncate, trigger, refs) == (False, False, False), table
        assert set(columns) == UPDATABLE_COLUMNS[table], table


def test_a_new_table_sequence_or_function_starts_with_no_grants(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        for statement in (
            "create table public.grant_probe (id integer)",
            "create sequence public.grant_probe_seq",
            "create function public.grant_probe_fn() returns integer "
            "language sql as 'select 1'",
            "create schema grant_probe_schema",
            "create function grant_probe_schema.grant_probe_fn() returns integer "
            "language sql as 'select 1'",
        ):
            connection.execute(text(statement))
        try:
            grants = [
                grant
                for schema in ("public", "grant_probe_schema")
                for grant in connection.execute(
                    GRANTS_IN_SCHEMA,
                    {
                        "schema": schema,
                        "roles": ["anon", "authenticated", "service_role"],
                    },
                )
                if grant.name.startswith("grant_probe")
            ]
        finally:
            connection.rollback()

    assert grants == []


def test_app_api_cannot_bypass_row_level_security_and_owns_nothing(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        attributes = connection.execute(
            text("""
                select rolsuper, rolbypassrls, rolinherit, rolcreaterole,
                    rolcreatedb, rolreplication, rolcanlogin
                from pg_roles where rolname = :role
            """),
            {"role": APP_API},
        ).one()
        owned = connection.execute(
            text("""
                select count(*) from pg_shdepend
                where refclassid = 'pg_authid'::regclass and deptype = 'o'
                and refobjid = (select oid from pg_roles where rolname = :role)
            """),
            {"role": APP_API},
        ).scalar_one()

    assert tuple(attributes) == (False, False, False, False, False, False, True)
    assert owned == 0


def test_app_api_is_a_member_of_authenticated_only_and_does_not_inherit_it(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        memberships = connection.execute(
            text("""
                select r.rolname, m.inherit_option, m.set_option
                from pg_auth_members m join pg_roles r on r.oid = m.roleid
                where m.member = (select oid from pg_roles where rolname = :role)
            """),
            {"role": APP_API},
        ).all()

    assert [tuple(row) for row in memberships] == [("authenticated", False, True)]


def test_app_api_holds_no_grants_of_its_own(admin_engine: Engine) -> None:
    with admin_engine.connect() as connection:
        granted = [
            tuple(row) for row in connection.execute(GRANTS_OF_ROLE, {"role": APP_API})
        ]
        held = (
            connection.execute(
                text("""
                select c.relname from pg_class c
                join pg_namespace n on n.oid = c.relnamespace
                where n.nspname = 'public'
                and c.relkind in ('r', 'p', 'v', 'm', 'f', 'S')
                and (has_table_privilege(:role, c.oid,
                        'select, insert, update, delete, truncate, references, trigger')
                    or has_any_column_privilege(:role, c.oid,
                        'select, insert, update, references'))
            """),
                {"role": APP_API},
            )
            .scalars()
            .all()
        )
        schema = connection.execute(
            text("""
                select has_schema_privilege(:role, 'private', 'usage'),
                    has_schema_privilege(:role, 'public', 'create'),
                    has_function_privilege(:role, 'private.delete_my_account()',
                        'execute'),
                    has_function_privilege(:role, 'private.discard_auth_log_row()',
                        'execute')
            """),
            {"role": APP_API},
        ).one()

    assert granted == SCHEDULER_GRANTS
    assert held == []
    assert tuple(schema) == (False, False, False, False)


def test_the_deletion_and_log_functions_are_the_only_ones_and_deletion_is_locked_down(
    admin_engine: Engine,
) -> None:
    with admin_engine.connect() as connection:
        functions = (
            connection.execute(
                text("""
                select n.nspname || '.' || p.proname from pg_proc p
                join pg_namespace n on n.oid = p.pronamespace
                where n.nspname in ('public', 'private')
                order by 1
            """)
            )
            .scalars()
            .all()
        )
        function = connection.execute(
            text("""
                select prosecdef, proconfig, pronargs, proowner::regrole::text
                from pg_proc where oid = 'private.delete_my_account()'::regprocedure
            """)
        ).one()
        execute_by = {
            role: tuple(
                connection.execute(
                    text("""
                        select has_function_privilege(:role,
                                'private.delete_my_account()', 'execute'),
                            has_schema_privilege(:role, 'private', 'usage')
                    """),
                    {"role": role},
                ).one()
            )
            for role in ("authenticated", "anon", "service_role")
        }
        private_grants = connection.execute(
            GRANTS_IN_SCHEMA, {"schema": "private", "roles": ["anon"]}
        ).all()
        schema_grants = connection.execute(
            text("""
                select a.privilege_type, coalesce(r.rolname, 'PUBLIC')
                from pg_namespace n
                cross join lateral aclexplode(n.nspacl) a
                left join pg_roles r on r.oid = a.grantee
                where n.nspname = 'private' and a.grantee <> n.nspowner
            """)
        ).all()

    assert functions == [
        "private.delete_my_account",
        "private.discard_auth_log_row",
        "private.verify_chess_account",
    ]
    assert tuple(function) == (True, ['search_path=""'], 0, "postgres")
    assert execute_by == {
        "authenticated": (True, True),
        "anon": (False, False),
        "service_role": (False, False),
    }
    assert private_grants == []
    assert [tuple(row) for row in schema_grants] == [("USAGE", "authenticated")]


def test_no_table_is_published_to_realtime(admin_engine: Engine) -> None:
    with admin_engine.connect() as connection:
        published = (
            connection.execute(
                text("select schemaname || '.' || tablename from pg_publication_tables")
            )
            .scalars()
            .all()
        )
        all_tables = (
            connection.execute(
                text("select pubname from pg_publication where puballtables")
            )
            .scalars()
            .all()
        )

    assert published == []
    assert all_tables == []
