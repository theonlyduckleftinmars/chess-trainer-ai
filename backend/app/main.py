import os
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from starlette.middleware import Middleware

from app.auth import TokenVerifier
from app.db import Database, DatabaseConfigError
from app.envelope import Envelope, install_error_handlers, ok
from app.logs import configure_logging
from app.middleware import (
    BodyLimit,
    CatchAll,
    Cors,
    RequestContext,
    SecurityHeaders,
)
from app.ratelimit import Counter, IpRateLimit, RateLimiter, RedisCounter
from app.settings import Settings, SettingsError, load_settings

REDIS_TIMEOUT_SECONDS = 1.0


class Health(BaseModel):
    status: Literal["ok"]


def health() -> Envelope[Health]:
    return ok(Health(status="ok"))


def create_app(settings: Settings, counter: Counter | None = None) -> FastAPI:
    configure_logging()
    database = Database(
        settings.database_url.get_secret_value(), settings.database_ca_file
    )
    redis_client: Redis | None = None
    if counter is None:
        redis_client = Redis.from_url(
            settings.redis_url.get_secret_value(),
            socket_timeout=REDIS_TIMEOUT_SECONDS,
            socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
            retry=Retry(NoBackoff(), 0),
        )
        counter = RedisCounter(redis_client)
    limiter = RateLimiter(counter)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            database.dispose()
            if redis_client is not None:
                await redis_client.aclose()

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
            Middleware(Cors, origin=settings.web_origin),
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
    app.state.limiter = limiter
    install_error_handlers(app)
    app.add_api_route("/health", health, response_model=Envelope[Health])
    return app


def app_from_env() -> FastAPI:
    try:
        return create_app(load_settings(os.environ))
    except (SettingsError, DatabaseConfigError, ssl.SSLError) as error:
        raise SystemExit(f"Cannot start: {error}") from None
