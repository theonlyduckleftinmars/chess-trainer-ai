import re
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.dialects import postgresql

from app.db import Database

WAIT_SECONDS = 15.0
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
WAITING = text(
    "select count(*) from pg_stat_activity "
    "where wait_event_type = 'Lock' and query ilike :query"
)


class Pause:
    def __init__(self, statement: re.Pattern[str]) -> None:
        self.statement = statement
        self.reached = threading.Event()
        self.resume = threading.Event()

    def after(self, statement: Any) -> None:
        sql = str(statement.compile(dialect=DIALECT))
        if self.statement.search(sql) and not self.reached.is_set():
            self.reached.set()
            self.resume.wait(WAIT_SECONDS)


class PausingSession:
    def __init__(self, session: Any, pause: Pause) -> None:
        self._session = session
        self._pause = pause

    def execute(self, statement: Any, *args: Any, **options: Any) -> Any:
        result = self._session.execute(statement, *args, **options)
        self._pause.after(statement)
        return result

    def scalar(self, statement: Any, *args: Any, **options: Any) -> Any:
        result = self._session.scalar(statement, *args, **options)
        self._pause.after(statement)
        return result


class PausingDatabase:
    def __init__(self, database: Database, pause: Pause) -> None:
        self._database = database
        self._pause = pause

    @contextmanager
    def transaction(self, user_id: UUID) -> Iterator[PausingSession]:
        with self._database.transaction(user_id) as session:
            yield PausingSession(session, self._pause)


def wait_until_waiting(admin_engine: Engine, fragment: str) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        with admin_engine.connect() as connection:
            query = {"query": f"%{fragment}%"}
            if connection.execute(WAITING, query).scalar_one():
                return
        time.sleep(0.05)
    raise AssertionError(f"Nothing waits for a lock in a statement with {fragment}")
