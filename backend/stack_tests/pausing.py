import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from sqlalchemy.dialects import postgresql

from app.db import Database

WAIT_SECONDS = 15.0
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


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
