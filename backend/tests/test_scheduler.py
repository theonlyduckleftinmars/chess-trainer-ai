import logging
import subprocess
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy.pool import NullPool

from app import scheduler
from app.envelope import ApiError
from app.scheduler import Counts, Due
from app.settings import Settings, load_settings
from app.vocab import Site

BACKEND = Path(__file__).resolve().parents[1]
CANARY = "canary-6a2d9"
ENV = {
    "ENVIRONMENT": "development",
    "DATABASE_URL": "postgresql+pg8000://app_api:pw@127.0.0.1:1/postgres",
    "SUPABASE_URL": "http://127.0.0.1:54321",
    "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
    "WEB_ORIGIN": "http://localhost:5173",
    "REDIS_URL": "redis://127.0.0.1:1/0",
}
SETTINGS: Settings = load_settings(ENV)
ONE, TWO, THREE = uuid4(), uuid4(), uuid4()


class FakeConnection:
    def __init__(self, rows: list[Any], statements: list[tuple[str, dict[str, Any]]]):
        self._rows = rows
        self._statements = statements

    def execute(self, statement: Any, parameters: dict[str, Any]) -> MagicMock:
        self._statements.append((str(statement), parameters))
        result = MagicMock()
        result.all.return_value = self._rows
        return result


class FakeEngine:
    def __init__(self, rows: list[Any], fail: bool = False) -> None:
        self.rows = rows
        self.fail = fail
        self.statements: list[tuple[str, dict[str, Any]]] = []
        self.disposed = False

    @contextmanager
    def begin(self) -> Iterator[FakeConnection]:
        if self.fail:
            raise ConnectionRefusedError(CANARY)
        yield FakeConnection(self.rows, self.statements)

    def dispose(self) -> None:
        self.disposed = True


def row(user_id: UUID, site: str) -> Any:
    found = MagicMock()
    found.user_id, found.site = user_id, site
    return found


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeEngine]:
    made = FakeEngine([row(ONE, "lichess"), row(TWO, "chesscom")])
    seen: list[dict[str, Any]] = []

    def create(url: Any, **options: Any) -> FakeEngine:
        seen.append({"url": url, **options})
        return made

    monkeypatch.setattr(scheduler, "create_engine", create)
    made.options = seen  # type: ignore[attr-defined]
    yield made


def test_the_listing_sets_a_local_statement_timeout_then_runs_the_one_fixed_query(
    engine: FakeEngine,
) -> None:
    found = scheduler.due_accounts(SETTINGS)

    assert found == [Due(ONE, "lichess"), Due(TWO, "chesscom")]
    [(timeout, timeout_values), (query, query_values)] = engine.statements
    assert "set_config('statement_timeout'" in timeout
    assert timeout_values == {"timeout": "10000"}
    assert query == str(scheduler.DUE)
    assert "sched.due_auto_syncs(cast(:max_rows as integer))" in query
    assert query_values == {"max_rows": 25}


def test_the_listing_connects_with_no_pool_a_socket_timeout_and_hidden_parameters(
    engine: FakeEngine,
) -> None:
    scheduler.due_accounts(SETTINGS)

    [options] = engine.options  # type: ignore[attr-defined]
    assert options["poolclass"] is NullPool
    assert options["hide_parameters"] is True
    assert options["connect_args"]["timeout"] == 30
    assert options["url"].username == "app_api"


def test_the_listing_closes_its_connection_after_an_answer(engine: FakeEngine) -> None:
    scheduler.due_accounts(SETTINGS)

    assert engine.disposed


def test_the_listing_closes_its_connection_after_a_failure(engine: FakeEngine) -> None:
    engine.fail = True

    with pytest.raises(ConnectionRefusedError):
        scheduler.due_accounts(SETTINGS)

    assert engine.disposed


def test_a_row_with_a_site_that_is_not_ours_is_dropped(engine: FakeEngine) -> None:
    engine.rows = [row(ONE, "lichess"), row(TWO, "elsewhere"), row(THREE, "chesscom")]

    assert scheduler.due_accounts(SETTINGS) == [
        Due(ONE, "lichess"),
        Due(THREE, "chesscom"),
    ]


def test_the_listing_asks_for_at_most_the_per_tick_cap(engine: FakeEngine) -> None:
    scheduler.due_accounts(SETTINGS)
    scheduler.due_accounts(SETTINGS, 3)

    assert [
        values["max_rows"]
        for query, values in engine.statements
        if "max_rows" in values
    ] == [25, 3]
    assert scheduler.AUTO_SYNCS_PER_TICK == 25


class Begun:
    def __init__(self, refusals: dict[UUID, Exception] | None = None) -> None:
        self.refusals = refusals or {}
        self.calls: list[tuple[Any, ...]] = []

    def __call__(
        self, database: Any, queue: Any, user_id: UUID, site: Site, scheduled: bool
    ) -> None:
        self.calls.append((database, queue, user_id, site, scheduled))
        if user_id in self.refusals:
            raise self.refusals[user_id]


class Rest:
    def __init__(self, sites: Sequence[Site] = ()) -> None:
        self.sites = sites

    def active(self, site: Site) -> bool:
        return site in self.sites

    def start(self, site: Site) -> None:
        raise AssertionError("The scheduler never starts a rest period")


def enqueue(
    monkeypatch: pytest.MonkeyPatch,
    begun: Begun,
    due: Sequence[Due],
    rest: Rest | None = None,
) -> Counts:
    monkeypatch.setattr(scheduler, "begin_sync", begun)
    return scheduler.enqueue_due(
        "database",  # type: ignore[arg-type]
        "queue",  # type: ignore[arg-type]
        rest or Rest(),
        due,
    )


def test_every_due_account_is_begun_as_a_scheduled_sync_on_the_given_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    begun = Begun()

    counts = enqueue(monkeypatch, begun, [Due(ONE, "lichess"), Due(TWO, "chesscom")])

    assert counts == Counts(due=2, enqueued=2, skipped=0, busy=0, failed=0)
    assert begun.calls == [
        ("database", "queue", ONE, "lichess", True),
        ("database", "queue", TWO, "chesscom", True),
    ]


def test_a_site_in_its_rest_period_is_left_for_the_next_tick(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    begun = Begun()
    due = [Due(ONE, "lichess"), Due(TWO, "chesscom"), Due(THREE, "lichess")]

    counts = enqueue(monkeypatch, begun, due, Rest(["lichess"]))

    assert counts == Counts(due=3, enqueued=1, skipped=0, busy=2, failed=0)
    assert [call[2] for call in begun.calls] == [TWO]


@pytest.mark.parametrize(
    "refusal",
    [
        ApiError(409, "account_not_linked"),
        ApiError(409, "account_not_verified"),
        ApiError(409, "sync_already_running"),
        ApiError(401),
    ],
)
def test_an_account_deleted_switched_off_or_busy_since_the_listing_is_skipped(
    monkeypatch: pytest.MonkeyPatch, refusal: ApiError
) -> None:
    begun = Begun({TWO: refusal})
    due = [Due(ONE, "lichess"), Due(TWO, "lichess"), Due(THREE, "lichess")]

    counts = enqueue(monkeypatch, begun, due)

    assert counts == Counts(due=3, enqueued=2, skipped=1, busy=0, failed=0)
    assert [call[2] for call in begun.calls] == [ONE, TWO, THREE]


def test_the_first_queue_failure_stops_the_tick_before_any_other_account_is_begun(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    begun = Begun({TWO: ApiError(503)})
    due = [Due(ONE, "lichess"), Due(TWO, "lichess"), Due(THREE, "lichess")]

    counts = enqueue(monkeypatch, begun, due)

    assert counts == Counts(due=3, enqueued=1, skipped=0, busy=0, failed=1)
    assert [call[2] for call in begun.calls] == [ONE, TWO]


def test_another_failure_is_logged_without_its_message_and_the_rest_go_on(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    begun = Begun({ONE: RuntimeError(f"{CANARY} {ONE}")})
    due = [Due(ONE, "lichess"), Due(TWO, "lichess")]

    with caplog.at_level(logging.INFO):
        counts = enqueue(monkeypatch, begun, due)

    assert counts == Counts(due=2, enqueued=1, skipped=0, busy=0, failed=1)
    assert [call[2] for call in begun.calls] == [ONE, TWO]
    [line] = [r.getMessage() for r in caplog.records]
    assert line.startswith("scheduled sync not started RuntimeError at ")
    assert CANARY not in line
    assert str(ONE) not in line


class Wired:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.steps: list[str] = []
        self.redis = MagicMock()
        self.redis.ping.side_effect = lambda: self.steps.append("ping")
        self.redis.close.side_effect = lambda: self.steps.append("close")
        self.counts = Counts(due=3, enqueued=2, skipped=1, busy=0, failed=0)
        self.queues: list[Any] = []
        monkeypatch.setattr(scheduler, "api_connection", lambda url: self.redis)
        monkeypatch.setattr(scheduler, "due_accounts", self.due_accounts)
        monkeypatch.setattr(scheduler, "enqueue_due", self.enqueue_due)

    def due_accounts(self, settings: Settings) -> list[Due]:
        self.steps.append("list")
        return [Due(ONE, "lichess"), Due(TWO, "chesscom"), Due(THREE, "chesscom")]

    def enqueue_due(
        self, database: Any, queue: Any, backoff: Any, due: Sequence[Due]
    ) -> Counts:
        self.steps.append("enqueue")
        self.queues.append((queue, backoff))
        return self.counts


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch) -> Wired:
    return Wired(monkeypatch)


def test_a_tick_checks_redis_before_it_lists_and_closes_redis_at_the_end(
    wired: Wired,
) -> None:
    assert scheduler.tick(SETTINGS, MagicMock()) == 0

    assert wired.steps == ["ping", "list", "enqueue", "close"]


def test_a_tick_queues_on_sync_auto_with_the_scheduled_flag(wired: Wired) -> None:
    scheduler.tick(SETTINGS, MagicMock())

    [(queue, backoff)] = wired.queues
    assert queue._queue.name == "sync-auto"
    assert queue._scheduled is True
    assert backoff._redis is wired.redis


def test_a_tick_logs_one_line_of_counts_and_nothing_that_names_anyone(
    wired: Wired, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        scheduler.tick(SETTINGS, MagicMock())

    [line] = [r.getMessage() for r in caplog.records]
    assert line == "scheduled sync tick due=3 enqueued=2 skipped=1 busy=0 failed=0"
    for name in (ONE, TWO, THREE, "lichess", "chesscom"):
        assert str(name) not in line


def test_a_tick_with_a_failure_ends_with_a_non_zero_code(wired: Wired) -> None:
    wired.counts = Counts(due=1, enqueued=0, skipped=0, busy=0, failed=1)

    assert scheduler.tick(SETTINGS, MagicMock()) == 1


def test_a_tick_that_cannot_reach_redis_lists_nothing_and_touches_no_account(
    wired: Wired,
) -> None:
    wired.redis.ping.side_effect = ConnectionError(CANARY)

    with pytest.raises(ConnectionError):
        scheduler.tick(SETTINGS, MagicMock())

    assert wired.steps == ["close"]


class Database:
    disposed = False

    def dispose(self) -> None:
        self.disposed = True


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> Iterator[Database]:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    database = Database()
    monkeypatch.setattr(scheduler, "Database", lambda url, ca: database)
    monkeypatch.setattr(scheduler, "start_time_limit", lambda seconds: None)
    yield database


def test_main_exits_with_the_code_of_the_tick_and_closes_the_database(
    monkeypatch: pytest.MonkeyPatch, started: Database
) -> None:
    monkeypatch.setattr(scheduler, "tick", lambda settings, database: 0)

    with pytest.raises(SystemExit) as stopped:
        scheduler.main()

    assert stopped.value.code == 0
    assert started.disposed


def test_main_logs_one_line_and_exits_non_zero_when_the_tick_cannot_reach_a_service(
    monkeypatch: pytest.MonkeyPatch,
    started: Database,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def down(settings: Settings, database: Database) -> int:
        raise ConnectionRefusedError(CANARY)

    monkeypatch.setattr(scheduler, "tick", down)

    with caplog.at_level(logging.INFO), pytest.raises(SystemExit) as stopped:
        scheduler.main()

    assert stopped.value.code == 1
    [line] = [r.getMessage() for r in caplog.records]
    assert line.startswith("scheduled sync tick failed ConnectionRefusedError at ")
    assert CANARY not in line
    assert started.disposed


def test_main_starts_the_two_minute_limit_before_anything_else_runs(
    monkeypatch: pytest.MonkeyPatch, started: Database
) -> None:
    steps: list[str] = []
    monkeypatch.setattr(
        scheduler, "start_time_limit", lambda seconds: steps.append(f"limit {seconds}")
    )

    def tick(settings: Settings, database: Database) -> int:
        steps.append("tick")
        return 0

    monkeypatch.setattr(scheduler, "tick", tick)

    with pytest.raises(SystemExit):
        scheduler.main()

    assert steps == ["limit 120.0", "tick"]


def test_a_missing_or_unsafe_setting_stops_the_scheduler_without_printing_values(
    monkeypatch: pytest.MonkeyPatch, started: Database
) -> None:
    monkeypatch.setenv("REDIS_URL", f"http://{CANARY}:{CANARY}@example.com/0")
    monkeypatch.delenv("SUPABASE_URL")
    monkeypatch.setattr(scheduler, "tick", lambda *args: pytest.fail("ticked"))

    with pytest.raises(SystemExit) as stopped:
        scheduler.main()

    message = str(stopped.value)
    assert message.startswith("Cannot start: Invalid settings:")
    assert "REDIS_URL:" in message
    assert "SUPABASE_URL:" in message
    assert CANARY not in message


def test_a_database_without_a_checked_certificate_stops_the_scheduler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in {
        **ENV,
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql+pg8000://app_api:pw@db.example.com:5432/postgres",
        "SUPABASE_URL": "https://abc.supabase.co",
        "WEB_ORIGIN": "https://app.example.com",
        "REDIS_URL": "rediss://:pw@redis.example.com:6380/0",
        "IMPORT_USER_AGENT": "chess-coach/1.0 (+https://app.example.com)",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(scheduler, "tick", lambda *args: pytest.fail("ticked"))

    with pytest.raises(SystemExit) as stopped:
        scheduler.main()

    assert "CA certificate" in str(stopped.value)


def test_the_time_limit_ends_a_stuck_process_with_a_non_zero_code_and_a_log_line() -> (
    None
):
    code = """
import time
from app import scheduler
from app.logs import configure_logging

configure_logging()
scheduler.start_time_limit(0.3)
time.sleep(30)
"""
    done = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-c", code],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )

    assert done.returncode == 1
    [line] = done.stderr.strip().splitlines()
    assert line.endswith("app.problems scheduled sync tick ran past its time limit")


def test_the_limit_and_the_cap_are_the_ruled_values() -> None:
    assert scheduler.TIME_LIMIT_SECONDS == 120
    assert scheduler.AUTO_SYNCS_PER_TICK == 25
