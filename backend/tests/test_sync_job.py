import logging
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from redis import Redis
from rq.timeouts import JobTimeoutException

from app import sync_job
from app.game_check import ImportedGame
from app.ratings import SiteRating
from app.site_http import (
    BadResponse,
    SiteBusy,
    SiteError,
    SiteUnavailable,
    UserNotFound,
)
from app.sync_job import run
from app.sync_store import AccountGone, AccountNotVerified, NewGame, SyncGone
from app.vocab import Site

USER = uuid4()
SYNC = uuid4()
CANARY = "canary-3b9e1"


def played_at(n: int) -> datetime:
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=n)


def game(n: int) -> ImportedGame:
    return ImportedGame(
        external_id=f"g-{n}",
        played_at=played_at(n),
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
        known: set[int] | None = None,
        tag_error: Exception | None = None,
        last_synced: datetime | None = None,
        unverified: bool = False,
        ratings_error: Exception | None = None,
    ) -> None:
        self.unverified = unverified
        self.tag_error = tag_error
        self.last_synced = last_synced
        self.site = site
        self.name = username
        self.on_save = on_save
        self.known = known or set()
        self.events: list[str] = []
        self.calls: list[tuple[Any, ...]] = []
        self.saved_ratings: list[tuple[UUID, Site, list[SiteRating]]] = []
        self.ratings_error = ratings_error
        self.finished_before_ratings: list[bool] = []

    def claim(self, user_id: UUID, sync_id: UUID) -> Site | None:
        self.calls.append(("claim", user_id, sync_id))
        return self.site

    def tag_untagged(self, user_id: UUID) -> None:
        self.calls.append(("tag", user_id))
        if self.tag_error is not None:
            raise self.tag_error

    def username(self, user_id: UUID, site: Site) -> str | None:
        self.calls.append(("username", site))
        if self.unverified:
            raise AccountNotVerified
        return self.name

    def last_synced_at(self, user_id: UUID, site: Site) -> datetime | None:
        self.calls.append(("last_synced_at", site))
        return self.last_synced

    def save(
        self,
        user_id: UUID,
        sync_id: UUID,
        site: Site,
        games: Sequence[ImportedGame],
        skipped: int,
    ) -> list[NewGame]:
        self.calls.append(("save", [g.external_id for g in games], skipped))
        if self.on_save is not None:
            self.on_save()
        numbers = [int(g.external_id.removeprefix("g-")) for g in games]
        return [
            NewGame(game_id(n), played_at(n)) for n in numbers if n not in self.known
        ]

    def finish(self, user_id: UUID, sync_id: UUID, site: Site) -> None:
        self.calls.append(("finish", site))
        self.events.append("finish")

    def save_ratings(
        self, user_id: UUID, site: Site, ratings: Sequence[SiteRating]
    ) -> None:
        self.finished_before_ratings.append("finish" in self.events)
        if self.ratings_error is not None:
            raise self.ratings_error
        self.saved_ratings.append((user_id, site, list(ratings)))

    def fail(
        self,
        user_id: UUID,
        sync_id: UUID,
        code: str,
        switch_off: Site | None = None,
    ) -> None:
        self.calls.append(
            ("fail", code) if switch_off is None else ("fail", code, switch_off)
        )

    def kinds(self) -> list[str]:
        return [call[0] for call in self.calls]

    def saved(self) -> list[tuple[list[str], int]]:
        return [(c[1], c[2]) for c in self.calls if c[0] == "save"]


def game_id(n: int) -> UUID:
    return UUID(int=n + 1)


class FakeReviews:
    def __init__(self, store: FakeStore, error: Exception | None = None) -> None:
        self.store = store
        self.error = error
        self.queued: list[tuple[UUID, list[UUID]]] = []

    def queue(self, user_id: UUID, game_ids: Sequence[UUID]) -> None:
        self.store.events.append("reviews")
        if self.error is not None:
            raise self.error
        self.queued.append((user_id, list(game_ids)))


class FakeClient:
    def __init__(
        self,
        pages: Sequence[Sequence[object]] = (),
        valid: bool = True,
        error: BaseException | None = None,
        rated: Sequence[SiteRating] = (),
        ratings_error: BaseException | None = None,
    ) -> None:
        self._pages = pages
        self._valid = valid
        self._error = error
        self._rated = rated
        self._ratings_error = ratings_error
        self.rated_for: list[str] = []
        self.pages_read = 0
        self.asked: list[str] = []
        self.since: list[datetime | None] = []

    def valid_username(self, username: str) -> bool:
        return self._valid

    def pages(self, username: str, since: datetime | None) -> Iterator[list[object]]:
        self.asked.append(username)
        self.since.append(since)
        if self._error is not None:
            raise self._error
        for page in self._pages:
            self.pages_read += 1
            yield list(page)

    def to_game(self, entry: object, username: str) -> ImportedGame | None:
        return game(entry) if isinstance(entry, int) else None

    def ratings(self, username: str) -> list[SiteRating]:
        self.rated_for.append(username)
        if self._ratings_error is not None:
            raise self._ratings_error
        return list(self._rated)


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
    reviews: FakeReviews | None = None,
    scheduled: bool = False,
) -> tuple[FakeStore, FakeBackoff]:
    store = store or FakeStore()
    backoff = backoff or FakeBackoff()
    reviews = reviews or FakeReviews(store)
    run(
        SYNC,
        USER,
        store,
        {"chesscom": client, "lichess": client},
        backoff,
        reviews,
        scheduled,
    )
    return store, backoff


def test_each_page_is_saved_with_its_skipped_games_and_the_sync_is_finished() -> None:
    client = FakeClient([[1, 2, "junk", 3], ["junk", "junk"], [4]])

    store, _ = do(client)

    assert store.saved() == [(["g-1", "g-2", "g-3"], 1), ([], 2), (["g-4"], 0)]
    assert store.kinds() == [
        "claim",
        "tag",
        "username",
        "save",
        "save",
        "save",
        "finish",
    ]
    assert store.calls[-1] == ("finish", "lichess")
    assert client.asked == ["alice"]


def test_nothing_found_still_finishes() -> None:
    store, _ = do(FakeClient([]))

    assert store.kinds() == ["claim", "tag", "username", "finish"]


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


def test_the_users_unlabelled_games_are_labelled_before_the_site_is_asked() -> None:
    client = FakeClient([[1]])

    store, _ = do(client)

    assert store.calls[:3] == [
        ("claim", USER, SYNC),
        ("tag", USER),
        ("username", "lichess"),
    ]
    assert client.asked == ["alice"]


def test_a_failure_to_label_fails_the_sync_and_the_site_is_never_asked() -> None:
    client = FakeClient([[1]])

    store, _ = do(client, FakeStore(tag_error=RuntimeError("database down")))

    assert store.kinds() == ["claim", "tag", "fail"]
    assert store.calls[-1] == ("fail", "internal_error")
    assert client.asked == []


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
    client.pages = lambda username, since: pages()  # type: ignore[method-assign]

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


@pytest.mark.parametrize("scheduled", [False, True])
def test_an_unverified_account_fails_the_sync_and_keeps_auto_sync_on(
    scheduled: bool,
) -> None:
    client = FakeClient([[1]])

    store, _ = do(client, FakeStore(unverified=True), scheduled=scheduled)

    assert store.calls[-1] == ("fail", "account_not_verified")
    assert client.asked == []


def test_an_account_that_goes_away_part_way_fails_the_sync() -> None:
    def gone() -> None:
        raise AccountGone

    store, _ = do(FakeClient([[1], [2]]), FakeStore(on_save=gone))

    assert store.kinds() == ["claim", "tag", "username", "save", "fail"]
    assert store.calls[-1] == ("fail", "account_not_linked")


def test_a_sync_that_goes_away_part_way_stops_quietly() -> None:
    def gone() -> None:
        raise SyncGone

    client = FakeClient([[1], [2]])

    store, _ = do(client, FakeStore(on_save=gone))

    assert store.kinds() == ["claim", "tag", "username", "save"]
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


def reviewed(client: FakeClient, store: FakeStore | None = None) -> list[UUID]:
    store = store or FakeStore()
    reviews = FakeReviews(store)
    do(client, store, reviews=reviews)
    return [game_id for _, ids in reviews.queued for game_id in ids]


def test_a_finished_sync_queues_reviews_for_the_newest_ten_games_it_imported() -> None:
    queued = reviewed(FakeClient([list(range(40, 15, -1))]))

    assert queued == [game_id(n) for n in range(40, 30, -1)]


def test_the_newest_ten_are_chosen_across_pages_not_page_by_page() -> None:
    queued = reviewed(FakeClient([list(range(0, 8)), list(range(20, 28))]))

    assert queued == [game_id(n) for n in (*range(27, 19, -1), 7, 6)]


def test_games_that_were_already_stored_are_not_reviewed_again() -> None:
    queued = reviewed(FakeClient([[1, 2, 3, 4]]), FakeStore(known={3, 4}))

    assert queued == [game_id(2), game_id(1)]


def test_a_sync_that_imported_nothing_new_queues_nothing() -> None:
    store = FakeStore(known={1, 2})
    reviews = FakeReviews(store)

    do(FakeClient([[1, 2]]), store, reviews=reviews)
    do(FakeClient([]), store, reviews=reviews)

    assert reviews.queued == []
    assert store.events == ["finish", "finish"]


def test_the_reviews_are_queued_for_the_user_after_the_sync_is_finished() -> None:
    store = FakeStore()
    reviews = FakeReviews(store)

    do(FakeClient([[1, 2]]), store, reviews=reviews)

    assert store.events == ["finish", "reviews"]
    assert [user for user, _ in reviews.queued] == [USER]


def test_a_failure_to_queue_reviews_does_not_change_the_finished_sync(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = FakeStore()
    reviews = FakeReviews(store, RuntimeError(f"down {CANARY}"))

    with caplog.at_level(logging.DEBUG):
        do(FakeClient([[1, 2]]), store, reviews=reviews)

    assert store.kinds() == ["claim", "tag", "username", "save", "finish"]
    assert "reviews not queued RuntimeError" in caplog.text
    assert CANARY not in caplog.text


def test_a_sync_that_fails_queues_no_reviews() -> None:
    store = FakeStore()
    reviews = FakeReviews(store)

    do(FakeClient([[1]], valid=False), store, reviews=reviews)
    do(FakeClient(error=SiteBusy()), store, reviews=reviews)

    def gone() -> None:
        raise SyncGone

    do(FakeClient([[1], [2]]), FakeStore(on_save=gone), reviews=reviews)

    assert reviews.queued == []
    assert "reviews" not in store.events


LAST_SYNC = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def test_a_scheduled_sync_asks_for_games_from_three_days_before_the_last_sync() -> None:
    client = FakeClient([[1]])

    store, _ = do(client, FakeStore(last_synced=LAST_SYNC), scheduled=True)

    assert client.since == [LAST_SYNC - timedelta(days=3)]
    assert store.kinds() == [
        "claim",
        "tag",
        "username",
        "last_synced_at",
        "save",
        "finish",
    ]


def test_a_scheduled_sync_of_an_account_never_synced_takes_the_normal_fetch() -> None:
    client = FakeClient([[1]])

    do(client, FakeStore(last_synced=None), scheduled=True)

    assert client.since == [None]


def test_a_manual_sync_never_reads_the_last_sync_and_asks_for_the_newest_games() -> (
    None
):
    client = FakeClient([[1]])

    store, _ = do(client, FakeStore(last_synced=LAST_SYNC))

    assert client.since == [None]
    assert "last_synced_at" not in store.kinds()


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (UserNotFound(), "unknown_username"),
        (AccountGone(), "account_not_linked"),
    ],
)
def test_a_scheduled_sync_switches_auto_sync_off_when_the_account_is_gone(
    error: Exception, code: str
) -> None:
    store, _ = do(FakeClient(error=error), scheduled=True)

    assert store.calls[-1] == ("fail", code, "lichess")


def test_a_username_the_site_could_not_have_switches_a_scheduled_sync_off() -> None:
    store, _ = do(FakeClient([[1]], valid=False), scheduled=True)

    assert store.calls[-1] == ("fail", "unknown_username", "lichess")


@pytest.mark.parametrize(
    "error",
    [
        SiteBusy(),
        SiteUnavailable(),
        BadResponse(),
        JobTimeoutException(),
        RuntimeError(CANARY),
    ],
)
def test_no_other_failure_switches_a_scheduled_sync_off(error: BaseException) -> None:
    store, _ = do(FakeClient(error=error), scheduled=True)

    assert len(store.calls[-1]) == 2


def test_a_site_at_rest_fails_a_scheduled_sync_without_switching_it_off() -> None:
    store, _ = do(FakeClient([[1]]), backoff=FakeBackoff(active=True), scheduled=True)

    assert store.calls[-1] == ("fail", "site_busy")


def test_a_manual_sync_never_switches_auto_sync_off() -> None:
    store, _ = do(FakeClient(error=UserNotFound()))

    assert store.calls[-1] == ("fail", "unknown_username")


def test_the_queue_entry_passes_the_scheduled_flag_to_the_run(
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
    flags: list[bool] = []
    monkeypatch.setattr(sync_job, "Database", lambda url, ca: Closable())
    monkeypatch.setattr(Redis, "from_url", lambda url: Closable())
    monkeypatch.setattr(sync_job, "SyncStore", lambda db: FakeStore())
    monkeypatch.setattr(sync_job, "run", lambda *args, **kwargs: flags.append(args[-1]))

    sync_job.sync_games(str(SYNC), str(USER))
    sync_job.sync_games(str(SYNC), str(USER), scheduled=True)
    sync_job.sync_games(str(SYNC), str(USER), True)

    assert flags == [False, True, True]


RATED = [SiteRating("blitz", 1604, False), SiteRating("rapid", 1688, True)]
FAILED_REFRESH = "ratings refresh failed site=%s error=%s"


class FlippingBackoff(FakeBackoff):
    def __init__(self, first: bool, then: bool) -> None:
        super().__init__()
        self.answers = [first, then]

    def active(self, site: Site) -> bool:
        return self.answers.pop(0)


def refresh_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [m for m in caplog.messages if m.startswith("ratings refresh failed")]


@pytest.mark.parametrize("site", ["chesscom", "lichess"])
@pytest.mark.parametrize("scheduled", [False, True])
def test_a_finished_sync_reads_the_ratings_of_the_synced_name_and_saves_them(
    site: Site, scheduled: bool
) -> None:
    client = FakeClient([[1]], rated=RATED)

    store, _ = do(client, FakeStore(site=site), scheduled=scheduled)

    assert client.rated_for == ["alice"]
    assert store.saved_ratings == [(USER, site, RATED)]
    assert store.finished_before_ratings == [True]


def test_a_sync_that_imported_nothing_still_refreshes_the_ratings() -> None:
    client = FakeClient([], rated=RATED)

    store, _ = do(client)

    assert store.saved_ratings == [(USER, "lichess", RATED)]


def test_the_ratings_are_read_once_a_sync_not_once_a_page() -> None:
    client = FakeClient([[1], [2], [3]], rated=RATED)

    do(client)

    assert client.rated_for == ["alice"]


def test_a_failure_to_queue_reviews_does_not_stop_the_ratings(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = FakeStore()
    reviews = FakeReviews(store, RuntimeError("down"))

    do(FakeClient([[1]], rated=RATED), store, reviews=reviews)

    assert store.saved_ratings == [(USER, "lichess", RATED)]


@pytest.mark.parametrize(
    "client",
    [
        FakeClient([[1]], valid=False, rated=RATED),
        FakeClient(error=SiteBusy(), rated=RATED),
        FakeClient(error=UserNotFound(), rated=RATED),
        FakeClient(error=SiteUnavailable(), rated=RATED),
        FakeClient(error=JobTimeoutException("slow"), rated=RATED),
        FakeClient(error=RuntimeError("boom"), rated=RATED),
    ],
)
def test_a_sync_that_fails_reads_no_ratings(client: FakeClient) -> None:
    store, _ = do(client)

    assert client.rated_for == []
    assert store.saved_ratings == []


@pytest.mark.parametrize(
    "store",
    [
        FakeStore(site=None),
        FakeStore(username=None),
        FakeStore(unverified=True),
        FakeStore(tag_error=RuntimeError("down")),
    ],
)
def test_a_sync_that_is_not_run_reads_no_ratings(store: FakeStore) -> None:
    client = FakeClient([[1]], rated=RATED)

    do(client, store)

    assert client.rated_for == []
    assert store.saved_ratings == []


def test_a_sync_that_goes_away_before_it_finishes_reads_no_ratings() -> None:
    class Gone(FakeStore):
        def finish(self, user_id: UUID, sync_id: UUID, site: Site) -> None:
            raise SyncGone

    client = FakeClient([[1]], rated=RATED)

    store, _ = do(client, Gone())

    assert client.rated_for == []
    assert store.saved_ratings == []


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (UserNotFound(), "unknown_username"),
        (SiteUnavailable(), "site_unavailable"),
        (BadResponse(), "site_bad_response"),
        (SiteBusy(), "site_busy"),
    ],
)
def test_a_site_error_on_the_ratings_is_one_log_line_and_the_sync_stays_done(
    error: SiteError, code: str, caplog: pytest.LogCaptureFixture
) -> None:
    client = FakeClient([[1]], ratings_error=error)

    with caplog.at_level(logging.DEBUG):
        store, _ = do(client)

    assert store.kinds() == ["claim", "tag", "username", "save", "finish"]
    assert store.saved_ratings == []
    assert refresh_lines(caplog) == [
        f"ratings refresh failed site=lichess error={code}"
    ]


@pytest.mark.parametrize("site", ["chesscom", "lichess"])
def test_an_unexpected_error_on_the_ratings_is_a_general_code_and_never_fails_the_sync(
    site: Site, caplog: pytest.LogCaptureFixture
) -> None:
    client = FakeClient([[1]], ratings_error=RuntimeError(f"failed for {CANARY}"))

    with caplog.at_level(logging.DEBUG):
        store, _ = do(client, FakeStore(site=site))

    assert store.calls[-1] == ("finish", site)
    assert refresh_lines(caplog) == [
        f"ratings refresh failed site={site} error=internal_error"
    ]
    assert CANARY not in caplog.text


def test_a_database_error_on_saving_the_ratings_never_fails_the_sync(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = FakeStore(ratings_error=RuntimeError(f"failed for {CANARY}"))

    with caplog.at_level(logging.DEBUG):
        do(FakeClient([[1]], rated=RATED), store)

    assert store.calls[-1] == ("finish", "lichess")
    assert refresh_lines(caplog) == [
        "ratings refresh failed site=lichess error=internal_error"
    ]
    assert CANARY not in caplog.text


def test_a_429_on_the_ratings_starts_the_rest_period_but_other_errors_do_not() -> None:
    _, busy = do(FakeClient([[1]], ratings_error=SiteBusy()))
    _, other = do(FakeClient([[1]], ratings_error=SiteUnavailable()))
    _, fine = do(FakeClient([[1]], rated=RATED))

    assert busy.started == ["lichess"]
    assert other.started == []
    assert fine.started == []


def test_a_site_that_started_resting_during_the_sync_is_not_asked_or_extended(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = FakeClient([[1]], rated=RATED)
    backoff = FlippingBackoff(first=False, then=True)

    with caplog.at_level(logging.DEBUG):
        store, _ = do(client, backoff=backoff)

    assert client.rated_for == []
    assert backoff.started == []
    assert store.saved_ratings == []
    assert store.calls[-1] == ("finish", "lichess")
    assert refresh_lines(caplog) == [
        "ratings refresh failed site=lichess error=site_busy"
    ]


class RedisDown(FakeBackoff):
    def __init__(self, in_active: bool, in_start: bool) -> None:
        super().__init__()
        self.calls = 0
        self.in_active = in_active
        self.in_start = in_start

    def active(self, site: Site) -> bool:
        self.calls += 1
        if self.calls > 1 and self.in_active:
            raise ConnectionError("redis is down")
        return False

    def start(self, site: Site) -> None:
        if self.in_start:
            raise ConnectionError("redis is down")


@pytest.mark.parametrize(
    ("backoff", "error"),
    [
        (RedisDown(in_active=True, in_start=False), None),
        (RedisDown(in_active=False, in_start=True), SiteBusy()),
    ],
)
def test_a_failure_to_reach_redis_for_the_ratings_never_fails_the_sync(
    backoff: RedisDown, error: SiteError | None, caplog: pytest.LogCaptureFixture
) -> None:
    client = FakeClient([[1]], rated=RATED, ratings_error=error)

    with caplog.at_level(logging.DEBUG):
        store, _ = do(client, backoff=backoff)

    assert store.calls[-1] == ("finish", "lichess")
    assert refresh_lines(caplog) == [
        "ratings refresh failed site=lichess error=internal_error"
    ]


def test_the_ratings_never_touch_the_sync_row_after_it_is_finished() -> None:
    store, _ = do(FakeClient([[1]], ratings_error=RuntimeError("boom")))

    assert "fail" not in store.kinds()
    assert store.kinds()[-1] == "finish"
