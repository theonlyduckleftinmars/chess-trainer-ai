from collections.abc import Mapping
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import Scope

from app.logs import PROBLEMS

UNKNOWN_REQUEST_ID = "unknown"

MESSAGES: dict[int, tuple[str, str]] = {
    400: ("bad_request", "The request could not be understood."),
    401: ("unauthorized", "Sign in again to continue."),
    403: ("forbidden", "You are not allowed to do that."),
    404: ("not_found", "That was not found."),
    405: ("method_not_allowed", "That method is not allowed here."),
    409: ("conflict", "That conflicts with the current state."),
    413: ("payload_too_large", "The request is too large."),
    422: ("invalid_request", "The request is not valid."),
    429: ("rate_limited", "Too many requests. Try again in a moment."),
    500: ("internal_error", "Something went wrong on our side. Try again later."),
    503: ("service_unavailable", "The service is unavailable. Try again shortly."),
}
FALLBACK = ("error", "The request failed.")


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str


class Envelope[T](BaseModel):
    success: bool
    data: T | None = None
    error: ErrorBody | None = None
    meta: dict[str, Any] | None = None


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str | None = None,
        message: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        default_code, default_message = MESSAGES.get(status_code, FALLBACK)
        super().__init__(code or default_code)
        self.status_code = status_code
        self.code = code or default_code
        self.message = message or default_message
        self.headers = dict(headers or {})


def ok[T](data: T, meta: dict[str, Any] | None = None) -> Envelope[T]:
    return Envelope(success=True, data=data, meta=meta)


def request_id_of(scope: Scope) -> str:
    state = scope.get("state")
    if isinstance(state, dict):
        return str(state.get("request_id", UNKNOWN_REQUEST_ID))
    return UNKNOWN_REQUEST_ID


def error_response(
    scope: Scope,
    status_code: int,
    *,
    code: str | None = None,
    message: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    default_code, default_message = MESSAGES.get(status_code, FALLBACK)
    body = Envelope[None](
        success=False,
        error=ErrorBody(
            code=code or default_code,
            message=message or default_message,
            request_id=request_id_of(scope),
        ),
    )
    return JSONResponse(
        body.model_dump(mode="json"),
        status_code=status_code,
        headers=dict(headers or {}),
    )


async def _api_error(request: Request, exc: Exception) -> JSONResponse:
    error = cast(ApiError, exc)
    return error_response(
        request.scope,
        error.status_code,
        code=error.code,
        message=error.message,
        headers=error.headers,
    )


async def _http_error(request: Request, exc: Exception) -> JSONResponse:
    error = cast(HTTPException, exc)
    return error_response(request.scope, error.status_code, headers=error.headers)


async def _invalid_request(request: Request, exc: Exception) -> JSONResponse:
    return error_response(request.scope, 422)


async def _database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    PROBLEMS.error(
        "request_id=%s database unavailable %s",
        request_id_of(request.scope),
        type(exc).__name__,
    )
    return error_response(request.scope, 503)


def install_error_handlers(app: FastAPI) -> None:
    for unavailable in (InterfaceError, OperationalError, PoolTimeoutError):
        app.add_exception_handler(unavailable, _database_unavailable)
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _invalid_request)
