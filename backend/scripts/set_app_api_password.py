import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError

from app.db import DRIVER, LOCAL_HOSTS, DatabaseConfigError, connect_args

ROLE = "app_api"
ENV_VAR = "DATABASE_URL"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
STATUS_COMMAND = ("--yes", "supabase@3.5.0", "status", "-o", "json")
PASSWORD_BYTES = 32
ENV_LINE = re.compile(rf"\s*(export\s+)?{ENV_VAR}\s*=")


class SetupError(Exception):
    pass


def local_admin_url(raw: str) -> URL:
    url = make_url(raw)
    if url.host not in LOCAL_HOSTS:
        raise SetupError(
            "Refusing to change a database that is not on 127.0.0.1 or localhost"
        )
    return url.set(drivername=DRIVER)


def read_admin_url() -> str:
    npx = shutil.which("npx")
    if npx is None:
        raise SetupError("`npx` was not found on PATH.")
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, no user input
            [npx, *STATUS_COMMAND],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise SetupError("`supabase status` did not answer in 120s.") from error
    if result.returncode != 0:
        raise SetupError(
            f"`supabase status` failed. Is the local stack running? "
            f"{result.stderr.strip()[-300:]}"
        )
    try:
        url = json.loads(result.stdout)["DB_URL"]
    except (ValueError, KeyError, TypeError) as error:
        raise SetupError("`supabase status` did not report DB_URL.") from error
    if not isinstance(url, str):
        raise SetupError("`supabase status` did not report DB_URL.")
    return url


def set_password(
    admin: URL, password: str, ca_file: Path | None = None, dry_run: bool = False
) -> None:
    engine = create_engine(
        admin, connect_args=connect_args(admin, ca_file), hide_parameters=True
    )
    try:
        with engine.begin() as connection:
            role = connection.execute(
                text("select 1 from pg_roles where rolname = :role"), {"role": ROLE}
            ).first()
            if role is None:
                raise SetupError(
                    f"The {ROLE} role does not exist. Apply the migrations first: "
                    "npx supabase@3.5.0 db reset (local) or db push --remote (hosted)"
                )
            connection.execute(
                text("select set_config('app.new_password', :password, true)"),
                {"password": password},
            )
            connection.execute(
                text(
                    "do $$ begin execute format("
                    "'alter role %I with password %L', "
                    f"'{ROLE}', current_setting('app.new_password')); end $$"
                )
            )
            if dry_run:
                connection.rollback()
    except SQLAlchemyError as error:
        raise SetupError(
            f"The database refused the change ({type(error).__name__})."
        ) from None
    finally:
        engine.dispose()


def with_database_url(env_text: str, url: str) -> str:
    new_line = f"{ENV_VAR}={url}"
    lines: list[str] = []
    replaced = False
    for line in env_text.splitlines():
        if not ENV_LINE.match(line):
            lines.append(line)
        elif not replaced:
            lines.append(new_line)
            replaced = True
    if not replaced:
        lines.append(new_line)
    return "\n".join(lines) + "\n"


def write_private(path: Path, content: str) -> None:
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".env.")
    try:
        with os.fdopen(descriptor, "w") as file:
            file.write(content)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=f"Give the local {ROLE} role a new random password and write "
        f"{ENV_VAR} to the env file."
    )
    parser.add_argument("--env-file", type=Path, default=ENV_FILE)
    parser.add_argument(
        "--admin-url",
        help="Admin connection URL. Default: from `supabase status`.",
    )
    args = parser.parse_args(argv)
    try:
        admin = local_admin_url(args.admin_url or read_admin_url())
        password = secrets.token_urlsafe(PASSWORD_BYTES)
        set_password(admin, password)
        app_url = admin.set(username=ROLE, password=password)
        existing = args.env_file.read_text() if args.env_file.exists() else ""
        write_private(
            args.env_file,
            with_database_url(existing, app_url.render_as_string(hide_password=False)),
        )
    except (SetupError, DatabaseConfigError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Set a new {ROLE} password and wrote {ENV_VAR} to {args.env_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
