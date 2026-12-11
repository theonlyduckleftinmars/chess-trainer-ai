import http.client
import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app.outbound import opener

TOTAL_SECONDS = 60.0
READ_SECONDS = 10.0
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
QUICK_SECONDS = 10.0
QUICK_RESPONSE_BYTES = 256 * 1024
CHUNK_BYTES = 64 * 1024
NOT_FOUND = 404
TOO_MANY_REQUESTS = 429

_OPENER = opener()
_REQUESTS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="site-request")


class SiteError(Exception):
    code = "site_unavailable"


class UserNotFound(SiteError):
    code = "unknown_username"


class SiteBusy(SiteError):
    code = "site_busy"


class SiteUnavailable(SiteError):
    code = "site_unavailable"


class BadResponse(SiteError):
    code = "site_bad_response"


class NotFound(BadResponse):
    pass


def download(
    url: str, prefix: str, accept: str, user_agent: str, quick: bool = False
) -> bytes:
    if not url.startswith(prefix):
        raise BadResponse
    stop = threading.Event()
    limit = QUICK_RESPONSE_BYTES if quick else MAX_RESPONSE_BYTES
    request = _REQUESTS.submit(_read, url, accept, user_agent, stop, limit)
    try:
        return request.result(timeout=QUICK_SECONDS if quick else TOTAL_SECONDS)
    except TimeoutError:
        raise SiteUnavailable from None
    finally:
        stop.set()


def json_body(body: bytes) -> object:
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        raise BadResponse from None


def _read(
    url: str, accept: str, user_agent: str, stop: threading.Event, limit: int
) -> bytes:
    request = urllib.request.Request(  # noqa: S310 - the caller checked the prefix
        url, headers={"User-Agent": user_agent, "Accept": accept}
    )
    try:
        with _OPENER.open(request, timeout=READ_SECONDS) as response:
            return _body(response, stop, limit)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == NOT_FOUND:
            raise NotFound from None
        if error.code == TOO_MANY_REQUESTS:
            raise SiteBusy from None
        raise SiteUnavailable from None
    except (OSError, http.client.HTTPException):
        raise SiteUnavailable from None


def _declared_length(response: http.client.HTTPResponse) -> int | None:
    value = response.headers.get("Content-Length", "")
    return int(value) if value.isascii() and value.isdigit() else None


def _body(
    response: http.client.HTTPResponse, stop: threading.Event, limit: int
) -> bytes:
    declared = _declared_length(response)
    if declared is not None and declared > limit:
        raise BadResponse
    chunks: list[bytes] = []
    size = 0
    while chunk := response.read(CHUNK_BYTES):
        if stop.is_set():
            raise SiteUnavailable
        size += len(chunk)
        if size > limit:
            raise BadResponse
        chunks.append(chunk)
    if declared is not None and size != declared:
        raise SiteUnavailable
    return b"".join(chunks)
