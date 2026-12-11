from sqlalchemy import text

IN_SCHEMA = "join pg_namespace n on n.oid = c.relnamespace"
# (kind, name, source, acl): every catalog that holds an ACL
SOURCES = (
    ("schema", "n.nspname::text", "pg_namespace n", "n.nspacl"),
    (
        "relation",
        "n.nspname || '.' || c.relname",
        f"pg_class c {IN_SCHEMA}",
        "c.relacl",
    ),
    (
        "column",
        "n.nspname || '.' || c.relname || '.' || t.attname",
        f"pg_attribute t join pg_class c on c.oid = t.attrelid {IN_SCHEMA}",
        "t.attacl",
    ),
    ("function", "p.oid::regprocedure::text", "pg_proc p", "p.proacl"),
    ("type", "t.oid::regtype::text", "pg_type t", "t.typacl"),
    ("language", "l.lanname::text", "pg_language l", "l.lanacl"),
    ("database", "d.datname::text", "pg_database d", "d.datacl"),
    ("wrapper", "f.fdwname::text", "pg_foreign_data_wrapper f", "f.fdwacl"),
    ("server", "s.srvname::text", "pg_foreign_server s", "s.srvacl"),
    ("tablespace", "s.spcname::text", "pg_tablespace s", "s.spcacl"),
    ("large object", "l.oid::text", "pg_largeobject_metadata l", "l.lomacl"),
    ("parameter", "p.parname::text", "pg_parameter_acl p", "p.paracl"),
    (
        "default",
        "coalesce(n.nspname, '*') || ' ' || d.defaclrole::regrole::text"
        " || ' ' || d.defaclobjtype::text",
        "pg_default_acl d left join pg_namespace n on n.oid = d.defaclnamespace",
        "d.defaclacl",
    ),
)

# Every ACL entry that names the role itself as the grantee, in any catalog. What the
# role gets from PUBLIC or through a membership is not in it, so "grants of its own"
# is this list and not has_*_privilege
GRANTS_OF_ROLE = text(
    "with me as (select oid from pg_roles where rolname = :role) "  # noqa: S608
    + " union all ".join(
        f"select '{kind}', {name}, a.privilege_type::text from {source} "  # noqa: S608
        f"cross join lateral aclexplode({acl}) a, me where a.grantee = me.oid"
        for kind, name, source, acl in SOURCES
    )
    + " order by 1, 2, 3"
)
