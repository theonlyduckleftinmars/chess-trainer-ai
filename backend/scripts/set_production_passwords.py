import argparse
import getpass
import re
import secrets
import shutil
import ssl
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from app.db import DRIVER, DatabaseConfigError, connect_args
from scripts.set_app_api_password import ROLE, SetupError, set_password

DEFAULT_CA_FILE = Path(__file__).resolve().parents[1] / "certs" / "supabase-ca.pem"
APP_SERVICES = ("api", "sync-worker", "analysis-worker")
REDIS_SERVICE = "redis"
DATABASE_URL = "DATABASE_URL"
REDIS_PASSWORD = "REDIS_PASSWORD"  # noqa: S105 - the variable's name, not a password
PASSWORD_BYTES = 32
RAILWAY_TIMEOUT_SECONDS = 60
PROJECT_REF = re.compile(r"[a-z]{20}")
HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?")
BYPASSES_ROW_SECURITY = text(
    "select rolsuper or rolbypassrls from pg_roles where rolname = current_user"
)


def ask_password() -> str:
    if not sys.stdin.isatty():
        raise SetupError(
            "Run this in a terminal: it asks for the postgres password without "
            "showing it."
        )
    return getpass.getpass("Database password of the postgres role (hidden): ")


def railway_path() -> str:
    railway = shutil.which("railway")
    if railway is None:
        raise SetupError(
            "`railway` was not found on PATH. Install the Railway CLI, then run "
            "`railway login` and `railway link`."
        )
    return railway


def check_ca_file(path: Path) -> None:
    if not path.is_file():
        raise SetupError(f"The CA certificate was not found at {path}.")
    try:
        ssl.create_default_context(cafile=str(path))
    except ssl.SSLError:
        raise SetupError(f"{path} is not a PEM certificate.") from None


def railway_set(railway: str, name: str, value: str, service: str) -> None:
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, the secret goes on stdin
            [
                railway,
                "variable",
                "set",
                name,
                "--stdin",
                "--skip-deploys",
                "--service",
                service,
            ],
            input=value.encode(),
            capture_output=True,
            timeout=RAILWAY_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise SetupError(f"Railway did not answer for {name} on {service}.") from error
    if result.returncode != 0:
        raise SetupError(
            f"Railway refused {name} for {service} (exit code {result.returncode}). "
            "Check `railway whoami` and `railway status`."
        )


def check_login(url: URL, ca_file: Path | None) -> None:
    engine = create_engine(
        url, connect_args=connect_args(url, ca_file), hide_parameters=True
    )
    try:
        with engine.connect() as connection:
            bypasses = connection.execute(BYPASSES_ROW_SECURITY).scalar_one()
    except SQLAlchemyError as error:
        raise SetupError(
            f"The new {ROLE} login does not work ({type(error).__name__})."
        ) from None
    finally:
        engine.dispose()
    if bypasses:
        raise SetupError(f"The {ROLE} login can bypass row security.")


def pooler_url(user: str, password: str, host: str, port: int) -> URL:
    return URL.create(
        DRIVER,
        username=user,
        password=password,
        host=host,
        port=port,
        database="postgres",
    )


def parser() -> argparse.ArgumentParser:
    def project_ref(value: str) -> str:
        if not PROJECT_REF.fullmatch(value):
            raise argparse.ArgumentTypeError("must be 20 lowercase letters")
        return value

    def host(value: str) -> str:
        if not HOST.fullmatch(value):
            raise argparse.ArgumentTypeError("must be a host name")
        return value

    def port(value: str) -> int:
        if not value.isdigit() or not 0 < int(value) < 65536:
            raise argparse.ArgumentTypeError("must be a port number")
        return int(value)

    arguments = argparse.ArgumentParser(
        description=f"Give the hosted {ROLE} role a new random password, set "
        f"{DATABASE_URL} on the API and both workers, and set {REDIS_PASSWORD} on "
        f"the {REDIS_SERVICE} service. Nothing secret is printed or written to disk."
    )
    arguments.add_argument("--project-ref", type=project_ref, required=True)
    arguments.add_argument(
        "--host", type=host, required=True, help="The session pooler's host name."
    )
    arguments.add_argument("--port", type=port, default=5432)
    arguments.add_argument("--ca-file", type=Path, default=DEFAULT_CA_FILE)
    return arguments


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        check_ca_file(args.ca_file)
        railway = railway_path()
        postgres_password = ask_password()
        if not postgres_password:
            raise SetupError("The postgres password is empty.")
        app_password = secrets.token_urlsafe(PASSWORD_BYTES)
        redis_password = secrets.token_urlsafe(PASSWORD_BYTES)
        app_url = pooler_url(
            f"{ROLE}.{args.project_ref}", app_password, args.host, args.port
        )
        database_url = app_url.render_as_string(hide_password=False)
        for service in APP_SERVICES:
            railway_set(railway, DATABASE_URL, database_url, service)
            print(f"Set {DATABASE_URL} on {service}")
        railway_set(railway, REDIS_PASSWORD, redis_password, REDIS_SERVICE)
        print(f"Set {REDIS_PASSWORD} on {REDIS_SERVICE}")
        admin = pooler_url(
            f"postgres.{args.project_ref}", postgres_password, args.host, args.port
        )
        set_password(admin, app_password, args.ca_file)
        check_login(app_url, args.ca_file)
    except (SetupError, DatabaseConfigError, ssl.SSLError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Set a new {ROLE} password in the database and checked the login.")
    print(
        "Redeploy the api, sync-worker and analysis-worker so they use the new values."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
