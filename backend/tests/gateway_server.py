import json
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from typing import Any

from tests.site_server import Script, SiteServer, json_reply, reply, site_server

TOKEN = "canary-9d41c0e7-" + "a" * 30
FIRST = "1" * 32
SECOND = "2" * 32
COMPLETE = "/v1/complete"
VERDICTS = "/v1/verdicts"


def answer(
    text: str, attempt_id: str = FIRST, target: str = "haiku", cached: bool = False
) -> Script:
    return json_reply(
        {
            "success": True,
            "data": {
                "text": text,
                "attempt_id": attempt_id,
                "target": target,
                "provider": "" if cached else "anthropic",
                "model": "" if cached else "claude-haiku-5-5",
                "cached": cached,
            },
            "error": None,
            "meta": None,
        }
    )


def failure(status: int, code: str, message: str = "refused") -> Script:
    return json_reply(
        {
            "success": False,
            "data": None,
            "error": {"code": code, "message": message, "request_id": "r1"},
            "meta": None,
        },
        status,
    )


def in_turn(*scripts: Script) -> Script:
    waiting = list(scripts)

    def run(handler: BaseHTTPRequestHandler) -> None:
        (waiting.pop(0) if waiting else reply(500))(handler)

    return run


@contextmanager
def gateway(*completes: Script, verdict: Script | None = None) -> Iterator[SiteServer]:
    with site_server() as server:
        server.routes[COMPLETE] = in_turn(*completes)
        server.routes[VERDICTS] = verdict or reply(204, b"")
        yield server


def sent(server: SiteServer, path: str) -> list[dict[str, Any]]:
    return [
        json.loads(seen["body"]) for seen in server.requests if seen["path"] == path
    ]
