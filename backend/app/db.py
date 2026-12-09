import json
import ssl
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.logs import PROBLEMS, sqlstate

DRIVER = "postgresql+pg8000"
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
TIMEOUT_SECONDS = 30
STATEMENT_TIMEOUT_MS = 10_000
DEADLOCK = "40P01"
DEADLOCK_RETRIES = 2


class DatabaseConfigError(ValueError):
    pass


def require_verifying(context: ssl.SSLContext) -> ssl.SSLContext:
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname:
        raise DatabaseConfigError(
            "The TLS context must verify the server certificate and hostname"
        )
    return context


def connect_args(url: URL, ca_file: Path | None = None) -> dict[str, Any]:
    if url.drivername != DRIVER:
        raise DatabaseConfigError(f"The database URL must use the {DRIVER} driver")
    if url.query:
        raise DatabaseConfigError("The database URL must not have query parameters")
    tls: ssl.SSLContext | bool
    if ca_file is not None:
        tls = require_verifying(ssl.create_default_context(cafile=str(ca_file)))
    elif url.host in LOCAL_HOSTS:
        tls = False
    else:
        raise DatabaseConfigError(
            "A CA certificate file is required unless the database is on "
            "127.0.0.1 or localhost"
        )
    return {"ssl_context": tls, "timeout": TIMEOUT_SECONDS}


class Database:
    def __init__(self, url: str, ca_file: Path | None = None) -> None:
        parsed = make_url(url)
        self._engine = create_engine(
            parsed,
            connect_args=connect_args(parsed, ca_file),
            hide_parameters=True,
            pool_pre_ping=True,
        )

    @contextmanager
    def transaction(self, user_id: UUID) -> Iterator[Session]:
        claims = json.dumps({"sub": str(user_id), "role": "authenticated"})
        with Session(self._engine) as session, session.begin():
            # set_config(..., true) is SET LOCAL, so the role ends with the transaction.
            # auth.uid() and auth.role() read the older claim settings before the claims
            session.execute(
                text(
                    "select set_config('role', 'authenticated', true), "
                    "set_config('request.jwt.claims', :claims, true), "
                    "set_config('request.jwt.claim.sub', '', true), "
                    "set_config('request.jwt.claim.role', '', true), "
                    "set_config('statement_timeout', :timeout, true)"
                ),
                {"claims": claims, "timeout": str(STATEMENT_TIMEOUT_MS)},
            )
            yield session

    def dispose(self) -> None:
        self._engine.dispose()


def _once[T](database: Database, user_id: UUID, work: Callable[[Session], T]) -> T:
    with database.transaction(user_id) as session:
        return work(session)


def retry_deadlocks[T](
    database: Database, user_id: UUID, work: Callable[[Session], T]
) -> T:
    # Postgres has already broken the deadlock by cancelling this transaction, so a
    # new one can start at once, and no sleep holds a worker thread
    for attempt in range(1, DEADLOCK_RETRIES + 1):
        try:
            return _once(database, user_id, work)
        except DBAPIError as error:
            state = sqlstate(error)
            if state != DEADLOCK:
                raise
            PROBLEMS.warning("deadlock retried sqlstate=%s try=%d", state, attempt)
    return _once(database, user_id, work)
