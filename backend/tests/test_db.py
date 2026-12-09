import logging
import ssl
import threading
import time
from pathlib import Path
from typing import Self, cast
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.db import (
    Database,
    DatabaseConfigError,
    commit_in_one_round_trip,
    connect_args,
    require_verifying,
)

LOCAL_URL = "postgresql+pg8000://app_api:secret@127.0.0.1:54322/postgres"
REMOTE_URL = "postgresql+pg8000://app_api:secret@db.example.com:5432/postgres"
PUBLIC_TEST_CA = """-----BEGIN CERTIFICATE-----
MIIBlDCCATmgAwIBAgIULaDgGCuguz0W7BbF9N3/VuSs+CMwCgYIKoZIzj0EAwIw
HjEcMBoGA1UEAwwTY2hlc3MtY29hY2gtdGVzdC1jYTAgFw0yNjEyMDgxNjExMjha
GA8yMTI2MTExNDE2MTEyOFowHjEcMBoGA1UEAwwTY2hlc3MtY29hY2gtdGVzdC1j
YTBZMBMGByqGSM49AgEGCCqGSM49AwEHA0IABLXymL1rf2JIpA54MUTb4C/V5OBm
jMhEZ4NscLWlp8GZq2Zrv+CsUhFWEfT/UvVIioytZRWg14ItmKbzp0dQP+OjUzBR
MB0GA1UdDgQWBBR5XjMHb6vcISbhBNHdqq0nwiq3SzAfBgNVHSMEGDAWgBR5XjMH
b6vcISbhBNHdqq0nwiq3SzAPBgNVHRMBAf8EBTADAQH/MAoGCCqGSM49BAMCA0kA
MEYCIQC0eWY3KzJXossTCP+vmaw6EQyDSV+KAVkWLZYXEIYCKQIhAM8/b86L4RxM
udbRHc9ICgUnL8WQVvzEwqh3GWspc5Es
-----END CERTIFICATE-----
"""


@pytest.fixture
def ca_file(tmp_path: Path) -> Path:
    path = tmp_path / "ca.pem"
    path.write_text(PUBLIC_TEST_CA)
    return path


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_tls_may_be_off_only_for_a_local_database(host: str) -> None:
    url = make_url(LOCAL_URL).set(host=host)

    args = connect_args(url)

    assert args["ssl_context"] is False
    assert args["timeout"] == 30


@pytest.mark.parametrize(
    "host",
    [
        "db.example.com",
        "10.0.0.5",
        "0.0.0.0",  # noqa: S104
        "::1",
        "localhost.example.com",
        None,
    ],
)
def test_a_remote_database_without_a_ca_file_is_refused(host: str | None) -> None:
    url = make_url(REMOTE_URL).set(host=host)

    with pytest.raises(DatabaseConfigError, match="CA certificate"):
        connect_args(url)


def test_a_ca_file_gives_a_context_that_checks_the_certificate_and_hostname(
    ca_file: Path,
) -> None:
    context = connect_args(make_url(REMOTE_URL), ca_file)["ssl_context"]

    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.cert_store_stats()["x509_ca"] == 1


def test_a_local_database_with_a_ca_file_still_checks_the_certificate(
    ca_file: Path,
) -> None:
    context = connect_args(make_url(LOCAL_URL), ca_file)["ssl_context"]

    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED


def test_the_timeout_is_set_with_a_ca_file_too(ca_file: Path) -> None:
    assert connect_args(make_url(REMOTE_URL), ca_file)["timeout"] == 30


@pytest.mark.parametrize(
    ("verify_mode", "check_hostname"),
    [
        (ssl.CERT_NONE, False),
        (ssl.CERT_OPTIONAL, False),
        (ssl.CERT_REQUIRED, False),
    ],
)
def test_a_context_that_does_not_verify_is_refused(
    verify_mode: ssl.VerifyMode, check_hostname: bool
) -> None:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = check_hostname
    context.verify_mode = verify_mode

    with pytest.raises(DatabaseConfigError, match="verify"):
        require_verifying(context)


def test_a_verifying_context_is_returned_as_it_is() -> None:
    context = ssl.create_default_context()

    assert require_verifying(context) is context


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://app_api:secret@127.0.0.1/postgres",
        "postgresql+psycopg://app_api:secret@127.0.0.1/postgres",
    ],
)
def test_only_the_pg8000_driver_is_accepted(url: str) -> None:
    with pytest.raises(DatabaseConfigError, match="pg8000"):
        connect_args(make_url(url))


@pytest.mark.parametrize(
    "query", ["sslmode=verify-full", "ssl_context=true", "timeout=0"]
)
def test_query_parameters_in_the_url_are_refused(query: str) -> None:
    with pytest.raises(DatabaseConfigError, match="query parameters"):
        connect_args(make_url(f"{LOCAL_URL}?{query}"))


def test_the_error_does_not_contain_the_password() -> None:
    with pytest.raises(DatabaseConfigError) as error:
        connect_args(make_url(REMOTE_URL))

    assert "secret" not in str(error.value)


def test_the_engine_hides_parameters() -> None:
    database = Database(LOCAL_URL)

    assert database._engine.hide_parameters is True
    database.dispose()


def test_creating_a_database_checks_the_tls_rules_before_connecting() -> None:
    with pytest.raises(DatabaseConfigError):
        Database(REMOTE_URL)


def lost(*, invalidated: bool = True) -> DBAPIError:
    return DBAPIError("select 1", None, Exception(), connection_invalidated=invalidated)


class FakeSession:
    def __init__(self, failure: DBAPIError | None) -> None:
        self.failure = failure
        self.closed = False

    def begin(self) -> Self:
        return self

    def execute(self, *args: object) -> None:
        if self.failure is not None:
            raise self.failure

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.closed = True


def fake_sessions(
    monkeypatch: pytest.MonkeyPatch, *failures: DBAPIError | None
) -> list[FakeSession]:
    sessions: list[FakeSession] = []

    def make(_engine: object) -> FakeSession:
        failure = failures[len(sessions)] if len(sessions) < len(failures) else None
        sessions.append(FakeSession(failure))
        return sessions[-1]

    monkeypatch.setattr("app.db.Session", make)
    return sessions


def test_a_closed_pooled_connection_at_the_start_is_retried_once_on_a_new_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions = fake_sessions(monkeypatch, lost())
    database = Database(LOCAL_URL)

    with database.transaction(uuid4()) as session:
        assert cast(object, session) is sessions[1]

    assert len(sessions) == 2
    assert sessions[0].closed
    database.dispose()


def test_a_second_closed_connection_is_raised_and_not_retried_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions = fake_sessions(monkeypatch, lost(), lost(), lost())
    database = Database(LOCAL_URL)

    with pytest.raises(DBAPIError), database.transaction(uuid4()):
        pytest.fail("The work must not run")

    assert len(sessions) == 2
    assert all(s.closed for s in sessions)
    database.dispose()


def test_an_error_that_is_not_a_closed_connection_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions = fake_sessions(monkeypatch, lost(invalidated=False), lost())
    database = Database(LOCAL_URL)

    with pytest.raises(DBAPIError), database.transaction(uuid4()):
        pytest.fail("The work must not run")

    assert len(sessions) == 1
    assert sessions[0].closed
    database.dispose()


def test_a_closed_connection_in_the_work_after_the_start_is_never_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions = fake_sessions(monkeypatch)
    database = Database(LOCAL_URL)

    with pytest.raises(DBAPIError), database.transaction(uuid4()):
        raise lost()

    assert len(sessions) == 1
    database.dispose()


def test_the_statement_timeout_is_below_the_socket_timeout() -> None:
    from app.db import STATEMENT_TIMEOUT_MS, TIMEOUT_SECONDS

    assert 0 < STATEMENT_TIMEOUT_MS < TIMEOUT_SECONDS * 1000


def test_a_new_connection_commits_with_one_simple_query() -> None:
    connection = MagicMock()

    commit_in_one_round_trip(connection, None)
    connection.commit()

    connection.execute_simple.assert_called_once_with("commit")


def test_a_failed_ping_is_logged_without_details_and_the_next_idle_connection_is_tried(
    caplog: pytest.LogCaptureFixture,
) -> None:
    database = Database(LOCAL_URL)
    engine = MagicMock()
    engine.pool.checkedin.return_value = 2
    engine.connect.side_effect = DBAPIError("select canary-8c1e", None, Exception())
    database._engine = engine

    with caplog.at_level(logging.INFO):
        database._ping_idle()

    assert engine.connect.call_count == 2
    lines = [r.getMessage() for r in caplog.records if r.name == "app.problems"]
    assert len(lines) == 2
    assert all(line.startswith("keep-warm ping failed") for line in lines)
    assert "canary-8c1e" not in caplog.text


def test_the_keep_warm_loop_pings_until_the_database_is_disposed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.db.KEEP_WARM_SECONDS", 0.01)
    database = Database(LOCAL_URL)
    pings: list[int] = []

    def ping() -> None:
        pings.append(1)
        if len(pings) == 3:
            database.dispose()

    monkeypatch.setattr(database, "_ping_idle", ping)

    database._keep_warm()

    assert len(pings) == 3


@pytest.mark.parametrize("failure", [OSError("canary-3d9a"), ssl.SSLEOFError()])
def test_a_ping_that_fails_to_connect_is_logged_and_the_next_idle_connection_is_tried(
    caplog: pytest.LogCaptureFixture, failure: Exception
) -> None:
    database = Database(LOCAL_URL)
    engine = MagicMock()
    engine.pool.checkedin.return_value = 2
    engine.connect.side_effect = [failure, MagicMock()]
    database._engine = engine

    with caplog.at_level(logging.INFO):
        database._ping_idle()

    assert engine.connect.call_count == 2
    lines = [r.getMessage() for r in caplog.records if r.name == "app.problems"]
    assert len(lines) == 1
    assert lines[0].startswith("keep-warm ping failed")
    assert "canary-3d9a" not in caplog.text


def test_the_keep_warm_thread_goes_on_after_a_connect_error_that_is_not_sqlalchemys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.db.KEEP_WARM_SECONDS", 0.01)
    database = Database(LOCAL_URL)
    engine = MagicMock()
    engine.pool.checkedin.return_value = 1
    engine.connect.side_effect = ConnectionResetError()
    database._engine = engine
    database.start_keeping_warm()

    deadline = time.monotonic() + 5
    while engine.connect.call_count < 3 and time.monotonic() < deadline:
        time.sleep(0.01)
    thread = next(t for t in threading.enumerate() if t.name == "database-keep-warm")
    alive = thread.is_alive()
    database.dispose()

    assert engine.connect.call_count >= 3
    assert alive


def test_a_ping_pass_in_flight_stops_when_the_database_is_disposed() -> None:
    database = Database(LOCAL_URL)
    engine = MagicMock()
    engine.pool.checkedin.return_value = 3
    engine.connect.side_effect = lambda: database._stopped.set()
    database._engine = engine

    database._ping_idle()

    assert engine.connect.call_count == 1
