from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.db import Database
from scripts.set_app_api_password import local_admin_url, main, set_password
from stack_tests.stack import Stack


@pytest.fixture
def original_password_restored(
    admin_engine: Engine, stack: Stack, database_url: str
) -> Iterator[None]:
    original = make_url(database_url).password
    assert original is not None
    yield
    set_password(local_admin_url(stack.db_url), original)


def env_url(env_file: Path) -> str:
    [line] = [
        line
        for line in env_file.read_text().splitlines()
        if line.startswith("DATABASE_URL=")
    ]
    return line.removeprefix("DATABASE_URL=")


def user_role_of(url: str) -> str:
    database = Database(url)
    try:
        with database.transaction(uuid4()) as session:
            return str(session.execute(text("select current_user")).scalar_one())
    finally:
        database.dispose()


@pytest.mark.usefixtures("original_password_restored")
def test_the_script_gives_a_working_login_and_a_new_password_each_run(
    stack: Stack, tmp_path: Path
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("KEEP=1\n")
    args = ["--env-file", str(env_file), "--admin-url", stack.db_url]

    assert main(args) == 0
    first = env_url(env_file)
    assert main(args) == 0
    second = env_url(env_file)

    assert user_role_of(second) == "authenticated"
    assert make_url(first).password != make_url(second).password
    with pytest.raises(DBAPIError):
        user_role_of(first)
    assert env_file.read_text().startswith("KEEP=1\n")
    assert make_url(second).username == "app_api"


@pytest.mark.usefixtures("original_password_restored")
def test_the_script_works_again_after_the_role_has_lost_its_password(
    admin_engine: Engine, stack: Stack, tmp_path: Path
) -> None:
    with admin_engine.begin() as connection:
        connection.execute(text("alter role app_api with password null"))
    env_file = tmp_path / ".env"

    assert main(["--env-file", str(env_file), "--admin-url", stack.db_url]) == 0

    assert user_role_of(env_url(env_file)) == "authenticated"


@pytest.mark.usefixtures("original_password_restored")
def test_a_dry_run_tries_the_change_and_leaves_the_password_alone(
    stack: Stack, database_url: str
) -> None:
    set_password(local_admin_url(stack.db_url), uuid4().hex, dry_run=True)

    assert user_role_of(database_url) == "authenticated"
