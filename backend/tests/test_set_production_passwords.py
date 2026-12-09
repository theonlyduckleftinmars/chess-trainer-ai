import getpass
import re
import shutil
import ssl
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import OperationalError

from app.db import DatabaseConfigError
from scripts import set_app_api_password
from scripts import set_production_passwords as script
from scripts.set_app_api_password import SetupError
from scripts.set_production_passwords import main

REF = "abcdefghijklmnopqrst"
HOST = "pooler-host.example.net"
ADMIN_CANARY = "postgres-pw-canary-31c9"
BASE = ["--project-ref", REF, "--host", HOST]


class Fake:
    def __init__(self) -> None:
        self.railway: list[tuple[list[str], dict[str, Any]]] = []
        self.railway_code = 0
        self.railway_fails_after: int | None = None
        self.dry_runs: list[tuple[URL, str, Path | None]] = []
        self.admin: list[tuple[URL, str, Path | None]] = []
        self.logins: list[tuple[URL, Path | None]] = []
        self.login_error: SetupError | None = None
        self.dry_run_error: Exception | None = None
        self.database_error: Exception | None = None
        self.events: list[str] = []
        self.asked = 0

    def run(self, command: list[str], **kwargs: Any) -> Any:
        self.railway.append((command, kwargs))
        self.events.append(
            f"railway {command[5]} {command[command.index('--service') + 1]}"
        )
        failed = (
            self.railway_fails_after is not None
            and len(self.railway) > self.railway_fails_after
        )
        return subprocess.CompletedProcess(
            command, self.railway_code if not failed else 1, b"", b""
        )

    def set_password(
        self, admin: URL, password: str, ca_file: Path | None, dry_run: bool = False
    ) -> None:
        if dry_run:
            self.events.append("dry run")
            if self.dry_run_error is not None:
                raise self.dry_run_error
            self.dry_runs.append((admin, password, ca_file))
            return
        self.events.append("change password")
        if self.database_error is not None:
            raise self.database_error
        self.admin.append((admin, password, ca_file))

    def check_login(self, url: URL, ca_file: Path | None) -> None:
        self.events.append("check login")
        if self.login_error is not None:
            raise self.login_error
        self.logins.append((url, ca_file))

    def ask(self) -> str:
        self.asked += 1
        return ADMIN_CANARY


@pytest.fixture
def ca_file(tmp_path: Path) -> Path:
    path = tmp_path / "ca.pem"
    path.write_bytes(self_signed_pem())
    return path


def self_signed_pem() -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test ca")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    return certificate.public_bytes(serialization.Encoding.PEM)


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Fake:
    fake = Fake()
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(subprocess, "run", fake.run)
    monkeypatch.setattr(script, "set_password", fake.set_password)
    monkeypatch.setattr(script, "check_login", fake.check_login)
    monkeypatch.setattr(script, "ask_password", fake.ask)
    monkeypatch.chdir(tmp_path)
    return fake


def run(fake: Fake, ca_file: Path, *extra: str) -> int:
    return main([*BASE, "--ca-file", str(ca_file), *extra])


def secrets_sent(fake: Fake) -> dict[tuple[str, str], str]:
    return {
        (command[5], command[command.index("--service") + 1]): kwargs["input"].decode()
        for command, kwargs in fake.railway
    }


def test_each_secret_goes_to_railway_on_stdin_never_on_the_command_line(
    fake: Fake, ca_file: Path
) -> None:
    assert run(fake, ca_file) == 0

    sent = secrets_sent(fake)
    assert len(fake.railway) == 4
    for command, kwargs in fake.railway:
        assert command[:5] == ["/bin/npx", "--yes", script.RAILWAY, "variable", "set"]
        assert command[6:8] == ["--stdin", "--skip-deploys"]
        assert not kwargs.get("shell")
        assert kwargs["capture_output"] is True
        assert kwargs["input"].decode() in sent.values()
        assert all(value not in " ".join(command) for value in sent.values())
        assert len(command) == 10


def test_the_database_url_reaches_the_app_services_and_the_password_reaches_redis(
    fake: Fake, ca_file: Path
) -> None:
    assert run(fake, ca_file) == 0

    sent = secrets_sent(fake)
    assert sorted(sent) == [
        ("DATABASE_URL", "analysis-worker"),
        ("DATABASE_URL", "api"),
        ("DATABASE_URL", "sync-worker"),
        ("REDIS_PASSWORD", "redis"),
    ]
    urls = {
        sent[("DATABASE_URL", s)] for s in ("api", "sync-worker", "analysis-worker")
    }
    [url_text] = urls
    url = make_url(url_text)
    assert (url.drivername, url.username, url.host, url.port, url.database) == (
        "postgresql+pg8000",
        f"app_api.{REF}",
        HOST,
        5432,
        "postgres",
    )
    [(admin, new_password, used_ca)] = fake.admin
    assert url.password == new_password
    assert len(new_password) >= 32
    redis_password = sent[("REDIS_PASSWORD", "redis")]
    assert len(redis_password) >= 32
    assert redis_password not in (new_password, ADMIN_CANARY)
    assert re.fullmatch(r"[0-9a-f]{64}", redis_password)


def test_the_postgres_login_uses_the_pooler_user_the_given_password_and_the_ca_file(
    fake: Fake, ca_file: Path
) -> None:
    assert run(fake, ca_file, "--port", "6543") == 0

    [(tried, _, tried_ca)] = fake.dry_runs
    assert (tried.username, tried.password, tried_ca) == (
        f"postgres.{REF}",
        ADMIN_CANARY,
        ca_file,
    )
    [(admin, _, used_ca)] = fake.admin
    assert (admin.username, admin.password, admin.host, admin.port) == (
        f"postgres.{REF}",
        ADMIN_CANARY,
        HOST,
        6543,
    )
    assert admin.drivername == "postgresql+pg8000"
    assert used_ca == ca_file
    [(checked, checked_ca)] = fake.logins
    assert checked.username == f"app_api.{REF}"
    assert checked_ca == ca_file


def test_railway_comes_first_and_the_database_last_so_a_failure_changes_nothing_live(
    fake: Fake, ca_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.railway_fails_after = 1

    assert run(fake, ca_file) == 1

    assert fake.admin == []
    assert len(fake.railway) == 2
    error = capsys.readouterr().err
    assert "DATABASE_URL" in error and "sync-worker" in error


def test_nothing_secret_or_identifying_is_printed_or_written(
    fake: Fake,
    ca_file: Path,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    before = sorted(p.name for p in tmp_path.iterdir())

    assert run(fake, ca_file) == 0

    shown = capsys.readouterr()
    everything = shown.out + shown.err
    for secret in (*secrets_sent(fake).values(), ADMIN_CANARY, HOST, REF):
        assert secret not in everything
    assert "DATABASE_URL" in everything and "REDIS_PASSWORD" in everything
    assert sorted(p.name for p in tmp_path.iterdir()) == before


@pytest.mark.parametrize("code", [1, 2, 127])
def test_a_railway_refusal_names_the_variable_and_service_and_prints_none_of_its_output(
    fake: Fake, ca_file: Path, capsys: pytest.CaptureFixture[str], code: int
) -> None:
    fake.railway_code = code

    assert run(fake, ca_file) == 1

    error = capsys.readouterr().err
    assert "DATABASE_URL" in error and "api" in error
    assert str(code) in error
    assert fake.admin == []


def test_a_missing_npx_is_reported_before_anything_is_asked_or_changed(
    fake: Fake, ca_file: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)

    assert run(fake, ca_file) == 1

    assert "npx" in capsys.readouterr().err
    assert fake.asked == 0 and fake.railway == [] and fake.dry_runs == []


def test_a_missing_ca_file_is_reported_before_the_password_is_asked(
    fake: Fake, tmp_path: Path, capsys: Any
) -> None:
    assert main([*BASE, "--ca-file", str(tmp_path / "nope.pem")]) == 1

    assert fake.asked == 0 and fake.railway == []
    assert "CA certificate" in capsys.readouterr().err


def test_a_ca_file_that_is_not_a_certificate_is_reported_before_anything_changes(
    fake: Fake, tmp_path: Path, capsys: Any
) -> None:
    bad = tmp_path / "bad.pem"
    bad.write_text("not a certificate")

    assert main([*BASE, "--ca-file", str(bad)]) == 1

    assert fake.asked == 0 and fake.railway == [] and fake.admin == []
    assert "PEM certificate" in capsys.readouterr().err


@pytest.mark.parametrize(
    "args",
    [
        ["--project-ref", "short", "--host", HOST],
        ["--project-ref", REF.upper(), "--host", HOST],
        ["--project-ref", REF, "--host", "host with space"],
        ["--project-ref", REF, "--host", "a.example.com/x"],
        ["--project-ref", REF, "--host", "a.example.com", "--port", "0"],
    ],
)
def test_an_unusable_project_ref_host_or_port_changes_nothing(
    fake: Fake, ca_file: Path, args: list[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main([*args, "--ca-file", str(ca_file)])

    assert stopped.value.code == 2
    assert fake.asked == 0 and fake.railway == []


def test_an_empty_postgres_password_changes_nothing(
    fake: Fake, ca_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(script, "ask_password", lambda: "")

    assert run(fake, ca_file) == 1

    assert fake.railway == [] and fake.admin == []


@pytest.mark.parametrize(
    "error",
    [SetupError("refused"), DatabaseConfigError("bad tls"), ssl.SSLError("bad pem")],
)
def test_a_database_failure_is_reported_without_a_traceback(
    fake: Fake, ca_file: Path, capsys: Any, error: Exception
) -> None:
    fake.database_error = error

    assert run(fake, ca_file) == 1

    assert capsys.readouterr().err.startswith("error: ")


def test_a_login_that_bypasses_row_security_fails_the_run(
    fake: Fake, ca_file: Path, capsys: Any
) -> None:
    fake.login_error = SetupError("The app_api login can bypass row security")

    assert run(fake, ca_file) == 1

    assert "row security" in capsys.readouterr().err


def test_the_password_prompt_refuses_a_pipe(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)

    with pytest.raises(SetupError, match="terminal"):
        script.ask_password()


def test_the_password_prompt_reads_without_echo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompts: list[str] = []

    def hidden(prompt: str) -> str:
        prompts.append(prompt)
        return "x"

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(getpass, "getpass", hidden)

    assert script.ask_password() == "x"
    assert prompts and "postgres" in prompts[0]


def test_the_change_and_the_check_connect_with_a_verified_tls_context(
    ca_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[dict[str, Any]] = []

    class Stop(Exception):
        pass

    def fake_engine(url: URL, **kwargs: Any) -> None:
        seen.append(kwargs["connect_args"])
        raise Stop

    monkeypatch.setattr(set_app_api_password, "create_engine", fake_engine)
    monkeypatch.setattr(script, "create_engine", fake_engine)
    url = make_url(f"postgresql+pg8000://u.{REF}:pw@{HOST}:5432/postgres")

    with pytest.raises(Stop):
        set_app_api_password.set_password(url, "pw", ca_file)
    with pytest.raises(Stop):
        script.check_login(url, ca_file)

    for connect_args in seen:
        context = connect_args["ssl_context"]
        assert isinstance(context, ssl.SSLContext)
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_a_railway_that_does_not_answer_is_reported_with_the_variable_and_service(
    fake: Fake, ca_file: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    def slow(command: list[str], **kwargs: Any) -> None:
        raise subprocess.TimeoutExpired(command, 60)

    monkeypatch.setattr(subprocess, "run", slow)

    assert run(fake, ca_file) == 1

    error = capsys.readouterr().err
    assert "DATABASE_URL" in error and "api" in error and "answer" in error


class FakeEngine:
    def __init__(self, bypasses: bool | None, error: Exception | None = None) -> None:
        self.bypasses = bypasses
        self.error = error
        self.disposed = False

    def connect(self) -> "FakeEngine":
        return self

    def __enter__(self) -> "FakeEngine":
        if self.error is not None:
            raise self.error
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, statement: Any) -> "FakeEngine":
        return self

    def scalar_one(self) -> bool | None:
        return self.bypasses

    def dispose(self) -> None:
        self.disposed = True


@pytest.mark.parametrize(
    ("engine", "message"),
    [
        (FakeEngine(True), "bypass row security"),
        (
            FakeEngine(None, OperationalError("s", None, Exception("c"))),
            "does not work",
        ),
    ],
)
def test_the_login_check_refuses_a_login_that_bypasses_row_security_or_fails(
    monkeypatch: pytest.MonkeyPatch, ca_file: Path, engine: FakeEngine, message: str
) -> None:
    monkeypatch.setattr(script, "create_engine", lambda *a, **k: engine)
    url = make_url(f"postgresql+pg8000://u.{REF}:{ADMIN_CANARY}@{HOST}:5432/postgres")

    with pytest.raises(SetupError, match=message) as caught:
        script.check_login(url, ca_file)

    assert ADMIN_CANARY not in str(caught.value) and HOST not in str(caught.value)
    assert engine.disposed


def test_the_login_check_passes_for_a_plain_login(
    monkeypatch: pytest.MonkeyPatch, ca_file: Path
) -> None:
    engine = FakeEngine(False)
    monkeypatch.setattr(script, "create_engine", lambda *a, **k: engine)

    script.check_login(make_url(f"postgresql+pg8000://u:pw@{HOST}/postgres"), ca_file)

    assert engine.disposed


def test_the_database_is_tried_before_railway_is_touched_and_changed_after_it(
    fake: Fake, ca_file: Path
) -> None:
    assert run(fake, ca_file) == 0

    kinds = [event.split()[0] for event in fake.events]
    assert kinds == [
        "dry",
        "railway",
        "railway",
        "railway",
        "railway",
        "change",
        "check",
    ]


@pytest.mark.parametrize(
    "error",
    [SetupError("The app_api role does not exist."), SetupError("refused")],
)
def test_a_missing_app_api_role_or_a_refused_change_stops_before_the_first_railway_call(
    fake: Fake, ca_file: Path, capsys: Any, error: SetupError
) -> None:
    fake.dry_run_error = error

    assert run(fake, ca_file) == 1

    assert fake.railway == [] and fake.admin == []
    shown = capsys.readouterr()
    assert shown.err.startswith("error: ")
    assert "Railway now holds" not in shown.err
    assert ADMIN_CANARY not in shown.out + shown.err


def test_the_dry_run_never_uses_a_password_that_is_later_set(
    fake: Fake, ca_file: Path
) -> None:
    assert run(fake, ca_file) == 0

    [(_, tried, _)] = fake.dry_runs
    [(_, real, _)] = fake.admin
    assert tried != real and tried not in secrets_sent(fake).values()


def test_a_railway_failure_says_what_railway_holds_and_to_run_again(
    fake: Fake, ca_file: Path, capsys: Any
) -> None:
    fake.railway_fails_after = 1

    assert run(fake, ca_file) == 1

    error = capsys.readouterr().err
    assert "DATABASE_URL on api" in error
    assert "DATABASE_URL on sync-worker" in error and "may" in error
    assert "DATABASE_URL on analysis-worker" not in error
    assert "database still has the old app_api password" in error
    assert "run the script again" in error.lower()
    for secret in (*secrets_sent(fake).values(), ADMIN_CANARY, HOST, REF):
        assert secret not in error


def test_a_failed_password_change_says_railway_holds_all_four_and_to_run_again(
    fake: Fake, ca_file: Path, capsys: Any
) -> None:
    fake.database_error = SetupError("The database refused the change (X).")

    assert run(fake, ca_file) == 1

    error = capsys.readouterr().err
    for held in (
        "DATABASE_URL on api",
        "DATABASE_URL on sync-worker",
        "DATABASE_URL on analysis-worker",
        "REDIS_PASSWORD on redis",
    ):
        assert held in error
    assert "database still has the old app_api password" in error
    assert "run the script again" in error.lower()
    assert "do not redeploy" in error.lower()


def test_a_failed_login_check_says_the_database_has_the_new_password(
    fake: Fake, ca_file: Path, capsys: Any
) -> None:
    fake.login_error = SetupError("The new app_api login does not work (X).")

    assert run(fake, ca_file) == 1

    error = capsys.readouterr().err
    assert "REDIS_PASSWORD on redis" in error
    assert "database has the new app_api password" in error
    assert "run the script again" in error.lower()


def test_the_last_line_names_all_four_services_to_redeploy_redis_first(
    fake: Fake, ca_file: Path, capsys: Any
) -> None:
    assert run(fake, ca_file) == 0

    last = capsys.readouterr().out.strip().splitlines()[-1]
    for service in ("redis", "api", "sync-worker", "analysis-worker"):
        assert service in last
    assert last.index("redis") < last.index("api")


def test_the_pinned_railway_cli_is_the_one_the_readme_uses() -> None:
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text()

    versions = set(re.findall(r"@railway/cli@(\d+\.\d+\.\d+)", readme))

    assert versions == {script.RAILWAY_VERSION}
    assert script.RAILWAY == f"@railway/cli@{script.RAILWAY_VERSION}"
