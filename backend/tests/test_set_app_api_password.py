import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.engine import URL

from app.db import DatabaseConfigError
from scripts import set_app_api_password as script
from scripts.set_app_api_password import (
    SetupError,
    local_admin_url,
    main,
    read_admin_url,
    with_database_url,
    write_private,
)

LOCAL_ADMIN = "postgresql://postgres:admin-pw@127.0.0.1:54322/postgres"


@pytest.fixture
def recorded_passwords(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    passwords: list[str] = []
    monkeypatch.setattr(
        script, "set_password", lambda admin, password: passwords.append(password)
    )
    return passwords


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_local_hosts_are_accepted_and_the_pg8000_driver_is_set(host: str) -> None:
    url = local_admin_url(f"postgresql://postgres:pw@{host}:54322/postgres")

    assert url.drivername == "postgresql+pg8000"
    assert (url.host, url.port, url.database) == (host, 54322, "postgres")


@pytest.mark.parametrize(
    "host",
    [
        "db.abcdefgh.supabase.co",
        "10.0.0.5",
        "0.0.0.0",  # noqa: S104
        "[::1]",
        "127.0.0.1.example.com",
        "localhost.example.com",
        "LOCALHOST",
    ],
)
def test_other_hosts_are_refused(host: str) -> None:
    with pytest.raises(SetupError, match="not on 127.0.0.1 or localhost"):
        local_admin_url(f"postgresql://postgres:pw@{host}:5432/postgres")


def test_a_url_without_a_host_is_refused() -> None:
    with pytest.raises(SetupError):
        local_admin_url("postgresql:///postgres")


def test_the_env_line_is_added_to_an_empty_file() -> None:
    assert with_database_url("", "u") == "DATABASE_URL=u\n"


def test_the_env_line_is_added_at_the_end_and_other_lines_are_kept() -> None:
    before = "# note\nSTOCKFISH_PATH=/x\n\nOTHER=1"

    assert with_database_url(before, "u") == f"{before}\nDATABASE_URL=u\n"


def test_the_env_line_is_replaced_in_place_and_duplicates_are_dropped() -> None:
    before = (
        "A=1\nexport DATABASE_URL = old\nB=2\nDATABASE_URL=older\n# DATABASE_URL=c\n"
    )

    assert (
        with_database_url(before, "new")
        == "A=1\nDATABASE_URL=new\nB=2\n# DATABASE_URL=c\n"
    )


def test_a_variable_that_only_starts_with_the_name_is_left_alone() -> None:
    assert with_database_url("DATABASE_URL_OTHER=1\n", "u") == (
        "DATABASE_URL_OTHER=1\nDATABASE_URL=u\n"
    )


def test_the_env_file_is_written_for_the_owner_only(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text("old")
    path.chmod(0o644)

    write_private(path, "new")

    assert path.read_text() == "new"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert [p.name for p in tmp_path.iterdir()] == [".env"]


def test_a_failed_write_leaves_the_old_file_and_no_temporary_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / ".env"
    path.write_text("old")

    def fail(source: str, target: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail)

    with pytest.raises(OSError, match="disk full"):
        write_private(path, "new")

    assert path.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == [".env"]


def test_it_writes_the_url_and_keeps_the_other_lines(
    tmp_path: Path,
    recorded_passwords: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = tmp_path / ".env"
    env.write_text("STOCKFISH_PATH=/x\n")

    assert main(["--env-file", str(env), "--admin-url", LOCAL_ADMIN]) == 0

    [password] = recorded_passwords
    assert env.read_text() == (
        "STOCKFISH_PATH=/x\n"
        f"DATABASE_URL=postgresql+pg8000://app_api:{password}@127.0.0.1:54322/postgres\n"
    )
    assert len(password) >= 32
    output = capsys.readouterr()
    assert password not in output.out + output.err
    assert "admin-pw" not in output.out + output.err
    assert stat.S_IMODE(env.stat().st_mode) == 0o600


def test_running_it_again_replaces_the_password(
    tmp_path: Path, recorded_passwords: list[str]
) -> None:
    env = tmp_path / ".env"
    args = ["--env-file", str(env), "--admin-url", LOCAL_ADMIN]

    assert main(args) == 0
    assert main(args) == 0

    first, second = recorded_passwords
    assert first != second
    [line] = env.read_text().splitlines()
    assert line.startswith("DATABASE_URL=") and second in line and first not in line


def test_it_refuses_a_remote_database_and_changes_nothing(
    tmp_path: Path,
    recorded_passwords: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = tmp_path / ".env"
    env.write_text("KEEP=1\n")
    remote = "postgresql://postgres:remote-pw@db.abcdefgh.supabase.co:5432/postgres"

    assert main(["--env-file", str(env), "--admin-url", remote]) == 1

    assert recorded_passwords == []
    assert env.read_text() == "KEEP=1\n"
    output = capsys.readouterr()
    assert "not on 127.0.0.1 or localhost" in output.err
    assert "remote-pw" not in output.out + output.err


def test_a_failed_password_change_leaves_the_env_file_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("KEEP=1\n")

    def fail(admin: URL, password: str) -> None:
        raise SetupError("The app_api role does not exist.")

    monkeypatch.setattr(script, "set_password", fail)

    assert main(["--env-file", str(env), "--admin-url", LOCAL_ADMIN]) == 1
    assert env.read_text() == "KEEP=1\n"


def test_a_database_config_error_is_reported_not_raised(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = tmp_path / ".env"

    def fail(admin: URL, password: str) -> None:
        raise DatabaseConfigError("The database URL must not have query parameters")

    monkeypatch.setattr(script, "set_password", fail)

    assert main(["--env-file", str(env), "--admin-url", LOCAL_ADMIN]) == 1
    assert not env.exists()
    assert "query parameters" in capsys.readouterr().err


def completed(
    code: int, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], code, stdout, stderr)


def test_the_admin_url_comes_from_supabase_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/bin/npx")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: completed(0, json.dumps({"DB_URL": LOCAL_ADMIN})),
    )

    assert read_admin_url() == LOCAL_ADMIN


@pytest.mark.parametrize(
    "result",
    [
        completed(1, stderr="not running"),
        completed(0, stdout="not json"),
        completed(0, stdout="{}"),
        completed(0, stdout='{"DB_URL": 5}'),
        completed(0, stdout="[]"),
    ],
)
def test_a_bad_supabase_status_is_reported(
    monkeypatch: pytest.MonkeyPatch, result: subprocess.CompletedProcess[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/bin/npx")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: result)

    with pytest.raises(SetupError):
        read_admin_url()


def test_a_missing_npx_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)

    with pytest.raises(SetupError, match="npx"):
        read_admin_url()


def test_a_slow_supabase_status_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired("npx", 120)

    monkeypatch.setattr(shutil, "which", lambda name: "/bin/npx")
    monkeypatch.setattr(subprocess, "run", slow)

    with pytest.raises(SetupError, match="120s"):
        read_admin_url()
