from uuid import UUID

from sqlalchemy import Engine, Text, cast, column, literal, or_, select, text
from sqlalchemy import table as sql_table

COLUMNS = text("""
    select n.nspname, c.relname, a.attname
    from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    join pg_attribute a on a.attrelid = c.oid
    where n.nspname in ('auth', 'public', 'private')
        and c.relkind in ('r', 'p', 'm')
        and a.attnum > 0 and not a.attisdropped
    order by n.nspname, c.relname, a.attnum
""")


def holders(engine: Engine, user_id: UUID, email: str) -> set[str]:
    """Every column in auth, public and private whose text, or JSON, holds the ID or
    the email of the user, named as schema.table.column."""
    needles = (str(user_id), email)
    found: set[str] = set()
    with engine.connect() as connection:
        for schema, name, field in connection.execute(COLUMNS).all():
            source = sql_table(name, column(field), schema=schema)
            value = cast(source.c[field], Text)
            hit = or_(*(value.icontains(needle, autoescape=True) for needle in needles))
            probe = select(literal(1)).select_from(source).where(hit).limit(1)
            if connection.execute(probe).first() is not None:
                found.add(f"{schema}.{name}.{field}")
    return found
