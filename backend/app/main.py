import os
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel
from redis import Redis as SyncRedis
from redis.asyncio import Redis
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware

from app import (
    account,
    board_vision,
    bot_games,
    chess_accounts,
    explanations,
    games,
    goals,
    lichess_verify,
    puzzle_engine,
    puzzles,
    repertoire,
    syncs,
    weaknesses,
)
from app.auth import TokenVerifier
from app.db import Database, DatabaseConfigError
from app.envelope import Envelope, install_error_handlers, ok
from app.explainer import Explainer
from app.explainer_gateway import GatewayExplainer
from app.jobs import (
    AnalysisQueue,
    PlayQueue,
    RqAnalysisQueue,
    RqPlayQueue,
    RqSyncQueue,
    SyncQueue,
    analysis_queue,
    api_connection,
    play_queue,
    sync_queue,
)
from app.lichess_oauth import LichessOAuth
from app.live_session import SessionCheck
from app.logs import configure_logging
from app.middleware import (
    BodyLimit,
    CatchAll,
    RequestContext,
    SecurityHeaders,
)
from app.ratelimit import (
    Counter,
    IpRateLimit,
    RateLimiter,
    RedisCounter,
    connect_redis,
)
from app.settings import Settings, SettingsError, load_settings
from app.sync_job import Backoff, RedisBackoff

CORS_METHODS = ("GET", "POST", "PUT", "DELETE")
CORS_HEADERS = ("authorization", "content-type")
CORS_MAX_AGE_SECONDS = 600


class Health(BaseModel):
    status: Literal["ok"]


async def health() -> Envelope[Health]:
    return ok(Health(status="ok"))


def create_app(
    settings: Settings,
    counter: Counter | None = None,
    queue: SyncQueue | None = None,
    analysis: AnalysisQueue | None = None,
    play: PlayQueue | None = None,
    explainer: Explainer | None = None,
    verify_states: lichess_verify.VerifyStates | None = None,
    backoff: Backoff | None = None,
) -> FastAPI:
    configure_logging()
    if (
        explainer is None
        and settings.llm_provider == "gateway"
        and settings.gateway_url
        and settings.gateway_token
    ):
        explainer = GatewayExplainer(settings.gateway_url, settings.gateway_token)
    database = Database(
        settings.database_url.get_secret_value(), settings.database_ca_file
    )
    redis_client: Redis | None = None
    if counter is None:
        redis_client = connect_redis(settings.redis_url.get_secret_value())
        counter = RedisCounter(redis_client)
    limiter = RateLimiter(counter)
    queue_redis: SyncRedis | None = None
    if None in (queue, analysis, play, verify_states, backoff):
        queue_redis = api_connection(settings.redis_url.get_secret_value())
        queue = queue or RqSyncQueue(sync_queue(queue_redis))
        analysis = analysis or RqAnalysisQueue(analysis_queue(queue_redis))
        play = play or RqPlayQueue(play_queue(queue_redis))
        verify_states = verify_states or lichess_verify.RedisVerifyStates(queue_redis)
        backoff = backoff or RedisBackoff(queue_redis)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        database.start_keeping_warm()
        try:
            yield
        finally:
            database.dispose()
            if redis_client is not None:
                await redis_client.aclose()
            if queue_redis is not None:
                queue_redis.close()

    docs = settings.development
    app = FastAPI(
        docs_url="/docs" if docs else None,
        redoc_url="/redoc" if docs else None,
        openapi_url="/openapi.json" if docs else None,
        redirect_slashes=False,
        lifespan=lifespan,
        middleware=[
            Middleware(RequestContext),
            Middleware(SecurityHeaders),
            Middleware(
                CORSMiddleware,
                allow_origins=[settings.web_origin],
                allow_methods=CORS_METHODS,
                allow_headers=CORS_HEADERS,
                allow_credentials=False,
                max_age=CORS_MAX_AGE_SECONDS,
            ),
            Middleware(CatchAll),
            Middleware(BodyLimit),
            Middleware(
                IpRateLimit, limiter=limiter, trusted_proxies=settings.trusted_proxies
            ),
        ],
    )
    app.state.settings = settings
    app.state.database = database
    app.state.verifier = TokenVerifier(settings.supabase_url)
    app.state.session_check = SessionCheck(
        settings.supabase_url, settings.supabase_publishable_key.get_secret_value()
    )
    app.state.limiter = limiter
    app.state.sync_queue = queue
    app.state.analysis_queue = analysis
    app.state.play_queue = play
    app.state.explainer = explainer
    app.state.verify_states = verify_states
    app.state.backoff = backoff
    app.state.lichess_oauth = LichessOAuth(settings.import_user_agent)
    app.state.llm_gate = explanations.ProviderGate()
    app.state.puzzle_engine = puzzle_engine.EngineSlot()
    install_error_handlers(app)
    app.add_api_route("/health", health, response_model=Envelope[Health])
    app.include_router(account.router)
    app.include_router(board_vision.router)
    app.include_router(bot_games.router)
    app.include_router(chess_accounts.router)
    app.include_router(explanations.router)
    app.include_router(games.router)
    app.include_router(goals.router)
    app.include_router(lichess_verify.router)
    app.include_router(puzzles.router)
    app.include_router(repertoire.router)
    app.include_router(syncs.router)
    app.include_router(weaknesses.router)
    return app


def app_from_env() -> FastAPI:
    try:
        return create_app(load_settings(os.environ))
    except (SettingsError, DatabaseConfigError, ssl.SSLError) as error:
        raise SystemExit(f"Cannot start: {error}") from None
