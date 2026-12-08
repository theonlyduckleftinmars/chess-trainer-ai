from pathlib import Path

MIGRATIONS = sorted(
    (Path(__file__).resolve().parents[2] / "supabase" / "migrations").glob("*.sql")
)


def test_no_migration_sets_a_password_or_a_key() -> None:
    for path in MIGRATIONS:
        sql = path.read_text().lower()
        assert "password" not in sql, path.name
        assert "secret" not in sql, path.name


def test_the_first_migration_starts_with_the_four_default_privilege_revokes() -> None:
    statements = [
        line for line in MIGRATIONS[0].read_text().splitlines() if line.strip()
    ][:4]

    assert [s.split(" revoke ")[1].split(" from ")[0] for s in statements] == [
        "all on tables",
        "all on sequences",
        "all on functions",
        "execute on functions",
    ]
    assert all(
        s.startswith("alter default privileges for role postgres") for s in statements
    )
