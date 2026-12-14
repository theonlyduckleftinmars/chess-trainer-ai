import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from jwt.algorithms import ECAlgorithm
from pydantic import BaseModel
from sqlalchemy import text

from app.deps import UserId, UserSession
from app.envelope import Envelope, ok
from app.explainer import Explainer
from app.jobs import AnalysisQueue, PlayQueue, SyncQueue
from app.lichess_verify import VerifyStates
from app.main import create_app
from app.ratelimit import Counter
from app.settings import Settings, load_settings
from app.vocab import Site

WEB_ORIGIN = "http://localhost:5173"
LEAKY_EMAIL = "someone@example.com"
PUBLISHABLE_KEY = "not-a-real-key"
DATABASE_URL = "postgresql+pg8000://app_api:test-pw@127.0.0.1:1/postgres"
BACKEND = Path(__file__).resolve().parents[1]


class Signer:
    def __init__(self, kid: str | None = None) -> None:
        self.kid = kid or uuid4().hex
        self.private = ec.generate_private_key(ec.SECP256R1())

    def jwk(self) -> dict[str, Any]:
        public = json.loads(ECAlgorithm.to_jwk(self.private.public_key()))
        return {**public, "kid": self.kid, "alg": "ES256", "use": "sig"}

    def token(
        self,
        issuer: str,
        *,
        drop: tuple[str, ...] = (),
        kid: str | None = None,
        **claims: Any,
    ) -> str:
        now = int(time.time())
        body: dict[str, Any] = {
            "iss": f"{issuer}/auth/v1",
            "aud": "authenticated",
            "sub": str(uuid4()),
            "role": "authenticated",
            "is_anonymous": False,
            "iat": now,
            "exp": now + 900,
            **claims,
        }
        for name in drop:
            body.pop(name, None)
        return jwt.encode(
            body,
            self.private,
            algorithm="ES256",
            headers={"kid": kid or self.kid},
        )


USER_PATH = "/auth/v1/user"


class JwksServer:
    def __init__(self) -> None:
        self.keys: list[dict[str, Any]] = []
        self.requests = 0
        self.delay = 0.0
        self.status = 200
        self.user_calls: list[dict[str, str]] = []
        self.user_status = 200
        self.user_location: str | None = None
        self.user_script: Callable[[BaseHTTPRequestHandler], None] | None = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if self.path == USER_PATH:
                    self.answer_user()
                    return
                outer.requests += 1
                time.sleep(outer.delay)
                body = json.dumps({"keys": outer.keys}).encode()
                try:
                    self.send_response(outer.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass

            def answer_user(self) -> None:
                outer.user_calls.append({k.lower(): v for k, v in self.headers.items()})
                try:
                    if outer.user_script is not None:
                        outer.user_script(self)
                        return
                    self.send_response(outer.user_status)
                    if outer.user_location is not None:
                        self.send_header("Location", outer.user_location)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                except OSError:
                    pass

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(
            target=self._server.serve_forever, args=(0.01,), daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class FakeCounter:
    def __init__(self, now: Callable[[], float] = time.monotonic) -> None:
        self.now = now
        self.cells: dict[str, tuple[int, float]] = {}
        self.calls: list[str] = []
        self.failure: Exception | None = None
        self.failing_prefix = ""

    async def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        self.calls.append(key)
        if self.failure is not None and key.startswith(self.failing_prefix):
            raise self.failure
        count, expires = self.cells.get(key, (0, 0.0))
        if expires <= self.now():
            count, expires = 0, self.now() + window_seconds
        self.cells[key] = (count + 1, expires)
        return count + 1, max(1, round(expires - self.now()))


class Echo(BaseModel):
    name: str


def settings_for(supabase_url: str, **overrides: str) -> Settings:
    env = {
        "ENVIRONMENT": "development",
        "DATABASE_URL": DATABASE_URL,
        "SUPABASE_URL": supabase_url,
        "SUPABASE_PUBLISHABLE_KEY": PUBLISHABLE_KEY,
        "WEB_ORIGIN": WEB_ORIGIN,
        "REDIS_URL": "redis://127.0.0.1:1/0",
        **overrides,
    }
    return load_settings(env)


class FakeQueue:
    def __init__(self) -> None:
        self.queued: list[tuple[UUID, UUID]] = []
        self.failure: Exception | None = None
        self.events: list[str] | None = None

    def enqueue(self, sync_id: UUID, user_id: UUID) -> None:
        if self.events is not None:
            self.events.append("enqueue")
        if self.failure is not None:
            raise self.failure
        self.queued.append((sync_id, user_id))


class FakeVerifyStates:
    def __init__(self) -> None:
        self.held: dict[str, tuple[UUID, str]] = {}
        self.failure: Exception | None = None

    def put(self, state: str, user_id: UUID, verifier: str) -> None:
        if self.failure is not None:
            raise self.failure
        self.held[state] = (user_id, verifier)

    def take(self, state: str) -> tuple[UUID, str] | None:
        if self.failure is not None:
            raise self.failure
        return self.held.pop(state, None)


class FakeBackoff:
    def __init__(self) -> None:
        self.resting: set[Site] = set()

    def active(self, site: Site) -> bool:
        return site in self.resting

    def start(self, site: Site) -> None:
        self.resting.add(site)


class FakeDatabase:
    def __init__(self, session: Any, events: list[str] | None = None) -> None:
        self.session = session
        self.opened_for: list[UUID] = []
        self.events = events

    @contextmanager
    def transaction(self, user_id: UUID) -> Iterator[Any]:
        self.opened_for.append(user_id)
        if self.events is not None:
            self.events.append("open")
        try:
            yield self.session
        finally:
            if self.events is not None:
                self.events.append("close")


def build_app(
    settings: Settings,
    counter: Counter,
    queue: SyncQueue | None = None,
    analysis: AnalysisQueue | None = None,
    play: PlayQueue | None = None,
    explainer: Explainer | None = None,
    verify_states: VerifyStates | None = None,
) -> FastAPI:
    app = create_app(
        settings,
        counter,
        queue or FakeQueue(),
        analysis or FakeQueue(),
        play or FakeQueue(),
        explainer,
        verify_states or FakeVerifyStates(),
        FakeBackoff(),
    )

    @app.get("/test/whoami")
    def whoami(user_id: UserId) -> Envelope[dict[str, str]]:
        return ok({"user_id": str(user_id)})

    @app.post("/test/write")
    def write(user_id: UserId) -> Envelope[dict[str, str]]:
        return ok({"user_id": str(user_id)})

    @app.get("/test/items/{item_id}")
    def item(item_id: str) -> Envelope[dict[str, str]]:
        return ok({"id": item_id})

    @app.post("/test/echo")
    def echo(body: Echo) -> Envelope[Echo]:
        return ok(body)

    @app.put("/test/open")
    def open_write() -> Envelope[None]:
        return ok(None)

    @app.get("/test/db")
    def db(session: UserSession) -> Envelope[int]:
        return ok(session.execute(text("select 1")).scalar_one())

    @app.get("/test/boom")
    def boom() -> Envelope[None]:
        raise RuntimeError(f"failed for {LEAKY_EMAIL}")

    return app


@contextmanager
def jwks_server(*signers: Signer) -> Iterator[JwksServer]:
    server = JwksServer()
    server.keys = [signer.jwk() for signer in signers]
    server.start()
    try:
        yield server
    finally:
        server.stop()


def user_of(token: str) -> UUID:
    return UUID(jwt.decode(token, options={"verify_signature": False})["sub"])


def run_with_proxy_variables(code: str, proxy_url: str, *args: str) -> None:
    """Runs `code` in a new process that has the proxy variables from its first
    line, so the app's openers are built with them set."""
    proxy = {name: proxy_url for name in ("http_proxy", "HTTP_PROXY")}
    env = {**os.environ, **proxy, "no_proxy": "", "NO_PROXY": ""}
    done = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-c", code, *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert done.returncode == 0, done.stderr
