import base64
import hashlib
import logging
import secrets
import urllib.parse
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, StringConstraints
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.chess_accounts import COLUMNS, LinkedAccount
from app.deps import UserId
from app.envelope import ApiError, Envelope, ok
from app.lichess_oauth import AUTHORIZE_URL, CLIENT_ID, CodeRejected, LichessOAuth
from app.logs import PROBLEMS, UNIQUE_VIOLATION, sqlstate
from app.models import ChessAccount
from app.ratelimit import RateLimited
from app.site_http import SiteBusy, SiteError

router = APIRouter(prefix="/chess-accounts/lichess/verify")

SITE = "lichess"
RETURN_PATH = "/settings/lichess"
PER_HOUR = 10
HOUR_SECONDS = 3600
STATE_SECONDS = 600
STATE_KEY = "lichess-verify:{state}"
VERIFIER_BYTES = 48
STATE_BYTES = 32
RESULTS = logging.getLogger("app.verify")


class VerifyStates(Protocol):
    def put(self, state: str, user_id: UUID, verifier: str) -> None: ...

    def take(self, state: str) -> tuple[UUID, str] | None: ...


class RedisVerifyStates:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    def put(self, state: str, user_id: UUID, verifier: str) -> None:
        self._redis.set(
            STATE_KEY.format(state=state), f"{user_id}:{verifier}", ex=STATE_SECONDS
        )

    def take(self, state: str) -> tuple[UUID, str] | None:
        raw = self._redis.getdel(STATE_KEY.format(state=state))
        if not isinstance(raw, bytes):
            return None
        owner, _, verifier = raw.decode().partition(":")
        try:
            return UUID(owner), verifier
        except ValueError:
            return None


class Started(BaseModel):
    authorize_url: str


class Finish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    code: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,256}$")]
    state: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _redirect_uri(request: Request) -> str:
    origin: str = request.app.state.settings.web_origin
    return origin + RETURN_PATH


@contextmanager
def _redis_available() -> Iterator[None]:
    try:
        yield
    except (RedisError, OSError) as error:
        PROBLEMS.warning("verify store unavailable error=%s", type(error).__name__)
        raise ApiError(503) from None


def _busy() -> ApiError:
    return ApiError(
        503, "site_busy", "Lichess is busy right now. Try again in a minute."
    )


def _expired() -> ApiError:
    return ApiError(
        400,
        "lichess_state_invalid",
        "That Lichess sign-in expired or was not recognised. Start again.",
    )


def _not_linked() -> ApiError:
    return ApiError(
        409, "account_not_linked", "Link your Lichess account before verifying it."
    )


async def _limit(request: Request, user_id: UUID, step: str) -> None:
    try:
        await request.app.state.limiter.check(
            f"rl:user:{user_id}:lichess-verify-{step}",
            PER_HOUR,
            read=False,
            window_seconds=HOUR_SECONDS,
        )
    except RateLimited as refusal:
        raise ApiError(
            429,
            "verify_limit_reached",
            f"You can try this {PER_HOUR} times an hour. Try again later.",
            headers=refusal.headers,
        ) from None


def _stored_username(request: Request, user_id: UUID) -> str | None:
    with request.app.state.database.transaction(user_id) as session:
        name: str | None = session.scalar(
            select(ChessAccount.username).where(
                ChessAccount.user_id == user_id, ChessAccount.site == SITE
            )
        )
    return name


def _start(request: Request, user_id: UUID) -> Started:
    with _redis_available():
        if request.app.state.backoff.active(SITE):
            raise _busy()
    if _stored_username(request, user_id) is None:
        raise _not_linked()
    state = secrets.token_urlsafe(STATE_BYTES)
    verifier = secrets.token_urlsafe(VERIFIER_BYTES)
    with _redis_available():
        request.app.state.verify_states.put(state, user_id, verifier)
    query = urllib.parse.urlencode(
        {
            "response_type": "code",
            "client_id": CLIENT_ID,
            "redirect_uri": _redirect_uri(request),
            "code_challenge_method": "S256",
            "code_challenge": _challenge(verifier),
            "state": state,
        }
    )
    return Started(authorize_url=f"{AUTHORIZE_URL}?{query}")


def _refusal(error: SiteError, request: Request) -> ApiError:
    if isinstance(error, SiteBusy):
        with _redis_available():
            request.app.state.backoff.start(SITE)
        return _busy()
    if isinstance(error, CodeRejected):
        return _expired()
    return ApiError(
        503, "site_unavailable", "Lichess could not be reached. Try again shortly."
    )


def _mark_verified(request: Request, user_id: UUID, username: str) -> LinkedAccount:
    try:
        with request.app.state.database.transaction(user_id) as session:
            marked = session.execute(
                text("select private.verify_chess_account(:site, :username)"),
                {"site": SITE, "username": username},
            ).scalar_one()
            if not marked:
                raise _not_linked()
            row = session.execute(
                select(*COLUMNS).where(
                    ChessAccount.user_id == user_id, ChessAccount.site == SITE
                )
            ).one()
            return LinkedAccount.model_validate(row)
    except DBAPIError as error:
        if sqlstate(error) == UNIQUE_VIOLATION:
            raise ApiError(
                409,
                "account_claimed",
                "This account is linked to another Chess Coach user.",
            ) from None
        raise


def _finish(request: Request, user_id: UUID, body: Finish) -> LinkedAccount:
    with _redis_available():
        if request.app.state.backoff.active(SITE):
            raise _busy()
        taken = request.app.state.verify_states.take(body.state)
    if taken is None or taken[0] != user_id:
        RESULTS.info("lichess verify result=expired")
        raise _expired()
    username = _stored_username(request, user_id)
    if username is None:
        raise _not_linked()
    oauth: LichessOAuth = request.app.state.lichess_oauth
    try:
        token = oauth.exchange(body.code, taken[1], _redirect_uri(request))
    except SiteError as error:
        RESULTS.info("lichess verify result=failed")
        raise _refusal(error, request) from None
    try:
        if oauth.account_id(token) != username:
            RESULTS.info("lichess verify result=mismatch")
            raise ApiError(
                409,
                "lichess_account_mismatch",
                "You signed in to a different Lichess account than the one you linked.",
            )
        account = _mark_verified(request, user_id, username)
    except SiteError as error:
        RESULTS.info("lichess verify result=failed")
        raise _refusal(error, request) from None
    finally:
        oauth.revoke(token)
    RESULTS.info("lichess verify result=ok")
    return account


@router.post("/start")
async def start(request: Request, user_id: UserId) -> Envelope[Started]:
    await _limit(request, user_id, "start")
    return ok(await run_in_threadpool(_start, request, user_id))


@router.post("/finish")
async def finish(
    body: Finish, request: Request, user_id: UserId
) -> Envelope[LinkedAccount]:
    await _limit(request, user_id, "finish")
    return ok(await run_in_threadpool(_finish, request, user_id, body))
