from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth import InvalidToken, KeysUnavailable, TokenVerifier, bearer_token
from app.envelope import ApiError
from app.ratelimit import READ_METHODS


def verified_user(request: Request) -> UUID:
    verifier: TokenVerifier = request.app.state.verifier
    try:
        return verifier.user_id(bearer_token(request.headers.get("authorization")))
    except InvalidToken:
        raise ApiError(401, headers={"WWW-Authenticate": "Bearer"}) from None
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


def open_session(request: Request, user_id: UserId) -> Iterator[Session]:
    with request.app.state.database.transaction(user_id) as session:
        yield session


UserSession = Annotated[Session, Depends(open_session, scope="function")]
