import http.client
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app.logs import PROBLEMS

TOTAL_SECONDS = 5
LIVE = 200
TOO_MANY_REQUESTS = 429
SERVER_ERRORS = range(500, 600)
MAX_CHECKS_AT_ONCE = 8

_CHECKS = ThreadPoolExecutor(
    max_workers=MAX_CHECKS_AT_ONCE, thread_name_prefix="live-session"
)


class SessionCheckUnavailable(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: object,
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


class SessionCheck:
    def __init__(self, supabase_url: str, publishable_key: str) -> None:
        self._url = f"{supabase_url}/auth/v1/user"
        self._key = publishable_key

    def is_live(self, token: str) -> bool:
        check = _CHECKS.submit(self._status, token)
        try:
            status = check.result(timeout=TOTAL_SECONDS)
        except (OSError, http.client.HTTPException) as error:
            check.cancel()
            PROBLEMS.warning(
                "live session check unavailable error=%s", type(error).__name__
            )
            raise SessionCheckUnavailable from None
        if status == TOO_MANY_REQUESTS or status in SERVER_ERRORS:
            PROBLEMS.warning("live session check unavailable status=%s", status)
            raise SessionCheckUnavailable
        return status == LIVE

    def _status(self, token: str) -> int:
        request = urllib.request.Request(  # noqa: S310 - the URL comes from our settings
            self._url,
            headers={
                "Authorization": f"Bearer {token}",
                "apikey": self._key,
                "Accept": "application/json",
            },
        )
        try:
            with _OPENER.open(request, timeout=TOTAL_SECONDS) as response:
                return int(response.status)
        except urllib.error.HTTPError as error:
            error.close()
            return error.code
