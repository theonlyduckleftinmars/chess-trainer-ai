import logging
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from redis import Redis
from rq.timeouts import JobTimeoutException

from app import sync_job
from app.game_check import ImportedGame
from app.site_http import (
    BadResponse,
    SiteBusy,
    SiteError,
    SiteUnavailable,
    UserNotFound,
)
from app.sync_job import run
from app.sync_store import AccountGone, SyncGone
from app.vocab import Site

USER = uuid4()
SYNC = uuid4()
CANARY = "canary-3b9e1"


def game(n: int) -> ImportedGame:
    return ImportedGame(
        external_id=f"g-{n}",
        played_at=datetime(2026, 1, 1, tzinfo=UTC),
        time_class="blitz",
        user_color="white",
        result="win",
        user_rating=1500,
        opponent_rating=1400,
        moves="e2e4",
    )


class FakeStore:
    def __init__(
        self,
        site: Site | None = "lichess",
        username: str | None = "alice",
        on_save: Callable[[], None] | None = None,
    ) -> None:
        self.site = site
        self.name = username
        self.on_save = on_save
        self.calls: list[tuple[Any, ...]] = []

    def claim(self, user_id: UUID, sync_id: UUID) -> Site | None:
        self.calls.append(("claim", user_id, sync_id))
        return self.site

    def username(self, user_id: UUID, site: Site) -> str | None:
        self.calls.append(("username", site))
        return self.name

    def save(
        self,
        user_id: UUID,
        sync_id: UUID,
        site: Site,
        games: Sequence[ImportedGame],
        skipped: int,
    ) -> None:
        self.calls.append(("save", [g.external_id for g in games], skipped))
        if self.on_save is not None:
            self.on_save()

    def finish(self, user_id: UUID, sync_id: UUID, site: Site) -> None:
        self.calls.append(("finish", site))

    def fail(self, user_id: UUID, sync_id: UUID, code: str) -> None:
        self.calls.append(("fail", code))

    def kinds(self) -> list[str]:
        return [call[0] for call in self.calls]

    def saved(self) -> list[tuple[list[str], int]]:
        return [(c[1], c[2]) for c in self.calls if c[0] == "save"]


class FakeClient:
    def __init__(
        self,
        pages: Sequence[Sequence[object]] = (),
        valid: bool = True,
        error: BaseException | None = None,
    ) -> None:
        self._pages = pages
        self._valid = valid
        self._error = error
        self.pages_read = 0
        self.asked: list[str] = []

    def valid_username(self, username: str) -> bool:
        return self._valid

    def pages(self, username: str) -> Iterator[list[object]]:
        self.asked.append(username)
        if self._error is not None:
            raise self._error
        for page in self._pages:
            self.pages_read += 1
            yield list(page)

    def to_game(self, entry: object, username: str) -> ImportedGame | None:
        return game(entry) if isinstance(entry, int) else None


class FakeBackoff:
    def __init__(self, active: bool = False) -> None:
        self.is_active = active
        self.started: list[Site] = []

    def active(self, site: Site) -> bool:
        return self.is_active

    def start(self, site: Site) -> None:
        self.started.append(site)


def do(
    client: FakeClient,
    store: FakeStore | None = None,
    backoff: FakeBackoff | None = None,
) -> tuple[FakeStore, FakeBackoff]:
    store = store or FakeStore()
    backoff = backoff or FakeBackoff()
    run(SYNC, USER, store, {"chesscom": client, "lichess": client}, backoff)
    return store, backoff


def test_each_page_is_saved_with_its_skipped_games_and_the_sync_is_finished() -> None:
    client = FakeClient([[1, 2, "junk", 3], ["junk", "junk"], [4]])

    store, _ = do(client)

    assert store.saved() == [(["g-1", "g-2", "g-3"], 1), ([], 2), (["g-4"], 0)]
    assert store.kinds() == ["claim", "username", "save", "save", "save", "finish"]
    assert store.calls[-1] == ("finish", "lichess")
    assert client.asked == ["alice"]


def test_nothing_found_still_finishes() -> None:
    store, _ = do(FakeClient([]))

    assert store.kinds() == ["claim", "username", "finish"]


def test_at_most_100_games_a_sync_and_the_rest_of_the_page_is_not_looked_at() -> None:
    client = FakeClient([list(range(150)), [1000]])

    store, _ = do(client)

    [(saved, skipped)] = store.saved()
    assert len(saved) == 100
    assert saved[0] == "g-0"
    assert saved[-1] == "g-99"
    assert skipped == 0
    assert client.pages_read == 1
    assert store.kinds()[-1] == "finish"


def test_the_limit_counts_across_pages_and_skipped_games_do_not_count() -> None:
    client = FakeClient(
        [list(range(60)) + ["junk"] * 5, list(range(60)), [1000]],
    )

    store, _ = do(client)

    assert [(len(g), s) for g, s in store.saved()] == [(60, 5), (40, 0)]
    assert client.pages_read == 2


def test_a_job_whose_sync_is_not_queued_does_nothing_at_all() -> None:
    client = FakeClient([[1]])

    store, backoff = do(client, FakeStore(site=None))

    assert store.kinds() == ["claim"]
    assert client.asked == []
    assert backoff.started == []


def test_the_job_claims_with_the_ids_it_was_given() -> None:
    store, _ = do(FakeClient([]))

    assert store.calls[0] == ("claim", USER, SYNC)


def test_a_resting_site_fails_the_sync_at_once_without_extending_the_rest() -> None:
    client = FakeClient([[1]])

    store, backoff = do(client, backoff=FakeBackoff(active=True))

    assert store.calls[1:] == [("fail", "site_busy")]
    assert client.asked == []
    assert backoff.started == []


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (UserNotFound(), "unknown_username"),
        (SiteUnavailable(), "site_unavailable"),
        (BadResponse(), "site_bad_response"),
        (SiteBusy(), "site_busy"),
    ],
)
def test_a_site_error_becomes_its_code_on_the_row(error: SiteError, code: str) -> None:
    store, _ = do(FakeClient(error=error))

    assert store.calls[-1] == ("fail", code)
    assert "finish" not in store.kinds()


def test_a_429_starts_the_rest_period_but_other_errors_do_not() -> None:
    _, busy = do(FakeClient(error=SiteBusy()))
    _, other = do(FakeClient(error=SiteUnavailable()))

    assert busy.started == ["lichess"]
    assert other.started == []


def test_an_error_after_some_pages_keeps_what_was_saved() -> None:
    def pages() -> Iterator[list[object]]:
        yield [1, 2]
        raise SiteUnavailable

    client = FakeClient()
    client.pages = lambda username: pages()  # type: ignore[method-assign]

    store, _ = do(client)

    assert store.saved() == [(["g-1", "g-2"], 0)]
    assert store.calls[-1] == ("fail", "site_unavailable")


def test_a_username_the_site_could_not_have_is_unknown_without_any_request() -> None:
    client = FakeClient([[1]], valid=False)

    store, _ = do(client)

    assert store.calls[-1] == ("fail", "unknown_username")
    assert client.asked == []


def test_an_unlinked_account_fails_the_sync_without_any_request() -> None:
    client = FakeClient([[1]])

    store, _ = do(client, FakeStore(username=None))

    assert store.calls[-1] == ("fail", "account_not_linked")
    assert client.asked == []


def test_an_account_that_goes_away_part_way_fails_the_sync() -> None:
    def gone() -> None:
        raise AccountGone

    store, _ = do(FakeClient([[1], [2]]), FakeStore(on_save=gone))

    assert store.kinds() == ["claim", "username", "save", "fail"]
    assert store.calls[-1] == ("fail", "account_not_linked")


def test_a_sync_that_goes_away_part_way_stops_quietly() -> None:
    def gone() -> None:
        raise SyncGone

    client = FakeClient([[1], [2]])

    store, _ = do(client, FakeStore(on_save=gone))

    assert store.kinds() == ["claim", "username", "save"]
    assert client.pages_read == 1


def test_the_job_timeout_is_recorded_on_the_row() -> None:
    store, _ = do(FakeClient(error=JobTimeoutException("slow")))

    assert store.calls[-1] == ("fail", "sync_timed_out")


def test_an_unexpected_error_is_a_general_code_and_the_log_has_no_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.DEBUG):
        store, _ = do(FakeClient(error=RuntimeError(f"failed for {CANARY}")))

    assert store.calls[-1] == ("fail", "internal_error")
    assert CANARY not in caplog.text
    assert "RuntimeError" in caplog.text


def test_a_failure_to_reach_redis_is_a_general_error_not_a_stuck_row() -> None:
    class Broken(FakeBackoff):
        def active(self, site: Site) -> bool:
            raise ConnectionError

    store, _ = do(FakeClient([[1]]), backoff=Broken())

    assert store.calls[-1] == ("fail", "internal_error")


class FakeRedis:
    def __init__(self) -> None:
        self.keys: dict[str, tuple[Any, int | None]] = {}

    def exists(self, key: str) -> int:
        return int(key in self.keys)

    def set(self, key: str, value: Any, ex: int | None = None) -> None:
        self.keys[key] = (value, ex)


def test_the_rest_period_is_a_60_second_key_for_that_site_only() -> None:
    redis = FakeRedis()
    backoff = sync_job.RedisBackoff(redis)  # type: ignore[arg-type]

    backoff.start("chesscom")

    assert redis.keys == {"rl:site:chesscom:busy": (1, 60)}
    assert backoff.active("chesscom") is True
    assert backoff.active("lichess") is False


class Closable:
    def __init__(self) -> None:
        self.closed = False

    def dispose(self) -> None:
        self.closed = True

    def close(self) -> None:
        self.closed = True

    def exists(self, key: str) -> int:
        return 0


def test_the_queue_entry_builds_everything_from_the_environment_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env = {
        "ENVIRONMENT": "development",
        "DATABASE_URL": "postgresql+pg8000://app_api:pw@127.0.0.1:1/postgres",
        "SUPABASE_URL": "http://127.0.0.1:54321",
        "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
        "WEB_ORIGIN": "http://localhost:5173",
        "REDIS_URL": "redis://127.0.0.1:1/0",
        "IMPORT_USER_AGENT": "agent-for-the-test/1.0",
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    database, redis = Closable(), Closable()
    agents: list[str] = []
    store = FakeStore()

    def clients(agent: str) -> dict[Site, FakeClient]:
        agents.append(agent)
        return {"chesscom": FakeClient([[1]]), "lichess": FakeClient([[1]])}

    monkeypatch.setattr(sync_job, "Database", lambda url, ca: database)
    monkeypatch.setattr(Redis, "from_url", lambda url: redis)
    monkeypatch.setattr(sync_job, "SyncStore", lambda db: store)
    monkeypatch.setattr(sync_job, "SITE_CLIENTS", clients)

    logging.getLogger("chess").setLevel(logging.NOTSET)

    sync_job.sync_games(str(SYNC), str(USER))

    assert logging.getLogger("chess").level == logging.CRITICAL
    assert agents == ["agent-for-the-test/1.0"]
    assert store.calls[0] == ("claim", USER, SYNC)
    assert store.kinds()[-1] == "finish"
    assert database.closed
    assert redis.closed


def test_the_queue_entry_cleans_up_even_when_the_job_blows_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "development")
    for name, value in {
        "DATABASE_URL": "postgresql+pg8000://app_api:pw@127.0.0.1:1/postgres",
        "SUPABASE_URL": "http://127.0.0.1:54321",
        "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
        "WEB_ORIGIN": "http://localhost:5173",
        "REDIS_URL": "redis://127.0.0.1:1/0",
    }.items():
        monkeypatch.setenv(name, value)
    database, redis = Closable(), Closable()
    monkeypatch.setattr(sync_job, "Database", lambda url, ca: database)
    monkeypatch.setattr(Redis, "from_url", lambda url: redis)

    with pytest.raises(ValueError, match="badly formed"):
        sync_job.sync_games("not-a-uuid", str(USER))

    assert database.closed
    assert redis.closed
