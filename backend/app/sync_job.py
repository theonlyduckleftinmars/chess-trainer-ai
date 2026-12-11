import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from redis import Redis
from rq.timeouts import JobTimeoutException

from app.analysis_store import AnalysisStore
from app.chesscom import ChessCom
from app.db import Database
from app.game_check import ImportedGame
from app.jobs import RqAnalysisQueue, analysis_queue
from app.lichess import Lichess
from app.limits import MAX_GAMES_PER_SYNC, REVIEWS_PER_SYNC
from app.logs import PROBLEMS, configure_logging, describe_error
from app.ratings import SiteRating
from app.reviews import RedisReviews, Reviews
from app.settings import load_settings
from app.site_http import SiteBusy, SiteError, UserNotFound
from app.sync_state import TIMED_OUT
from app.sync_store import AccountGone, AccountNotVerified, NewGame, SyncGone, SyncStore
from app.vocab import Site

BUSY_SECONDS = 60
BUSY_KEY = "rl:site:{site}:busy"
INTERNAL_ERROR = "internal_error"
ACCOUNT_NOT_LINKED = "account_not_linked"
ACCOUNT_NOT_VERIFIED = "account_not_verified"
SCHEDULED_OVERLAP = timedelta(days=3)


class SiteClient(Protocol):
    def valid_username(self, username: str) -> bool: ...

    def pages(
        self, username: str, since: datetime | None
    ) -> Iterator[list[object]]: ...

    def to_game(self, entry: object, username: str) -> ImportedGame | None: ...

    def ratings(self, username: str) -> list[SiteRating]: ...


class Store(Protocol):
    def claim(self, user_id: UUID, sync_id: UUID) -> Site | None: ...

    def tag_untagged(self, user_id: UUID) -> None: ...

    def username(self, user_id: UUID, site: Site) -> str | None: ...

    def last_synced_at(self, user_id: UUID, site: Site) -> datetime | None: ...

    def save(
        self,
        user_id: UUID,
        sync_id: UUID,
        site: Site,
        games: Sequence[ImportedGame],
        skipped: int,
    ) -> list[NewGame]: ...

    def finish(self, user_id: UUID, sync_id: UUID, site: Site) -> None: ...

    def save_ratings(
        self, user_id: UUID, site: Site, ratings: Sequence[SiteRating]
    ) -> None: ...

    def fail(
        self,
        user_id: UUID,
        sync_id: UUID,
        code: str,
        switch_off: Site | None = None,
    ) -> None: ...


class Backoff(Protocol):
    def active(self, site: Site) -> bool: ...

    def start(self, site: Site) -> None: ...


class RedisBackoff:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    def active(self, site: Site) -> bool:
        return bool(self._redis.exists(BUSY_KEY.format(site=site)))

    def start(self, site: Site) -> None:
        self._redis.set(BUSY_KEY.format(site=site), 1, ex=BUSY_SECONDS)


def real_clients(user_agent: str) -> Mapping[Site, SiteClient]:
    return {"chesscom": ChessCom(user_agent), "lichess": Lichess(user_agent)}


SITE_CLIENTS: Callable[[str], Mapping[Site, SiteClient]] = real_clients


def _since(store: Store, user_id: UUID, site: Site, scheduled: bool) -> datetime | None:
    last = store.last_synced_at(user_id, site) if scheduled else None
    return None if last is None else last - SCHEDULED_OVERLAP


def _import(
    store: Store,
    client: SiteClient,
    user_id: UUID,
    sync_id: UUID,
    site: Site,
    scheduled: bool,
) -> tuple[str, list[NewGame]]:
    username = store.username(user_id, site)
    if username is None:
        raise AccountGone
    if not client.valid_username(username):
        raise UserNotFound
    seen = 0
    imported: list[NewGame] = []
    for page in client.pages(username, _since(store, user_id, site, scheduled)):
        games: list[ImportedGame] = []
        skipped = 0
        for entry in page:
            if seen + len(games) == MAX_GAMES_PER_SYNC:
                break
            game = client.to_game(entry, username)
            if game is None:
                skipped += 1
            else:
                games.append(game)
        seen += len(games)
        imported += store.save(user_id, sync_id, site, games, skipped)
        if seen == MAX_GAMES_PER_SYNC:
            break
    store.finish(user_id, sync_id, site)
    return username, imported


def _review_newest(reviews: Reviews, user_id: UUID, imported: list[NewGame]) -> None:
    newest = sorted(imported, key=lambda game: (game.played_at, game.id), reverse=True)
    try:
        reviews.queue(user_id, [game.id for game in newest[:REVIEWS_PER_SYNC]])
    except Exception as error:
        PROBLEMS.error("reviews not queued %s", describe_error(error))


def _fetch_ratings(
    store: Store,
    client: SiteClient,
    backoff: Backoff,
    user_id: UUID,
    site: Site,
    username: str,
) -> None:
    if backoff.active(site):
        raise SiteBusy
    try:
        found = client.ratings(username)
    except SiteBusy:
        backoff.start(site)
        raise
    store.save_ratings(user_id, site, found)


def _refresh_ratings(
    store: Store,
    client: SiteClient,
    backoff: Backoff,
    user_id: UUID,
    site: Site,
    username: str,
) -> None:
    try:
        _fetch_ratings(store, client, backoff, user_id, site, username)
    except Exception as error:
        code = error.code if isinstance(error, SiteError) else INTERNAL_ERROR
        PROBLEMS.warning("ratings refresh failed site=%s error=%s", site, code)


def run(
    sync_id: UUID,
    user_id: UUID,
    store: Store,
    clients: Mapping[Site, SiteClient],
    backoff: Backoff,
    reviews: Reviews,
    scheduled: bool = False,
) -> None:
    site = store.claim(user_id, sync_id)
    if site is None:
        return
    switch_off = site if scheduled else None
    try:
        if backoff.active(site):
            store.fail(user_id, sync_id, SiteBusy.code)
            return
        store.tag_untagged(user_id)
        username, imported = _import(
            store, clients[site], user_id, sync_id, site, scheduled
        )
    except SyncGone:
        return
    except AccountGone:
        store.fail(user_id, sync_id, ACCOUNT_NOT_LINKED, switch_off)
    except AccountNotVerified:
        store.fail(user_id, sync_id, ACCOUNT_NOT_VERIFIED)
    except SiteError as error:
        if isinstance(error, SiteBusy):
            backoff.start(site)
        gone = isinstance(error, UserNotFound)
        store.fail(user_id, sync_id, error.code, switch_off if gone else None)
    except JobTimeoutException:
        store.fail(user_id, sync_id, TIMED_OUT)
    except Exception as error:
        PROBLEMS.error("sync failed %s", describe_error(error))
        store.fail(user_id, sync_id, INTERNAL_ERROR)
    else:
        if imported:
            _review_newest(reviews, user_id, imported)
        _refresh_ratings(store, clients[site], backoff, user_id, site, username)


def sync_games(sync_id: str, user_id: str, scheduled: bool = False) -> None:
    configure_logging()
    settings = load_settings(os.environ)
    database = Database(
        settings.database_url.get_secret_value(), settings.database_ca_file
    )
    redis = Redis.from_url(settings.redis_url.get_secret_value())
    try:
        run(
            UUID(sync_id),
            UUID(user_id),
            SyncStore(database),
            SITE_CLIENTS(settings.import_user_agent),
            RedisBackoff(redis),
            RedisReviews(
                AnalysisStore(database), RqAnalysisQueue(analysis_queue(redis)), redis
            ),
            scheduled,
        )
    finally:
        database.dispose()
        redis.close()
