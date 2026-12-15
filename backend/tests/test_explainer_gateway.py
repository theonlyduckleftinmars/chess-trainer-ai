import json
import logging
import threading
import time
import traceback
from collections.abc import Iterator
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import explainer_gateway, explanations
from app.explainer import (
    Explained,
    ExplainerError,
    FallbackReason,
    Reply,
    explain_or_template,
)
from app.explainer_gateway import GatewayError, GatewayExplainer
from app.explanation_cache import cache_key
from app.explanation_check import Reason
from app.explanation_prompt import MAX_OUTPUT_TOKENS, PROMPT_VERSION, render
from app.limits import LLM_PROVIDER_CALLS
from tests.conftest import CLIENT_ADDRESS
from tests.fake_provider import GOOD_ANSWERS, FakeProvider, bad_answers, italian_facts
from tests.gateway_server import (
    COMPLETE,
    FIRST,
    SECOND,
    TOKEN,
    VERDICTS,
    answer,
    failure,
    gateway,
    sent,
)
from tests.site_server import (
    SiteServer,
    chunked,
    drip,
    junk,
    reply,
    silent,
    site_server,
)
from tests.support import FakeCounter, JwksServer, build_app, settings_for
from tests.test_explanations import FACTS as GAME_FACTS
from tests.test_explanations import GOOD as GAME_GOOD
from tests.test_explanations import TEMPLATE as GAME_TEMPLATE
from tests.test_explanations import (
    ask,
    asked_for_an_explanation,
    day,
    game_detail,
    params,
    provide,
    reads,
    script,
    user_day_key,
)

REAL = (
    explainer_gateway.ASK_SECONDS,
    explainer_gateway.ASK_AGAIN_SECONDS,
    explainer_gateway.VERDICT_SECONDS,
    explainer_gateway.MAX_RESPONSE_BYTES,
)
ASK = 0.5
ASK_AGAIN = 0.3
VERDICT = 0.2
LONG = 3.0
FACTS = italian_facts()
PROMPT = render(FACTS)
TEMPLATE = FACTS.fact
GOOD, OTHER_GOOD = GOOD_ANSWERS[:2]
REFUSED = bad_answers(FACTS)["illegal_move"]
GAME_REFUSED = "Qa5 was needed."
CANARY = "canary-3c70e1"


@pytest.fixture
def client(jwks: JwksServer, counter: FakeCounter) -> Iterator[TestClient]:
    settings = settings_for(
        jwks.url,
        LLM_PROVIDER="gateway",
        GATEWAY_URL="http://127.0.0.1:8080",
        GATEWAY_TOKEN=TOKEN,
    )
    with TestClient(
        build_app(settings, counter),
        client=CLIENT_ADDRESS,
        raise_server_exceptions=False,
    ) as running:
        yield running


@pytest.fixture(autouse=True)
def short_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(explainer_gateway, "ASK_SECONDS", ASK)
    monkeypatch.setattr(explainer_gateway, "ASK_AGAIN_SECONDS", ASK_AGAIN)
    monkeypatch.setattr(explainer_gateway, "VERDICT_SECONDS", VERDICT)


def explainer_for(server: SiteServer) -> GatewayExplainer:
    return GatewayExplainer(server.url, SecretStr(TOKEN))


def closed_port_url() -> str:
    with site_server() as server:
        return server.url


def failed_with(server: SiteServer) -> BaseException:
    with pytest.raises(Exception) as caught:
        explainer_for(server).explain(PROMPT)
    return caught.value


class Hung:
    """An opener that never gets as far as a connection, as when a name lookup
    hangs, which no per-read timeout of the client covers.
    """

    def __init__(self) -> None:
        self.release = threading.Event()

    def open(self, request: object, timeout: float) -> object:
        self.release.wait(LONG)
        raise OSError


def hung_explainer() -> tuple[GatewayExplainer, Hung]:
    explainer = GatewayExplainer("http://127.0.0.1:1", SecretStr(TOKEN))
    hung = Hung()
    cast(Any, explainer)._opener = hung
    return explainer, hung


def test_the_limits_are_the_designed_ones() -> None:
    assert REAL == (12.0, 8.0, 1.0, 64 * 1024)
    assert (GatewayExplainer.provider, GatewayExplainer.model) == (
        "gateway",
        "explain",
    )


def test_an_answer_is_a_reply_with_its_attempt_and_the_target_that_gave_it() -> None:
    with gateway(answer(GOOD, SECOND, "haiku")) as server:
        given = explainer_for(server).explain(PROMPT)

    assert given == Reply(GOOD, SECOND, "haiku")


@pytest.mark.parametrize(
    "script_",
    [
        answer(GOOD, cached=True, target="cache"),
        reply(
            200,
            json.dumps(
                {
                    "success": True,
                    "data": {"text": GOOD, "attempt_id": FIRST, "target": "cache"},
                }
            ).encode(),
        ),
    ],
)
def test_a_cached_answer_needs_no_provider_or_model(script_: Any) -> None:
    with gateway(script_) as server:
        given = explainer_for(server).explain(PROMPT)

    assert given == Reply(GOOD, FIRST, "cache")


def test_the_call_is_one_authenticated_json_post_with_exactly_the_five_fields() -> None:
    with gateway(answer(GOOD)) as server:
        explainer_for(server).explain(PROMPT)

    [seen] = server.requests
    assert (seen["method"], seen["path"]) == ("POST", COMPLETE)
    assert seen["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert seen["headers"]["Content-Type"] == "application/json"
    assert not {"Cookie", "Proxy-Authorization"} & set(seen["headers"])
    [body] = sent(server, COMPLETE)
    assert set(body) == {"feature", "system", "user", "max_tokens", "exclude"}
    assert body == {
        "feature": "explain",
        "system": PROMPT.system,
        "user": PROMPT.user,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "exclude": [],
    }


def test_what_to_leave_out_is_sent_as_the_exclude_list() -> None:
    with gateway(answer(GOOD)) as server:
        explainer_for(server).explain(PROMPT, ("haiku", "cache"))

    assert sent(server, COMPLETE)[0]["exclude"] == ["haiku", "cache"]


@pytest.mark.parametrize(
    ("script_", "reason"),
    [
        (failure(429, "budget_exhausted"), "rate_limited"),
        (failure(503, "all_failed"), "unavailable"),
        (failure(503, "store_unavailable"), "unavailable"),
        (failure(504, "deadline"), "timeout"),
    ],
)
def test_the_statuses_the_gateway_names_become_a_provider_reason(
    script_: Any, reason: str
) -> None:
    with gateway(script_) as server:
        error = failed_with(server)

    assert isinstance(error, ExplainerError)
    assert error.reason == reason


@pytest.mark.parametrize(
    "script_",
    [
        failure(400, "bad_request"),
        failure(401, "unauthorized"),
        failure(404, "not_found"),
        failure(405, "method_not_allowed"),
        failure(413, "payload_too_large"),
        failure(422, "invalid_request"),
        failure(500, "internal_error"),
        failure(502, "all_failed"),
        failure(429, "internal_error"),
        failure(503, "deadline"),
        failure(504, "all_failed"),
        failure(500, "all_failed"),
        failure(429, "something_else"),
        failure(503, "ALL_FAILED"),
        reply(401, b"Unauthorized"),
        reply(500, b""),
        reply(503, b'{"error": "all_failed"}'),
        reply(503, b'{"success": false, "error": {"code": ["all_failed"]}}'),
        reply(503, b'{"success": true, "error": {"code": "all_failed"}}'),
        reply(503, b"[" * 60_000),
        reply(204, b""),
        reply(201, b"{}"),
    ],
)
def test_any_other_status_is_a_plain_error_and_never_a_provider_reason(
    script_: Any,
) -> None:
    with gateway(script_) as server:
        error = failed_with(server)

    assert isinstance(error, GatewayError)
    assert not isinstance(error, ExplainerError)


def answer_body(**data: Any) -> bytes:
    fields = {"text": "x", "attempt_id": FIRST, "target": "haiku", **data}
    return json.dumps(
        {"success": True, "data": {k: v for k, v in fields.items() if v is not None}}
    ).encode()


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"not json",
        b"[]",
        b"{}",
        b'{"success": true}',
        b'{"success": true, "data": null}',
        answer_body().replace(b"true", b"false"),
        answer_body(text=5),
        answer_body(text=None),
        answer_body(attempt_id=None),
        answer_body(attempt_id="abc"),
        answer_body(attempt_id=FIRST + "\n"),
        answer_body(attempt_id=FIRST.upper().replace("1", "A")),
        answer_body(target=None),
        answer_body(target=""),
        answer_body(target="Haiku"),
        answer_body(target="h" * 33),
        answer_body(target="-haiku"),
    ],
)
def test_a_200_that_is_not_an_answer_is_a_plain_error(body: bytes) -> None:
    with gateway(reply(200, body)) as server:
        error = failed_with(server)

    assert isinstance(error, GatewayError)


@pytest.mark.parametrize(
    "script_",
    [
        answer("x" * explainer_gateway.MAX_RESPONSE_BYTES),
        reply(200, b"x" * (explainer_gateway.MAX_RESPONSE_BYTES + 1)),
        failure(503, "all_failed", "x" * explainer_gateway.MAX_RESPONSE_BYTES),
        reply(500, b"x" * (explainer_gateway.MAX_RESPONSE_BYTES + 1)),
        chunked(b"x" * (explainer_gateway.MAX_RESPONSE_BYTES + 1)),
    ],
)
def test_a_body_over_64_kib_is_a_plain_error_for_an_answer_and_an_error_alike(
    script_: Any,
) -> None:
    with gateway(script_) as server:
        error = failed_with(server)

    assert isinstance(error, GatewayError)


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_is_never_followed_and_is_a_plain_error(status: int) -> None:
    with gateway() as server:
        server.routes[COMPLETE] = reply(
            status, headers={"Location": f"{server.url}/next"}
        )
        server.routes["/next"] = answer(GOOD)
        error = failed_with(server)

    assert isinstance(error, GatewayError)
    assert [seen["path"] for seen in server.requests] == [COMPLETE]


def test_a_gateway_that_goes_quiet_is_a_timeout_within_the_limit() -> None:
    with gateway() as server:
        server.routes[COMPLETE] = silent
        started = time.monotonic()
        error = failed_with(server)

    assert isinstance(error, ExplainerError)
    assert error.reason == "timeout"
    assert time.monotonic() - started < ASK + 1


def test_a_gateway_that_drips_bytes_is_a_timeout_within_the_limit() -> None:
    with gateway() as server:
        server.routes[COMPLETE] = drip
        started = time.monotonic()
        error = failed_with(server)

    assert isinstance(error, ExplainerError)
    assert error.reason == "timeout"
    assert time.monotonic() - started < ASK + 1


def test_a_name_lookup_or_connect_that_hangs_is_a_timeout_within_the_limit() -> None:
    explainer, hung = hung_explainer()
    started = time.monotonic()

    with pytest.raises(ExplainerError) as caught:
        explainer.explain(PROMPT)

    hung.release.set()
    assert caught.value.reason == "timeout"
    assert time.monotonic() - started < ASK + 1


def test_an_ask_again_has_its_own_shorter_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(explainer_gateway, "ASK_SECONDS", LONG)
    with gateway(silent) as server:
        started = time.monotonic()
        with pytest.raises(ExplainerError) as caught:
            explainer_for(server).explain(PROMPT, ("haiku",))

    assert caught.value.reason == "timeout"
    assert time.monotonic() - started < ASK_AGAIN + 1


def test_a_connection_that_is_refused_is_unavailable() -> None:
    with pytest.raises(ExplainerError) as caught:
        GatewayExplainer(closed_port_url(), SecretStr(TOKEN)).explain(PROMPT)

    assert caught.value.reason == "unavailable"


@pytest.mark.parametrize("script_", [lambda handler: None, junk])
def test_a_connection_that_is_dropped_or_not_http_is_unavailable(script_: Any) -> None:
    with gateway() as server:
        server.routes[COMPLETE] = script_
        error = failed_with(server)

    assert isinstance(error, ExplainerError)
    assert error.reason == "unavailable"


def test_an_answer_cut_short_is_a_malformed_body() -> None:
    with gateway() as server:
        server.routes[COMPLETE] = reply(200, b'{"success"', declared=500)
        error = failed_with(server)

    assert isinstance(error, GatewayError)


def test_the_gateways_message_and_an_unknown_code_are_never_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with gateway(
        failure(500, CANARY, CANARY), failure(429, "budget_exhausted", CANARY)
    ) as server:
        with caplog.at_level(logging.INFO, logger="app.gateway"):
            for _ in range(2):
                with pytest.raises(Exception):
                    explainer_for(server).explain(PROMPT)

    assert [r.getMessage() for r in caplog.records] == [
        "gateway refused an explanation: status=500 code=unknown",
        "gateway refused an explanation: status=429 code=budget_exhausted",
    ]


def test_a_verdict_is_one_authenticated_post_of_the_attempt_and_the_verdict() -> None:
    with gateway() as server:
        explainer_for(server).verdict(Reply(GOOD, FIRST, "haiku"), Reason.MOVE)

    [seen] = server.requests
    assert (seen["method"], seen["path"]) == ("POST", VERDICTS)
    assert seen["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert sent(server, VERDICTS) == [{"attempt_id": FIRST, "verdict": "move"}]


def test_a_reply_with_no_attempt_takes_no_verdict() -> None:
    with gateway() as server:
        explainer_for(server).verdict(Reply(GOOD), "ok")

    assert server.requests == []


@pytest.mark.parametrize(
    "script_",
    [
        failure(404, "unknown_attempt"),
        failure(422, "unknown_verdict"),
        failure(401, "unauthorized"),
        failure(500, "internal_error"),
        reply(200, b"{}"),
        reply(500, b"x" * 200_000),
        silent,
        drip,
        junk,
        lambda handler: None,
    ],
)
def test_a_verdict_that_fails_is_ignored_within_its_limit(
    script_: Any, caplog: pytest.LogCaptureFixture
) -> None:
    with gateway(verdict=script_) as server:
        with caplog.at_level(logging.INFO, logger="app.gateway"):
            started = time.monotonic()
            explainer_for(server).verdict(Reply(GOOD, FIRST, "haiku"), "ok")

    assert time.monotonic() - started < VERDICT + 1
    assert len(server.requests) == 1
    assert GOOD not in caplog.text


def test_a_verdict_to_a_gateway_that_is_down_or_hangs_is_ignored() -> None:
    GatewayExplainer(closed_port_url(), SecretStr(TOKEN)).verdict(
        Reply(GOOD, FIRST, "haiku"), "ok"
    )
    explainer, hung = hung_explainer()
    started = time.monotonic()

    explainer.verdict(Reply(GOOD, FIRST, "haiku"), "ok")

    hung.release.set()
    assert time.monotonic() - started < VERDICT + 1


def test_a_refused_verdict_is_logged_as_a_status_and_a_known_code(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with gateway(verdict=failure(404, "unknown_attempt", CANARY)) as server:
        with caplog.at_level(logging.INFO, logger="app.gateway"):
            explainer_for(server).verdict(Reply(GOOD, FIRST, "haiku"), "ok")

    assert [r.getMessage() for r in caplog.records] == [
        "gateway refused a verdict: status=404 code=unknown_attempt"
    ]


def test_a_good_answer_passes_and_the_gateway_is_told_ok() -> None:
    with gateway(answer(GOOD)) as server:
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(GOOD, "llm", None)
    assert len(sent(server, COMPLETE)) == 1
    assert sent(server, VERDICTS) == [{"attempt_id": FIRST, "verdict": "ok"}]


def test_a_refused_answer_is_asked_again_without_its_giver_and_the_new_one_shown() -> (
    None
):
    with gateway(answer(REFUSED.text, FIRST), answer(OTHER_GOOD, SECOND)) as server:
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(OTHER_GOOD, "llm", None)
    first, second = sent(server, COMPLETE)
    assert first["exclude"] == []
    assert second["exclude"] == ["haiku"]
    assert (second["system"], second["user"]) == (first["system"], first["user"])
    assert [seen["path"] for seen in server.requests] == [
        COMPLETE,
        VERDICTS,
        COMPLETE,
        VERDICTS,
    ]
    assert sent(server, VERDICTS) == [
        {"attempt_id": FIRST, "verdict": str(REFUSED.reason)},
        {"attempt_id": SECOND, "verdict": "ok"},
    ]


def test_the_verdict_names_the_rule_that_refused_the_answer() -> None:
    for name, (text, reason) in bad_answers(FACTS).items():
        with gateway(answer(text), failure(503, "all_failed")) as server:
            explained = explain_or_template(explainer_for(server), FACTS)

        assert explained == Explained(
            TEMPLATE, "template", cast(FallbackReason, f"check_{reason}")
        ), name
        assert sent(server, VERDICTS) == [
            {"attempt_id": FIRST, "verdict": str(reason)}
        ], name


def test_a_cached_answer_that_is_refused_is_asked_for_again_without_the_cache() -> None:
    with gateway(
        answer(REFUSED.text, FIRST, "cache", True), answer(GOOD, SECOND)
    ) as server:
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(GOOD, "llm", None)
    assert [body["exclude"] for body in sent(server, COMPLETE)] == [[], ["cache"]]
    assert sent(server, VERDICTS)[0] == {
        "attempt_id": FIRST,
        "verdict": str(REFUSED.reason),
    }


@pytest.mark.parametrize(
    "again",
    [failure(503, "all_failed"), failure(429, "budget_exhausted"), silent, junk],
)
def test_a_refused_cached_answer_never_reaches_the_user_when_the_ask_again_fails(
    again: Any,
) -> None:
    with gateway(answer(REFUSED.text, FIRST, "cache", True), again) as server:
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(
        TEMPLATE, "template", cast(FallbackReason, f"check_{REFUSED.reason}")
    )
    assert [body["exclude"] for body in sent(server, COMPLETE)] == [[], ["cache"]]


def test_two_refusals_in_a_row_give_the_first_rule_and_never_a_third_ask() -> None:
    other = bad_answers(FACTS)["tactic"]
    with gateway(
        answer(REFUSED.text, FIRST),
        answer(other.text, SECOND),
        answer(GOOD, "3" * 32),
    ) as server:
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(
        TEMPLATE, "template", cast(FallbackReason, f"check_{REFUSED.reason}")
    )
    assert len(sent(server, COMPLETE)) == 2
    assert [body["verdict"] for body in sent(server, VERDICTS)] == [
        str(REFUSED.reason),
        str(other.reason),
    ]


def test_a_refusal_the_gateway_cannot_answer_again_gives_the_first_rule_and_logs_both(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with gateway(answer(REFUSED.text, FIRST), failure(503, "all_failed")) as server:
        with caplog.at_level(logging.INFO, logger="app.explanations"):
            explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(
        TEMPLATE, "template", cast(FallbackReason, f"check_{REFUSED.reason}")
    )
    assert len(sent(server, COMPLETE)) == 2
    assert len(sent(server, VERDICTS)) == 1
    assert [r.getMessage() for r in caplog.records if r.name == "app.explanations"] == [
        f"explanation fell back to the template: check_{REFUSED.reason}, "
        "ask again: unavailable"
    ]


def test_an_ask_again_that_times_out_ends_the_call_within_its_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(explainer_gateway, "ASK_SECONDS", LONG)
    with gateway(answer(REFUSED.text, FIRST), silent) as server:
        started = time.monotonic()
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained.reason == f"check_{REFUSED.reason}"
    assert time.monotonic() - started < ASK_AGAIN + 1


@pytest.mark.parametrize(
    ("script_", "reason"),
    [
        (failure(429, "budget_exhausted"), "rate_limited"),
        (failure(503, "all_failed"), "unavailable"),
        (failure(503, "store_unavailable"), "unavailable"),
        (failure(504, "deadline"), "timeout"),
        (failure(400, "bad_request"), "provider_error"),
        (failure(401, "unauthorized"), "provider_error"),
        (failure(404, "not_found"), "provider_error"),
        (failure(413, "payload_too_large"), "provider_error"),
        (failure(422, "invalid_request"), "provider_error"),
        (failure(500, "internal_error"), "provider_error"),
        (reply(200, b"not json"), "provider_error"),
        (reply(200, b"{}"), "provider_error"),
        (reply(200, b"x" * 70_000), "provider_error"),
        (reply(302, b"", {"Location": "/elsewhere"}), "provider_error"),
        (silent, "timeout"),
        (drip, "timeout"),
        (junk, "unavailable"),
        (lambda handler: None, "unavailable"),
    ],
)
def test_every_gateway_failure_gives_the_template_with_its_reason_and_no_new_ask(
    script_: Any, reason: str
) -> None:
    with gateway(script_, answer(GOOD)) as server:
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(TEMPLATE, "template", cast(FallbackReason, reason))
    assert len(server.requests) == 1


def test_a_gateway_that_is_down_gives_the_template() -> None:
    explained = explain_or_template(
        GatewayExplainer(closed_port_url(), SecretStr(TOKEN)), FACTS
    )

    assert explained == Explained(TEMPLATE, "template", "unavailable")


def test_a_gateway_that_is_down_for_the_verdict_still_shows_a_good_answer() -> None:
    with gateway(answer(GOOD), verdict=silent) as server:
        explained = explain_or_template(explainer_for(server), FACTS)

    assert explained == Explained(GOOD, "llm", None)


def test_a_first_ask_429_starts_the_busy_window() -> None:
    clock = [100.0]
    gate = explanations.ProviderGate(lambda: clock[0])
    with gateway(failure(429, "budget_exhausted"), answer(GOOD)) as server:
        explained = gate.call(explainer_for(server), FACTS)

    assert explained.reason == "rate_limited"
    assert gate.busy
    assert len(server.requests) == 1


@pytest.mark.parametrize(
    "again",
    [failure(429, "budget_exhausted"), failure(503, "all_failed"), silent],
)
def test_a_failed_ask_again_never_starts_the_busy_window(again: Any) -> None:
    gate = explanations.ProviderGate()
    with gateway(answer(REFUSED.text, FIRST), again) as server:
        explained = gate.call(explainer_for(server), FACTS)

    assert explained.reason == f"check_{REFUSED.reason}"
    assert not gate.busy


def test_the_whole_call_with_its_ask_again_holds_one_slot_and_frees_it() -> None:
    gate = explanations.ProviderGate()
    calls = LLM_PROVIDER_CALLS + 1
    with gateway(*[answer(REFUSED.text), answer(GOOD)] * calls) as server:
        explained = [gate.call(explainer_for(server), FACTS) for _ in range(calls)]

    assert [e.source for e in explained] == ["llm"] * calls


def test_the_token_is_never_in_a_log_an_error_or_a_repr(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    shown: list[str] = []
    scripts = [
        failure(401, "unauthorized", TOKEN),
        failure(503, "all_failed", TOKEN),
        reply(500, TOKEN.encode()),
        reply(200, TOKEN.encode()),
        answer(REFUSED.text),
        silent,
        junk,
    ]
    for script_ in scripts:
        with gateway(script_, failure(503, "all_failed", TOKEN)) as server:
            explainer = explainer_for(server)
            shown += [repr(explainer), str(vars(explainer))]
            try:
                explain_or_template(explainer, FACTS)
                explainer.explain(PROMPT)
            except Exception as error:
                shown += [
                    repr(error),
                    str(error),
                    "".join(traceback.format_exception(error)),
                ]
            explainer.verdict(Reply(GOOD, FIRST, "haiku"), "ok")

    assert caplog.records
    assert TOKEN not in caplog.text
    assert not [text for text in shown if TOKEN in text]
    for secret in (REFUSED.text, TEMPLATE, GOOD, PROMPT.user, CANARY):
        assert secret not in caplog.text


def test_a_settings_token_stays_hidden_in_the_settings_and_the_app(
    client: TestClient,
) -> None:
    app = cast(FastAPI, client.app)

    assert TOKEN not in repr(app.state.settings)
    assert TOKEN not in str(app.state.settings)
    assert TOKEN not in repr(app.state.explainer)
    assert TOKEN not in str(vars(app.state.explainer))
    assert TOKEN not in app.state.settings.model_dump_json()


def test_with_the_gateway_provider_the_app_holds_a_gateway_explainer(
    client: TestClient,
) -> None:
    held = cast(FastAPI, client.app).state.explainer

    assert isinstance(held, GatewayExplainer)
    assert (held.provider, held.model) == ("gateway", "explain")


def test_an_explainer_the_caller_gives_is_kept_over_the_one_from_the_settings(
    jwks: JwksServer, counter: FakeCounter
) -> None:
    provider = FakeProvider()
    settings = settings_for(
        jwks.url,
        LLM_PROVIDER="gateway",
        GATEWAY_URL="http://127.0.0.1:8080",
        GATEWAY_TOKEN=TOKEN,
    )

    assert build_app(settings, counter, explainer=provider).state.explainer is provider


def test_with_the_provider_off_the_app_holds_no_explainer_though_the_gateway_is_set(
    jwks: JwksServer, counter: FakeCounter
) -> None:
    settings = settings_for(
        jwks.url,
        LLM_PROVIDER="none",
        GATEWAY_URL="http://127.0.0.1:8080",
        GATEWAY_TOKEN=TOKEN,
    )

    assert build_app(settings, counter).state.explainer is None


def test_with_the_gateway_provider_the_game_says_the_explain_button_is_available(
    client: TestClient, token: str, session: Any
) -> None:
    data = game_detail(client, token, session)

    assert data["llm_available"] is True


def test_a_flagged_move_is_explained_by_the_gateway_and_stored_as_gateway_explain(
    client: TestClient, token: str, session: Any, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with gateway(answer(GAME_GOOD)) as server:
        provide(client, explainer_for(server))
        script(session, *reads())

        response = ask(client, token)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "half_move": 3,
        "text": GAME_GOOD,
        "source": "llm",
        "reason": None,
    }
    insert = session.execute.call_args_list[4].args[0]
    stored = params(insert)
    assert (stored["provider"], stored["model"]) == ("gateway", "explain")
    assert stored["facts_sha256"] == cache_key(GAME_FACTS, "gateway", "explain")
    assert stored["prompt_version"] == PROMPT_VERSION
    assert sent(server, VERDICTS) == [{"attempt_id": FIRST, "verdict": "ok"}]
    assert TOKEN not in caplog.text
    assert TOKEN not in response.text


def test_a_stored_answer_is_returned_with_no_gateway_call_and_no_verdict(
    client: TestClient, token: str, session: Any
) -> None:
    key = cache_key(GAME_FACTS, "gateway", "explain")
    with gateway(answer(GAME_GOOD)) as server:
        provide(client, explainer_for(server))
        script(session, *reads(stored=(key, GAME_GOOD)))

        response = ask(client, token)

    assert response.json()["data"]["source"] == "llm"
    assert server.requests == []


def test_a_refusal_with_no_other_target_shows_the_template_and_stores_nothing(
    client: TestClient, token: str, session: Any
) -> None:
    with gateway(answer(GAME_REFUSED), failure(503, "all_failed")) as server:
        provide(client, explainer_for(server))
        script(session, *reads())

        response = ask(client, token)

    assert response.json()["data"] == {
        "half_move": 3,
        "text": GAME_TEMPLATE,
        "source": "template",
        "reason": "check_move",
    }
    assert session.execute.call_count == 3
    assert GAME_REFUSED not in response.text


def test_a_refused_cached_answer_never_reaches_the_user(
    client: TestClient, token: str, session: Any
) -> None:
    with gateway(
        answer(GAME_REFUSED, FIRST, "cache", True), failure(503, "all_failed")
    ) as server:
        provide(client, explainer_for(server))
        script(session, *reads())

        response = ask(client, token)

    assert response.json()["data"]["source"] == "template"
    assert GAME_REFUSED not in response.text
    assert session.execute.call_count == 3
    assert [body["exclude"] for body in sent(server, COMPLETE)] == [[], ["cache"]]


def test_one_press_counts_once_against_the_limits_even_with_an_ask_again(
    client: TestClient, token: str, session: Any, counter: FakeCounter
) -> None:
    with gateway(answer(GAME_REFUSED), answer(GAME_GOOD, SECOND)) as server:
        provide(client, explainer_for(server))
        script(session, *reads())

        response = ask(client, token)

    assert response.json()["data"]["source"] == "llm"
    assert len(sent(server, COMPLETE)) == 2
    assert asked_for_an_explanation(counter) == [
        user_day_key(token),
        f"rl:llm:day:{day()}",
        "rl:llm:minute",
    ]


def test_after_a_429_the_next_requests_do_not_reach_the_gateway_for_a_minute(
    client: TestClient, token: str, session: Any
) -> None:
    clock = [1000.0]
    cast(FastAPI, client.app).state.llm_gate = explanations.ProviderGate(
        lambda: clock[0]
    )
    with gateway(failure(429, "budget_exhausted"), answer(GAME_GOOD)) as server:
        provide(client, explainer_for(server))
        script(session, *reads())
        first = ask(client, token)
        script(session, *reads())
        clock[0] += 30
        second = ask(client, token)
        script(session, *reads())
        clock[0] += 31
        third = ask(client, token)

    assert first.json()["data"]["reason"] == "rate_limited"
    assert second.json()["data"]["reason"] == "rate_limited"
    assert third.json()["data"]["source"] == "llm"
    assert len(sent(server, COMPLETE)) == 2
