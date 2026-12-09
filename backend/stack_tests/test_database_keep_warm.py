import threading
import time
from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.db import Database
from stack_tests.api import LOCALHOST
from stack_tests.wire import WireProxy

IDLE_LIMIT_SECONDS = 1.0
WARM_SECONDS = 0.3
PAUSE_SECONDS = 2.5


@pytest.fixture
def pooler(database_url: str) -> Iterator[tuple[WireProxy, str]]:
    url = make_url(database_url)
    with WireProxy(
        url.host or LOCALHOST, url.port or 5432, idle_timeout=IDLE_LIMIT_SECONDS
    ) as proxy:
        through = url.set(host=LOCALHOST, port=proxy.port)
        yield proxy, through.render_as_string(hide_password=False)


@pytest.fixture(autouse=True)
def quick_pings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.db.KEEP_WARM_SECONDS", WARM_SECONDS)


def use(database: Database) -> None:
    with database.transaction(uuid4()) as session:
        session.execute(text("select 1"))


def test_a_connection_the_pooler_closed_for_being_idle_costs_a_new_connection(
    pooler: tuple[WireProxy, str],
) -> None:
    proxy, url = pooler
    database = Database(url)
    use(database)

    time.sleep(PAUSE_SECONDS)
    use(database)

    assert proxy.traffic().connections == 2
    database.dispose()


def test_pinging_idle_connections_keeps_them_from_being_closed_for_being_idle(
    pooler: tuple[WireProxy, str],
) -> None:
    proxy, url = pooler
    database = Database(url)
    database.start_keeping_warm()
    use(database)

    time.sleep(PAUSE_SECONDS)
    before = proxy.traffic()
    use(database)

    assert proxy.traffic().connections == 1
    assert before.statements.count("select 1") >= 3
    database.dispose()


def test_nothing_is_connected_to_keep_warm_when_the_pool_is_empty(
    pooler: tuple[WireProxy, str],
) -> None:
    proxy, url = pooler
    database = Database(url)
    database.start_keeping_warm()

    time.sleep(WARM_SECONDS * 3)

    assert proxy.traffic().connections == 0
    database.dispose()


def keep_warm_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "database-keep-warm"]


def test_disposing_the_database_ends_the_ping_thread_and_stops_the_pings(
    pooler: tuple[WireProxy, str],
) -> None:
    proxy, url = pooler
    before = len(keep_warm_threads())
    database = Database(url)
    database.start_keeping_warm()
    use(database)
    assert len(keep_warm_threads()) == before + 1
    database.dispose()

    deadline = time.monotonic() + 5
    while len(keep_warm_threads()) > before and time.monotonic() < deadline:
        time.sleep(0.01)
    after_dispose = proxy.traffic().statements
    time.sleep(WARM_SECONDS * 3)

    assert len(keep_warm_threads()) == before
    assert proxy.traffic().statements == after_dispose
