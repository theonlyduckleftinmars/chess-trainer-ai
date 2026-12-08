import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.envelope import error_response, ok, request_id_of
from app.logs import ACCESS, PROBLEMS, describe_error

MAX_BODY_BYTES = 64 * 1024
SECURITY_HEADERS = {
    "strict-transport-security": "max-age=31536000; includeSubDomains",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
}
CORS_METHODS = ("GET", "POST", "PUT", "DELETE")
CORS_HEADERS = ("authorization", "content-type")
CORS_MAX_AGE_SECONDS = 600


class RequestContext:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        scope.setdefault("state", {})["request_id"] = uuid4().hex
        started = time.perf_counter()
        status = 500

        async def capture(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            route = getattr(scope.get("route"), "path", "-")
            ACCESS.info(
                "request_id=%s method=%s route=%s status=%d duration_ms=%.1f",
                request_id_of(scope),
                scope["method"],
                route,
                status,
                (time.perf_counter() - started) * 1000,
            )


class SecurityHeaders:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def add(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
            await send(message)

        await self.app(scope, receive, add)


class Cors:
    def __init__(self, app: ASGIApp, origin: str) -> None:
        self.app = app
        self.origin = origin

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        allowed = headers.get("origin") == self.origin
        if scope["method"] == "OPTIONS" and "access-control-request-method" in headers:
            response = (
                self._preflight()
                if allowed and self._acceptable(headers)
                else error_response(
                    scope,
                    403,
                    code="origin_not_allowed",
                    message="That origin is not allowed.",
                )
            )
            await response(scope, receive, send)
            return

        async def add(message: Message) -> None:
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                out.append("vary", "Origin")
                if allowed:
                    out["access-control-allow-origin"] = self.origin
            await send(message)

        await self.app(scope, receive, add)

    def _acceptable(self, headers: Headers) -> bool:
        asked = headers.get("access-control-request-method", "")
        wanted = {
            h.strip().lower()
            for h in headers.get("access-control-request-headers", "").split(",")
            if h.strip()
        }
        return asked in CORS_METHODS and wanted <= set(CORS_HEADERS)

    def _preflight(self) -> JSONResponse:
        return JSONResponse(
            ok(None).model_dump(mode="json"),
            headers={
                "access-control-allow-origin": self.origin,
                "access-control-allow-methods": ", ".join(CORS_METHODS),
                "access-control-allow-headers": ", ".join(CORS_HEADERS),
                "access-control-max-age": str(CORS_MAX_AGE_SECONDS),
                "vary": "Origin",
            },
        )


class CatchAll:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def track(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception as error:
            PROBLEMS.error(
                "request_id=%s unhandled %s",
                request_id_of(scope),
                describe_error(error),
            )
            if not started:
                await error_response(scope, 500)(scope, receive, send)


class BodyLimit:
    def __init__(self, app: ASGIApp, limit: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > self.limit:
            await self._reject(scope, receive, send)
            return
        received = 0
        exceeded = False
        started = False

        async def counted() -> Message:
            nonlocal received, exceeded
            if exceeded:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.limit:
                    exceeded = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded(message: Message) -> None:
            nonlocal started
            if exceeded:
                return
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not exceeded:
                raise
        if exceeded and not started:
            await self._reject(scope, receive, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = error_response(scope, 413, headers={"connection": "close"})
        await response(scope, receive, send)
