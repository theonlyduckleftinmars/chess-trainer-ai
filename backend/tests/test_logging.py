import logging
import re
import traceback

import chess.pgn
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from app.db import Database
from app.logs import configure_logging, describe_error
from app.settings import SettingsError, load_settings
from tests.support import LEAKY_EMAIL, FakeCounter, JwksServer, build_app, settings_for

CANARY = "canary-91d2c"
METHOD_CANARY = "CANARY-91D2C"
CLIENT_IP = "203.0.113.9"
ACCESS_LINE = re.compile(
    r"^request_id=(?P<id>[0-9a-f]{32}) method=(?P<method>\S+) "
    r"route=(?P<route>\S+) status=(?P<status>\d{3}) duration_ms=(?P<ms>\d+\.\d)$"
)


def access_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "app.access"]


def test_one_line_per_request_with_id_method_route_status_and_duration(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        client.get("/test/items/abc")

    [line] = access_lines(caplog)
    found = ACCESS_LINE.match(line)
    assert found
    assert found["method"] == "GET"
    assert found["route"] == "/test/items/{item_id}"
    assert found["status"] == "200"


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
def test_a_standard_method_is_logged_as_sent(
    client: TestClient, caplog: pytest.LogCaptureFixture, method: str
) -> None:
    with caplog.at_level(logging.INFO):
        client.request(method, "/test/items/abc")

    [line] = access_lines(caplog)
    found = ACCESS_LINE.match(line)
    assert found
    assert found["method"] == method


@pytest.mark.parametrize("method", [METHOD_CANARY, "X" * 200_000, "PROPFIND"])
def test_a_method_that_is_not_a_standard_one_is_logged_as_a_placeholder(
    client: TestClient, caplog: pytest.LogCaptureFixture, method: str
) -> None:
    with caplog.at_level(logging.INFO):
        client.request(method, "/test/items/abc")

    [line] = access_lines(caplog)
    found = ACCESS_LINE.match(line)
    assert found
    assert found["method"] == "-"
    assert len(line) < 200


def test_the_logged_id_is_the_one_the_user_sees(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        response = client.get("/nope")

    [line] = access_lines(caplog)
    found = ACCESS_LINE.match(line)
    assert found
    assert found["id"] == response.json()["error"]["request_id"]
    assert found["route"] == "-"
    assert found["status"] == "404"


def test_errors_are_logged_with_their_final_status(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        client.get("/test/boom")
        client.post("/test/echo", content=b"x" * 70_000)

    statuses = [ACCESS_LINE.match(line)["status"] for line in access_lines(caplog)]  # type: ignore[index]
    assert statuses == ["500", "413"]


def test_a_request_leaves_no_query_string_ip_token_email_or_body_in_any_log(
    client: TestClient, token: str, caplog: pytest.LogCaptureFixture
) -> None:
    secrets = [
        CANARY,
        METHOD_CANARY,
        CLIENT_IP,
        token,
        LEAKY_EMAIL,
        "someone",
        "example.com",
    ]
    with caplog.at_level(logging.DEBUG):
        client.get(f"/test/items/{CANARY}?email={LEAKY_EMAIL}&q={CANARY}")
        client.get(f"/nope/{CANARY}?{CANARY}=1", headers={"X-Forwarded-For": CLIENT_IP})
        client.post(
            "/test/echo",
            content=f'{{"name": 1, "email": "{LEAKY_EMAIL}", "x": "{CANARY}"}}',
            headers={
                "content-type": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        client.get("/test/whoami", headers={"Authorization": f"Bearer {token}x"})
        client.get("/test/boom", headers={"Authorization": f"Bearer {token}"})
        client.request(METHOD_CANARY, "/test/items/abc")

    # httpx2 is the test client's own logger and prints the URLs the test sent
    server = [r for r in caplog.records if not r.name.startswith("httpx2")]
    text = "\n".join(r.getMessage() for r in server)
    assert server
    for secret in secrets:
        assert secret not in text, secret


def test_an_unhandled_error_logs_its_type_and_place_but_not_its_message(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        client.get("/test/boom")

    [problem] = [r for r in caplog.records if r.name == "app.problems"]
    message = problem.getMessage()
    assert "RuntimeError at" in message
    assert message.endswith(":boom")
    assert "support.py" in message
    assert LEAKY_EMAIL not in message
    assert problem.exc_info is None
    assert "Traceback" not in caplog.text


def test_describe_error_keeps_the_type_and_frames_only() -> None:
    try:
        raise ValueError(CANARY)
    except ValueError as error:
        text = describe_error(error)

    assert text.startswith("ValueError at test_logging.py:")
    assert CANARY not in text


def test_a_library_error_shows_our_code_that_led_to_it_and_where_it_broke() -> None:
    try:
        Database("not a url")
    except Exception as error:
        text = describe_error(error)
        raised = traceback.extract_tb(error.__traceback__)[-1]

    assert text.startswith("ArgumentError at db.py:")
    [ours, library] = text.split(" at ", 1)[1].split(" > ")
    assert ours.endswith(":__init__")
    assert library == f"url.py:{raised.lineno}:{raised.name}"


def test_an_error_raised_in_our_code_shows_no_extra_location() -> None:
    try:
        load_settings({})
    except SettingsError as error:
        text = describe_error(error)

    assert re.fullmatch(r"SettingsError at settings\.py:\d+:load_settings", text)


def database_error(fields: object) -> DBAPIError:
    return DBAPIError("select 1", None, Exception(fields))


def test_describe_error_adds_the_sqlstate_of_a_database_error_and_nothing_else() -> (
    None
):
    fields = {
        "S": "ERROR",
        "C": "23505",
        "M": f"duplicate key value violates unique constraint {CANARY}",
        "D": f"Key (external_id)=({CANARY}) already exists.",
    }

    text = describe_error(database_error(fields))

    assert text.startswith("DBAPIError sqlstate=23505 at ")
    assert CANARY not in text


@pytest.mark.parametrize(
    "code",
    [
        "2350",
        "235050",
        "2350a",
        "23 05",
        "23505\n",
        "２３５０５",
        "²³505",
        "",
        None,
        23505,
        ["23505"],
        f"{CANARY}",
    ],
)
def test_a_sqlstate_that_is_not_five_capital_letters_or_digits_is_left_out(
    code: object,
) -> None:
    text = describe_error(database_error({"C": code, "M": CANARY}))

    assert text.startswith("DBAPIError at ")
    assert "sqlstate" not in text
    assert CANARY not in text


@pytest.mark.parametrize("fields", ["23505", ("C", "23505"), {"c": "23505"}, {}, None])
def test_an_error_without_a_field_dictionary_has_no_sqlstate(fields: object) -> None:
    assert "sqlstate" not in describe_error(database_error(fields))


def test_only_database_errors_can_add_a_sqlstate() -> None:
    assert "sqlstate" not in describe_error(Exception({"C": "23505"}))
    assert "sqlstate" not in describe_error(ValueError({"C": "23505"}))


def test_uvicorns_access_log_is_switched_off_even_without_the_flag(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("uvicorn.access").info(
            '%s - "%s %s HTTP/%s" %d', CLIENT_IP, "GET", f"/x?q={CANARY}", "1.1", 200
        )

    assert CANARY not in caplog.text
    assert CLIENT_IP not in caplog.text


def test_sqlalchemy_logging_is_pinned_to_warning_even_if_something_turned_it_up(
    jwks: JwksServer, counter: FakeCounter, caplog: pytest.LogCaptureFixture
) -> None:
    logging.getLogger("sqlalchemy").setLevel(logging.DEBUG)

    build_app(settings_for(jwks.url), counter)

    with caplog.at_level(logging.DEBUG):
        logging.getLogger("sqlalchemy.engine.Engine").info("select %s", CANARY)
    assert CANARY not in caplog.text


def test_the_pgn_parser_does_not_log_the_games_it_rejects(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    from io import StringIO

    pgn = (
        f'[White "{CANARY}"]\n[Black "someone"]\n[Result "1-0"]\n\n'
        f"1. e4 e5 2. Qxz9 {CANARY} 1-0\n"
    )

    with caplog.at_level(logging.DEBUG):
        game = chess.pgn.read_game(StringIO(pgn))

    assert game is not None
    assert CANARY not in caplog.text
    assert not [r for r in caplog.records if r.name.startswith("chess")]


def test_configuring_twice_does_not_repeat_every_line(
    jwks: JwksServer, counter: FakeCounter
) -> None:
    build_app(settings_for(jwks.url), counter)
    build_app(settings_for(jwks.url), counter)
    configure_logging()

    handlers = [
        h
        for h in logging.getLogger("app").handlers
        if getattr(h, "_chess_coach_handler", False)
    ]
    assert len(handlers) == 1
