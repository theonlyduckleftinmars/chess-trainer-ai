import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app import lichess, site_http
from app.game_check import ImportedGame
from app.lichess import Lichess
from app.ratings import SiteRating
from app.site_http import (
    BadResponse,
    NotFound,
    SiteBusy,
    SiteUnavailable,
    UserNotFound,
)
from tests.games import END_TIME, FOOLS_UCI, lichess_entry
from tests.site_server import SiteServer, json_reply, lines_reply, reply, site_server

AGENT = "test-agent/1.0"
QUERY = (
    "max=100&moves=true&tags=false&clocks=false&evals=false&opening=false"
    "&perfType=ultraBullet,bullet,blitz,rapid,classical,correspondence"
)


def pages_from(
    server: SiteServer,
    monkeypatch: pytest.MonkeyPatch,
    username: str = "alice",
    since: datetime | None = None,
) -> list[list[object]]:
    monkeypatch.setattr(lichess, "API_PREFIX", f"{server.url}/api/")
    return list(Lichess(AGENT).pages(username, since))


def game_of(entry: object, username: str = "alice") -> ImportedGame | None:
    return Lichess(AGENT).to_game(entry, username)


def test_the_games_come_in_one_request_in_the_order_the_site_sends_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entries = [lichess_entry(id=f"Game000{n}") for n in range(3)]
    with site_server() as server:
        server.routes["/api/games/user/alice"] = lines_reply(entries)

        pages = pages_from(server, monkeypatch)

        assert pages == [entries]
        [seen] = server.requests
        assert seen["path"] == f"/api/games/user/alice?{QUERY}"
        assert seen["headers"]["User-Agent"] == AGENT
        assert seen["headers"]["Accept"] == "application/x-ndjson"


@pytest.mark.parametrize(
    ("since", "milliseconds"),
    [
        (datetime(2026, 12, 7, 12, 30, 15, 250_000, tzinfo=UTC), 1_796_646_615_250),
        (datetime(2026, 12, 7, 0, 0, 0, tzinfo=UTC), 1_796_601_600_000),
    ],
)
def test_a_since_time_is_sent_in_milliseconds_after_the_fixed_query(
    monkeypatch: pytest.MonkeyPatch, since: datetime, milliseconds: int
) -> None:
    with site_server() as server:
        server.routes["/api/games/user/alice"] = lines_reply([])

        pages_from(server, monkeypatch, since=since)

        [seen] = server.requests
        assert seen["path"] == f"/api/games/user/alice?{QUERY}&since={milliseconds}"
        assert milliseconds > 10**12


def test_the_since_value_has_thirteen_digits_for_a_2026_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server:
        server.routes["/api/games/user/alice"] = lines_reply([])

        pages_from(server, monkeypatch, since=datetime(2026, 12, 7, tzinfo=UTC))

        assert len(server.requests[0]["path"].rsplit("since=", 1)[1]) == 13


def test_blank_lines_are_ignored_and_no_games_is_one_empty_page(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server:
        server.routes["/api/games/user/alice"] = reply(body=b"\n\n  \n")

        assert pages_from(server, monkeypatch) == [[]]


def test_a_404_is_an_unknown_username(monkeypatch: pytest.MonkeyPatch) -> None:
    with site_server() as server, pytest.raises(UserNotFound):
        pages_from(server, monkeypatch)


@pytest.mark.parametrize(
    ("status", "error"),
    [(429, SiteBusy), (503, SiteUnavailable), (500, SiteUnavailable)],
)
def test_other_answers_are_passed_on(
    status: int, error: type[Exception], monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        server.routes["/api/games/user/alice"] = reply(status)

        with pytest.raises(error):
            pages_from(server, monkeypatch)


@pytest.mark.parametrize(
    "body",
    [
        b"<html>",
        b'{"id": "AbCd1234"\n',
        b'{"id":"AbCd1234"}\n{"id":\n',
        b"[" * 200_000,
        b"\xff\xfe\n",
    ],
)
def test_a_line_that_is_not_json_is_a_bad_response(
    body: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        server.routes["/api/games/user/alice"] = reply(body=body)

        with pytest.raises(BadResponse):
            pages_from(server, monkeypatch)


def test_the_fixed_host_is_lichess_over_https() -> None:
    assert lichess.API_PREFIX == "https://lichess.org/api/"


@pytest.mark.parametrize(
    "username", ["thibault", "Thibault", "ab", "a1", "a" * 30, "a_b-c", "0abc9"]
)
def test_usernames_that_lichess_allows_are_valid(username: str) -> None:
    assert Lichess(AGENT).valid_username(username)


@pytest.mark.parametrize(
    "username",
    [
        "",
        "a",
        "a" * 31,
        "_ab",
        "ab_",
        "-ab",
        "ab-",
        "a b",
        "a/b",
        "../x",
        "a?b=1",
        "ab\n",
        "éric",
        "a٣",
    ],
)
def test_other_usernames_are_not_asked_for(username: str) -> None:
    assert not Lichess(AGENT).valid_username(username)


def test_a_game_becomes_exactly_what_the_design_stores() -> None:
    assert game_of(lichess_entry()) == ImportedGame(
        external_id="AbCd1234",
        played_at=datetime.fromtimestamp(END_TIME, UTC),
        time_class="blitz",
        user_color="white",
        result="loss",
        user_rating=1500,
        opponent_rating=1450,
        moves=FOOLS_UCI,
    )


def test_the_users_side_decides_color_rating_and_result() -> None:
    as_black = game_of(lichess_entry(), "bob")
    drawn = game_of(lichess_entry(status="draw", winner=None), "bob")

    assert as_black is not None
    assert (as_black.user_color, as_black.user_rating, as_black.opponent_rating) == (
        "black",
        1450,
        1500,
    )
    assert as_black.result == "win"
    assert drawn is not None
    assert drawn.result == "draw"


def test_no_winner_key_is_a_draw() -> None:
    entry = lichess_entry(status="stalemate")
    del entry["winner"]

    result = game_of(entry)

    assert result is not None
    assert result.result == "draw"


def test_the_username_is_matched_by_the_account_id() -> None:
    entry = lichess_entry()
    entry["players"]["white"]["user"] = {"name": "ALICE", "id": "alice"}

    assert game_of(entry, "alice") is not None
    assert game_of(entry, "ALICE") is None


@pytest.mark.parametrize(
    ("speed", "expected"),
    [
        ("ultraBullet", "bullet"),
        ("bullet", "bullet"),
        ("blitz", "blitz"),
        ("rapid", "rapid"),
        ("classical", "classical"),
        ("correspondence", "correspondence"),
    ],
)
def test_speeds_map_to_our_time_classes(speed: str, expected: str) -> None:
    result = game_of(lichess_entry(speed=speed))

    assert result is not None
    assert result.time_class == expected


@pytest.mark.parametrize(
    "status", ["mate", "resign", "stalemate", "timeout", "draw", "outoftime", "cheat"]
)
def test_every_way_a_game_can_finish_counts(status: str) -> None:
    assert game_of(lichess_entry(status=status)) is not None


def with_player(color: str, **changes: Any) -> dict[str, Any]:
    entry = lichess_entry()
    entry["players"][color] = {**entry["players"][color], **changes}
    return entry


def without_rating(color: str) -> dict[str, Any]:
    entry = lichess_entry()
    del entry["players"][color]["rating"]
    return entry


BAD_ENTRIES: list[Any] = [
    None,
    "text",
    5,
    [],
    {},
    lichess_entry(variant="chess960"),
    lichess_entry(variant="crazyhouse"),
    lichess_entry(variant="fromPosition"),
    lichess_entry(variant=None),
    lichess_entry(status="created"),
    lichess_entry(status="started"),
    lichess_entry(status="aborted"),
    lichess_entry(status="noStart"),
    lichess_entry(status="unknownFinish"),
    lichess_entry(status="variantEnd"),
    lichess_entry(status=["mate"]),
    lichess_entry(status=None),
    lichess_entry(speed="weird"),
    lichess_entry(speed=["blitz"]),
    lichess_entry(speed=None),
    lichess_entry(id="short"),
    lichess_entry(id="TooLong123"),
    lichess_entry(id="AbCd123!"),
    lichess_entry(id="AbCd1234\n"),
    lichess_entry(id="ébCd1234"),
    lichess_entry(id=None),
    lichess_entry(id=12345678),
    lichess_entry(winner="green"),
    lichess_entry(winner=["white"]),
    lichess_entry(moves=""),
    lichess_entry(moves="e5"),
    lichess_entry(moves="e4 -- d4"),
    lichess_entry(moves=None),
    lichess_entry(moves=["e4"]),
    lichess_entry(lastMoveAt=None),
    lichess_entry(lastMoveAt=0),
    lichess_entry(lastMoveAt=-5),
    lichess_entry(lastMoveAt="1700000000000"),
    lichess_entry(lastMoveAt=10**30),
    lichess_entry(players=None),
    lichess_entry(players="x"),
    lichess_entry(players={}),
    lichess_entry(players={"white": None, "black": None}),
    with_player("white", user=None),
    with_player("white", user="alice"),
    with_player("white", user={"name": "alice"}),
    with_player("white", user={"id": ["alice"]}),
    with_player("white", user={"id": "bob"}),
    with_player("white", rating=99),
    with_player("white", rating=3501),
    with_player("white", rating=True),
    with_player("white", rating="1500"),
    with_player("white", rating=1500.5),
    with_player("white", rating=None),
    with_player("black", rating=99),
    without_rating("white"),
    without_rating("black"),
]


@pytest.mark.parametrize("entry", BAD_ENTRIES)
def test_a_game_that_does_not_qualify_is_skipped(entry: object) -> None:
    assert game_of(entry) is None


def test_a_game_against_the_computer_has_no_rating_and_is_skipped() -> None:
    entry = with_player("black", user=None, aiLevel=3)
    del entry["players"]["black"]["rating"]

    assert game_of(entry) is None


USER_FIXTURE = Path(__file__).parent / "fixtures" / "lichess_user.json"


def ratings_from(
    server: SiteServer, monkeypatch: pytest.MonkeyPatch
) -> list[SiteRating]:
    monkeypatch.setattr(lichess, "API_PREFIX", f"{server.url}/api/")
    return Lichess(AGENT).ratings("alice")


def test_the_ratings_come_from_one_json_request_for_the_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server:
        server.routes["/api/user/alice"] = json_reply(
            json.loads(USER_FIXTURE.read_text())
        )

        found = ratings_from(server, monkeypatch)

        assert found == [
            SiteRating("bullet", 2431, False),
            SiteRating("blitz", 2287, False),
            SiteRating("rapid", 1802, True),
            SiteRating("correspondence", 1650, True),
        ]
        [seen] = server.requests
        assert (seen["method"], seen["path"]) == ("GET", "/api/user/alice")
        assert seen["headers"]["User-Agent"] == AGENT
        assert seen["headers"]["Accept"] == "application/json"
        assert not {"Authorization", "Cookie"} & set(seen["headers"])


def test_the_ratings_request_has_the_short_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(site_http, "QUICK_RESPONSE_BYTES", 100)
    with site_server() as server:
        server.routes["/api/user/alice"] = json_reply(
            json.loads(USER_FIXTURE.read_text())
        )

        with pytest.raises(BadResponse):
            ratings_from(server, monkeypatch)


def test_a_404_for_the_ratings_is_a_bad_response_not_an_unknown_username(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server, pytest.raises(NotFound):
        ratings_from(server, monkeypatch)


@pytest.mark.parametrize(
    ("status", "error"),
    [(429, SiteBusy), (503, SiteUnavailable), (500, SiteUnavailable)],
)
def test_other_answers_for_the_ratings_are_passed_on(
    status: int, error: type[Exception], monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        server.routes["/api/user/alice"] = reply(status)

        with pytest.raises(error):
            ratings_from(server, monkeypatch)


@pytest.mark.parametrize("body", [b"<html>", b"", b"[" * 200_000, b"[]", b"{}"])
def test_ratings_that_are_not_a_user_are_a_bad_response(
    body: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        server.routes["/api/user/alice"] = reply(body=body)

        with pytest.raises(BadResponse):
            ratings_from(server, monkeypatch)


@pytest.mark.parametrize("username", ["../x", "a/b", "a?b=1", "", "a b", "ab\n"])
def test_a_username_the_site_could_not_have_is_unknown_without_any_request(
    username: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        monkeypatch.setattr(lichess, "API_PREFIX", f"{server.url}/api/")

        with pytest.raises(UserNotFound):
            Lichess(AGENT).ratings(username)

        assert server.requests == []
