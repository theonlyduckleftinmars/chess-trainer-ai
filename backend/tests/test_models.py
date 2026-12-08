import re
from pathlib import Path

from app.models import Base

MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"


def test_there_is_a_model_for_every_table_the_migrations_create() -> None:
    sql = "\n".join(path.read_text() for path in sorted(MIGRATIONS.glob("*.sql")))

    created = set(re.findall(r"create table public\.(\w+)", sql))

    assert created == set(Base.metadata.tables)


def test_every_table_belongs_to_a_user() -> None:
    for table in Base.metadata.tables.values():
        assert "user_id" in table.columns, table.name
