import ssl
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from app.db import Database, DatabaseConfigError, connect_args, require_verifying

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


def test_the_engine_pings_pooled_connections_before_using_them() -> None:
    database = Database(LOCAL_URL)

    assert database._engine.pool._pre_ping is True
    database.dispose()


def test_the_statement_timeout_is_below_the_socket_timeout() -> None:
    from app.db import STATEMENT_TIMEOUT_MS, TIMEOUT_SECONDS

    assert 0 < STATEMENT_TIMEOUT_MS < TIMEOUT_SECONDS * 1000
