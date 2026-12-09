import json
import ssl
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, SessionTransaction
from sqlalchemy.pool import QueuePool

from app.logs import PROBLEMS, describe_error, sqlstate

DRIVER = "postgresql+pg8000"
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})
TIMEOUT_SECONDS = 30
STATEMENT_TIMEOUT_MS = 10_000
DEADLOCK = "40P01"
DEADLOCK_RETRIES = 2
KEEP_WARM_SECONDS = 30
SETUP = text(
    # set_config(..., true) is SET LOCAL, so the role ends with the transaction.
    # auth.uid() and auth.role() read the older claim settings before the claims
    "select set_config('role', 'authenticated', true), "
    "set_config('request.jwt.claims', :claims, true), "
    "set_config('request.jwt.claim.sub', '', true), "
    "set_config('request.jwt.claim.role', '', true), "
    "set_config('statement_timeout', :timeout, true)"
)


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


def commit_in_one_round_trip(dbapi_connection: Any, _record: object) -> None:
    # pg8000 sends COMMIT through the extended protocol, which takes three round
    # trips. The simple protocol takes one and reports the same errors
    dbapi_connection.commit = partial(dbapi_connection.execute_simple, "commit")


class Database:
    def __init__(self, url: str, ca_file: Path | None = None) -> None:
        parsed = make_url(url)
        self._engine = create_engine(
            parsed,
            connect_args=connect_args(parsed, ca_file),
            hide_parameters=True,
        )
        event.listen(self._engine, "connect", commit_in_one_round_trip)
        self._stopped = threading.Event()

    @contextmanager
    def transaction(self, user_id: UUID) -> Iterator[Session]:
        claims = json.dumps({"sub": str(user_id), "role": "authenticated"})
        session, begun = self._started(claims)
        with session, begun:
            yield session

    def _started(self, claims: str) -> tuple[Session, SessionTransaction]:
        # A pooled connection the server has closed shows up in the first statement,
        # before any work of the request has run, so one retry on a new connection is
        # safe. Never retry once the caller holds the session
        try:
            return self._start(claims)
        except DBAPIError as error:
            if not error.connection_invalidated:
                raise
            PROBLEMS.warning("pooled connection was closed, retried once")
            return self._start(claims)

    def _start(self, claims: str) -> tuple[Session, SessionTransaction]:
        session = Session(self._engine)
        try:
            begun = session.begin()
            session.execute(
                SETUP, {"claims": claims, "timeout": str(STATEMENT_TIMEOUT_MS)}
            )
        except BaseException:
            session.close()
            raise
        return session, begun

    def start_keeping_warm(self) -> None:
        # A pooler closes a client that sends nothing for a while, and the request
        # that finds the connection closed pays for a new one
        threading.Thread(
            target=self._keep_warm, name="database-keep-warm", daemon=True
        ).start()

    def _keep_warm(self) -> None:
        while not self._stopped.wait(KEEP_WARM_SECONDS):
            self._ping_idle()

    def _ping_idle(self) -> None:
        # The pool hands out its oldest idle connection first and takes it back
        # last, so one pass over its idle count pings each of them once
        pool = cast(QueuePool, self._engine.pool)
        for _ in range(pool.checkedin()):
            if self._stopped.is_set():
                return
            try:
                with self._engine.connect() as connection:
                    connection.exec_driver_sql("select 1")
                    connection.commit()
            except Exception as error:
                # pg8000 lets OSError, TimeoutError and ssl.SSLError out of a
                # reconnect unwrapped, and an error here must not end the thread
                PROBLEMS.warning("keep-warm ping failed %s", describe_error(error))

    def dispose(self) -> None:
        self._stopped.set()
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
