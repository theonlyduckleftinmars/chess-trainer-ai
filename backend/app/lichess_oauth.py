import http.client
import json
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.logs import PROBLEMS
from app.outbound import opener
from app.site_http import BadResponse, SiteBusy, SiteError, SiteUnavailable

ORIGIN = "https://lichess.org"
AUTHORIZE_URL = f"{ORIGIN}/oauth"
CLIENT_ID = "chess-coach"
TOTAL_SECONDS = 5
MAX_RESPONSE_BYTES = 16 * 1024
MAX_CALLS_AT_ONCE = 4
TOO_MANY_REQUESTS = 429
CLIENT_ERRORS = range(400, 500)

_CALLS = ThreadPoolExecutor(max_workers=MAX_CALLS_AT_ONCE, thread_name_prefix="oauth")
_OPENER = opener()


class CodeRejected(SiteError):
    code = "lichess_code_rejected"


class Token(BaseModel):
    model_config = ConfigDict(extra="ignore")

    token_type: Literal["Bearer"]
    access_token: str = Field(pattern=r"^[A-Za-z0-9_-]{8,256}$")


class Account(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(pattern=r"^[a-z0-9_-]{2,30}$")


class LichessOAuth:
    def __init__(self, user_agent: str, origin: str = ORIGIN) -> None:
        self._user_agent = user_agent
        self._origin = origin

    def exchange(self, code: str, verifier: str, redirect_uri: str) -> str:
        form = urllib.parse.urlencode(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "client_id": CLIENT_ID,
            }
        ).encode()
        body = self._call(
            "POST",
            "/api/token",
            data=form,
            content_type="application/x-www-form-urlencoded",
        )
        return _parse(Token, body).access_token

    def account_id(self, token: str) -> str:
        return _parse(Account, self._call("GET", "/api/account", token=token)).id

    def revoke(self, token: str) -> None:
        try:
            self._call("DELETE", "/api/token", token=token)
        except SiteError as error:
            PROBLEMS.warning("lichess token not revoked error=%s", error.code)

    def _call(
        self,
        method: str,
        path: str,
        token: str | None = None,
        data: bytes | None = None,
        content_type: str | None = None,
    ) -> bytes:
        headers = {"User-Agent": self._user_agent, "Accept": "application/json"}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if content_type is not None:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(  # noqa: S310 - the origin is fixed by us
            self._origin + path, data=data, headers=headers, method=method
        )
        call = _CALLS.submit(_read, request)
        try:
            return call.result(timeout=TOTAL_SECONDS)
        except TimeoutError:
            call.cancel()
            raise SiteUnavailable from None


def _read(request: urllib.request.Request) -> bytes:
    try:
        with _OPENER.open(request, timeout=TOTAL_SECONDS) as response:
            body: bytes = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == TOO_MANY_REQUESTS:
            raise SiteBusy from None
        if error.code in CLIENT_ERRORS:
            raise CodeRejected from None
        raise SiteUnavailable from None
    except (OSError, http.client.HTTPException):
        raise SiteUnavailable from None
    if len(body) > MAX_RESPONSE_BYTES:
        raise BadResponse
    return body


def _parse[M: BaseModel](model: type[M], body: bytes) -> M:
    try:
        return model.model_validate(json.loads(body), strict=True)
    except (ValueError, RecursionError, ValidationError):
        raise BadResponse from None
