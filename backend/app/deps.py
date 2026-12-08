from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.auth import InvalidToken, KeysUnavailable, TokenVerifier, bearer_token
from app.envelope import ApiError
from app.live_session import SessionCheck, SessionCheckUnavailable
from app.logs import sqlstate
from app.ratelimit import READ_METHODS

UNAUTHORIZED = {"WWW-Authenticate": "Bearer"}
FOREIGN_KEY_VIOLATION = "23503"


def bearer(request: Request) -> str:
    try:
        return bearer_token(request.headers.get("authorization"))
    except InvalidToken:
        raise ApiError(401, headers=UNAUTHORIZED) from None


Token = Annotated[str, Depends(bearer)]


def verified_user(request: Request, token: Token) -> UUID:
    verifier: TokenVerifier = request.app.state.verifier
    try:
        return verifier.user_id(token)
    except InvalidToken:
        raise ApiError(401, headers=UNAUTHORIZED) from None
    except KeysUnavailable:
        raise ApiError(503) from None


async def current_user(
    request: Request, user_id: Annotated[UUID, Depends(verified_user)]
) -> UUID:
    await request.app.state.limiter.check_user(
        user_id, read=request.method in READ_METHODS
    )
    return user_id


UserId = Annotated[UUID, Depends(current_user)]


async def write_user(
    request: Request, user_id: Annotated[UUID, Depends(verified_user)]
) -> UUID:
    await request.app.state.limiter.check_user(user_id, read=False)
    return user_id


def live_user(
    request: Request, user_id: Annotated[UUID, Depends(write_user)], token: Token
) -> UUID:
    check: SessionCheck = request.app.state.session_check
    try:
        live = check.is_live(token)
    except SessionCheckUnavailable:
        raise ApiError(503) from None
    if not live:
        raise ApiError(401, headers=UNAUTHORIZED)
    return user_id


LiveUserId = Annotated[UUID, Depends(live_user)]


def open_session(request: Request, user_id: UserId) -> Iterator[Session]:
    with request.app.state.database.transaction(user_id) as session:
        yield session


UserSession = Annotated[Session, Depends(open_session, scope="function")]


@contextmanager
def user_must_exist() -> Iterator[None]:
    # The only foreign key these writes have is the user, so a violation means the
    # account was deleted while its token was still valid. pg8000 reports it as a
    # ProgrammingError, so the SQLSTATE is checked, not the class
    try:
        yield
    except DBAPIError as error:
        if sqlstate(error) == FOREIGN_KEY_VIOLATION:
            raise ApiError(401, headers=UNAUTHORIZED) from None
        raise
