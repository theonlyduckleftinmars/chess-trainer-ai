import http.client
import json
import logging
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from app.explainer import RATE_LIMITED, TIMEOUT, UNAVAILABLE, ExplainerError, Reply
from app.explanation_check import Reason
from app.explanation_prompt import MAX_OUTPUT_TOKENS, Prompt
from app.limits import LLM_PROVIDER_CALLS
from app.outbound import opener

LOG = logging.getLogger("app.gateway")

FEATURE = "explain"
ASK_SECONDS = 12.0
ASK_AGAIN_SECONDS = 8.0
VERDICT_SECONDS = 1.0
MAX_RESPONSE_BYTES = 64 * 1024
CHUNK_BYTES = 8 * 1024
OK = 200
NO_CONTENT = 204
UNKNOWN_CODE = "unknown"
KNOWN_CODES = frozenset(
    {
        "bad_request",
        "unauthorized",
        "not_found",
        "method_not_allowed",
        "unknown_attempt",
        "payload_too_large",
        "invalid_request",
        "unknown_verdict",
        "budget_exhausted",
        "internal_error",
        "all_failed",
        "store_unavailable",
        "deadline",
    }
)
FAILURES = {
    (429, "budget_exhausted"): RATE_LIMITED,
    (503, "all_failed"): UNAVAILABLE,
    (503, "store_unavailable"): UNAVAILABLE,
    (504, "deadline"): TIMEOUT,
}

_CALLS = ThreadPoolExecutor(
    max_workers=2 * LLM_PROVIDER_CALLS, thread_name_prefix="gateway"
)


class GatewayError(Exception):
    """The gateway refused the call or answered in a way this client does not
    know, which is a bug here or there and never something the user can fix.
    """


class _Answer(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    text: str
    attempt_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    target: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")


class _Success(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    success: Literal[True]
    data: _Answer


class _Problem(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    code: str


class _Failure(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    success: Literal[False]
    error: _Problem


class GatewayExplainer:
    """Asks the owner's LLM gateway for the explanation of one flagged move, and
    tells it whether Chess Coach's check accepted the answer. It logs a status and
    a known code, never the token, the prompt, the answer or the gateway's message.
    """

    provider = "gateway"
    model = FEATURE

    def __init__(self, url: str, token: SecretStr) -> None:
        self._url = url
        self._token = token
        self._opener = opener()

    def explain(self, prompt: Prompt, exclude: tuple[str, ...] = ()) -> Reply:
        body = {
            "feature": FEATURE,
            "system": prompt.system,
            "user": prompt.user,
            "max_tokens": MAX_OUTPUT_TOKENS,
            "exclude": list(exclude),
        }
        seconds = ASK_AGAIN_SECONDS if exclude else ASK_SECONDS
        try:
            status, payload = self._post("/v1/complete", body, seconds)
        except (OSError, http.client.HTTPException) as error:
            timed_out = isinstance(error, TimeoutError) or isinstance(
                getattr(error, "reason", None), TimeoutError
            )
            raise ExplainerError(TIMEOUT if timed_out else UNAVAILABLE) from None
        if status == OK:
            return _reply(payload)
        code = _code(payload)
        LOG.warning("gateway refused an explanation: status=%d code=%s", status, code)
        reason = FAILURES.get((status, code))
        if reason is None:
            raise GatewayError
        raise ExplainerError(reason)

    def verdict(self, reply: Reply, verdict: Literal["ok"] | Reason) -> None:
        if reply.attempt_id is None:
            return
        body = {"attempt_id": reply.attempt_id, "verdict": str(verdict)}
        try:
            status, payload = self._post("/v1/verdicts", body, VERDICT_SECONDS)
        except Exception as error:
            LOG.warning("gateway verdict not sent: %s", type(error).__name__)
            return
        if status != NO_CONTENT:
            LOG.warning(
                "gateway refused a verdict: status=%d code=%s", status, _code(payload)
            )

    def _post(
        self, path: str, body: dict[str, Any], seconds: float
    ) -> tuple[int, bytes]:
        request = urllib.request.Request(  # noqa: S310 - Settings allows only http
            f"{self._url}{path}",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {self._token.get_secret_value()}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        call = _CALLS.submit(self._exchange, request, seconds)
        try:
            return call.result(timeout=seconds)
        except TimeoutError:
            call.cancel()
            raise

    def _exchange(
        self, request: urllib.request.Request, seconds: float
    ) -> tuple[int, bytes]:
        deadline = time.monotonic() + seconds
        try:
            with self._opener.open(request, timeout=seconds) as response:
                return response.status, _read(response, deadline)
        except urllib.error.HTTPError as error:
            with error:
                return error.code, _read(error, deadline)


def _read(response: Any, deadline: float) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while chunk := response.read1(CHUNK_BYTES):
        size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise GatewayError
        if time.monotonic() > deadline:
            raise TimeoutError
        chunks.append(chunk)
    return b"".join(chunks)


def _reply(payload: bytes) -> Reply:
    try:
        answer = _Success.model_validate_json(payload).data
    except ValidationError:
        LOG.warning("gateway answered with a body that is not an answer")
        raise GatewayError from None
    return Reply(answer.text, answer.attempt_id, answer.target)


def _code(payload: bytes) -> str:
    try:
        code = _Failure.model_validate_json(payload).error.code
    except ValidationError:
        return UNKNOWN_CODE
    return code if code in KNOWN_CODES else UNKNOWN_CODE
