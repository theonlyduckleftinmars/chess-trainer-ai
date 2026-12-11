import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from app import chesscom, site_http
from app.chesscom import ChessCom
from app.game_check import ImportedGame
from app.ratings import SiteRating
from app.site_http import (
    BadResponse,
    NotFound,
    SiteBusy,
    SiteUnavailable,
    UserNotFound,
)
from tests.games import END_TIME, FOOLS_UCI, chesscom_entry, pgn
from tests.site_server import SiteServer, json_reply, reply, site_server

AGENT = "test-agent/1.0"
BASE = "https://api.chess.com/pub/player/alice/games/"


class Canned(ChessCom):
    def __init__(self, answers: Mapping[str, object]) -> None:
        super().__init__(AGENT)
        self.answers = answers
        self.requested: list[str] = []

    def download(self, url: str, quick: bool = False) -> bytes:
        self.requested.append(url)
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, bytes) else json.dumps(answer).encode()


def months(*names: str) -> dict[str, object]:
    return {f"{BASE}archives": {"archives": [f"{BASE}{name}" for name in names]}}


def pages_of(
    client: ChessCom, username: str = "alice", since: datetime | None = None
) -> list[list[object]]:
    return list(client.pages(username, since))


def game_of(entry: object, username: str = "alice") -> ImportedGame | None:
    return ChessCom(AGENT).to_game(entry, username)


def test_the_newest_month_comes_first_and_so_does_the_newest_game() -> None:
    client = Canned(
        {
            **months("2026/09", "2026/10", "2026/11"),
            f"{BASE}2026/11": {"games": ["a", "b"]},
            f"{BASE}2026/10": {"games": ["c"]},
            f"{BASE}2026/09": {"games": ["d"]},
        }
    )

    assert pages_of(client) == [["b", "a"], ["c"], ["d"]]
    assert client.requested[0] == f"{BASE}archives"
    assert client.requested[1:] == [
        f"{BASE}2026/11",
        f"{BASE}2026/10",
        f"{BASE}2026/09",
    ]


def stocked(*names: str) -> Canned:
    return Canned(
        {**months(*names), **{f"{BASE}{name}": {"games": [name]} for name in names}}
    )


def test_a_since_time_skips_the_months_before_the_month_of_that_time() -> None:
    client = stocked("2026/08", "2026/09", "2026/10", "2026/11", "2026/12")

    pages = pages_of(client, since=datetime(2026, 10, 31, 23, 59, tzinfo=UTC))

    assert pages == [[name] for name in ("2026/12", "2026/11", "2026/10")]
    assert client.requested == [
        f"{BASE}archives",
        f"{BASE}2026/12",
        f"{BASE}2026/11",
        f"{BASE}2026/10",
    ]


def test_a_since_time_in_the_newest_month_reads_that_month_only() -> None:
    client = stocked("2026/11", "2026/12")

    pages = pages_of(client, since=datetime(2026, 12, 7, 8, 0, tzinfo=UTC))

    assert pages == [["2026/12"]]
    assert client.requested == [f"{BASE}archives", f"{BASE}2026/12"]


def test_a_month_that_turns_inside_the_three_days_reads_two_months() -> None:
    last_sync = datetime(2026, 12, 1, 6, 0, tzinfo=UTC)
    client = stocked("2026/10", "2026/11", "2026/12")

    pages_of(client, since=last_sync - timedelta(days=3))

    assert client.requested[1:] == [f"{BASE}2026/12", f"{BASE}2026/11"]


def test_the_month_of_a_since_time_is_taken_in_utc() -> None:
    client = stocked("2026/11", "2026/12")
    late_in_november_in_new_york = datetime(
        2026, 11, 30, 20, 0, tzinfo=timezone(timedelta(hours=-5))
    )

    pages_of(client, since=late_in_november_in_new_york)

    assert client.requested[1:] == [f"{BASE}2026/12"]


def test_a_since_time_after_every_archive_reads_no_month() -> None:
    client = stocked("2026/10", "2026/11")

    assert pages_of(client, since=datetime(2026, 12, 7, tzinfo=UTC)) == []
    assert client.requested == [f"{BASE}archives"]


def test_a_since_time_does_not_stop_at_a_month_that_adds_nothing() -> None:
    client = Canned(
        {
            **months("2026/11", "2026/12"),
            f"{BASE}2026/12": {"games": []},
            f"{BASE}2026/11": {"games": ["older"]},
        }
    )

    pages = pages_of(client, since=datetime(2026, 11, 20, tzinfo=UTC))

    assert pages == [[], ["older"]]


def test_a_malformed_archive_is_refused_even_when_a_since_time_would_skip_it() -> None:
    client = Canned(
        {
            f"{BASE}archives": {"archives": [f"{BASE}2026-11", f"{BASE}2026/12"]},
            f"{BASE}2026/12": {"games": []},
        }
    )

    with pytest.raises(BadResponse):
        pages_of(client, since=datetime(2026, 12, 1, tzinfo=UTC))


def test_a_month_is_only_requested_when_the_page_before_it_was_used() -> None:
    client = Canned(
        {
            **months("2026/10", "2026/11"),
            f"{BASE}2026/11": {"games": ["a"]},
            f"{BASE}2026/10": {"games": ["b"]},
        }
    )

    pages = client.pages("alice")
    next(pages)

    assert client.requested == [f"{BASE}archives", f"{BASE}2026/11"]


def test_at_most_the_latest_archives_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    names = [f"2026/{n:02d}" for n in range(1, 13)]
    client = Canned({**months(*names), **{f"{BASE}{n}": {"games": []} for n in names}})
    monkeypatch.setattr(chesscom, "MAX_ARCHIVES", 3)

    assert pages_of(client) == [[], [], []]
    assert client.requested[1:] == [
        f"{BASE}2026/12",
        f"{BASE}2026/11",
        f"{BASE}2026/10",
    ]


def test_no_archives_means_no_pages() -> None:
    assert pages_of(Canned(months())) == []


def test_an_unknown_username_is_the_archives_listing_not_found() -> None:
    client = Canned({f"{BASE}archives": NotFound()})

    with pytest.raises(UserNotFound):
        pages_of(client)


def test_a_missing_month_is_a_bad_response_not_an_unknown_username() -> None:
    client = Canned({**months("2026/11"), f"{BASE}2026/11": NotFound()})

    with pytest.raises(BadResponse) as caught:
        pages_of(client)

    assert not isinstance(caught.value, UserNotFound)


def test_a_busy_site_is_passed_on() -> None:
    with pytest.raises(SiteBusy):
        pages_of(Canned({f"{BASE}archives": SiteBusy()}))


@pytest.mark.parametrize(
    "archive_url",
    [
        "http://api.chess.com/pub/player/alice/games/2026/11",
        "https://evil.example/pub/player/alice/games/2026/11",
        "https://api.chess.com/pub/player/other/games/2026/11",
        f"{BASE}2026/11?x=1",
        f"{BASE}2026/11/../../archives",
        f"{BASE}2026/11\n",
        f"{BASE}٢٠٢٦/١١",
        f"{BASE}2026/1",
        "",
        42,
        None,
        ["x"],
    ],
)
def test_an_unexpected_archive_address_is_never_requested(archive_url: object) -> None:
    client = Canned({f"{BASE}archives": {"archives": [archive_url]}})

    with pytest.raises(BadResponse):
        pages_of(client)

    assert client.requested == [f"{BASE}archives"]


@pytest.mark.parametrize(
    "payload", [[], {"archives": "x"}, {"games": []}, None, "text", 5]
)
def test_an_archive_listing_of_the_wrong_shape_is_a_bad_response(
    payload: object,
) -> None:
    with pytest.raises(BadResponse):
        pages_of(Canned({f"{BASE}archives": payload}))


@pytest.mark.parametrize("payload", [[], {"games": "x"}, {"archives": []}, None])
def test_a_month_of_the_wrong_shape_is_a_bad_response(payload: object) -> None:
    client = Canned({**months("2026/11"), f"{BASE}2026/11": payload})

    with pytest.raises(BadResponse):
        pages_of(client)


@pytest.mark.parametrize("body", [b"<html>", b"", b"[" * 200_000])
def test_a_month_that_is_not_json_is_a_bad_response(body: bytes) -> None:
    client = Canned({**months("2026/11"), f"{BASE}2026/11": body})

    with pytest.raises(BadResponse):
        pages_of(client)


def test_the_real_http_layer_is_asked_for_the_fixed_paths_with_our_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server:
        prefix = f"{server.url}/pub/"
        monkeypatch.setattr(chesscom, "API_PREFIX", prefix)
        player = f"{prefix}player/alice/games/"
        server.routes["/pub/player/alice/games/archives"] = json_reply(
            {"archives": [f"{player}2026/11"]}
        )
        server.routes["/pub/player/alice/games/2026/11"] = json_reply(
            {"games": [chesscom_entry()]}
        )

        pages = pages_of(ChessCom(AGENT))

        assert pages == [[chesscom_entry()]]
        assert [r["path"] for r in server.requests] == [
            "/pub/player/alice/games/archives",
            "/pub/player/alice/games/2026/11",
        ]
        assert {r["headers"]["User-Agent"] for r in server.requests} == {AGENT}
        assert {r["headers"]["Accept"] for r in server.requests} == {"application/json"}


def test_a_real_404_for_the_archives_is_an_unknown_username(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server:
        monkeypatch.setattr(chesscom, "API_PREFIX", f"{server.url}/pub/")
        server.routes["/pub/player/alice/games/archives"] = reply(404)

        with pytest.raises(UserNotFound):
            pages_of(ChessCom(AGENT))


def test_the_fixed_host_is_api_chess_com_over_https() -> None:
    assert chesscom.API_PREFIX == "https://api.chess.com/pub/"


@pytest.mark.parametrize(
    "username", ["erik", "Erik_01", "a-b", "0_0_king_0_0", "a" * 25]
)
def test_usernames_that_chess_com_allows_are_valid(username: str) -> None:
    assert ChessCom(AGENT).valid_username(username)


@pytest.mark.parametrize(
    "username",
    ["", "ab", "a" * 26, "../etc", "erik/games", "er ik", "erik?x=1", "erik\n", "érik"],
)
def test_other_usernames_are_not_asked_for(username: str) -> None:
    assert not ChessCom(AGENT).valid_username(username)


def test_a_game_becomes_exactly_what_the_design_stores() -> None:
    assert game_of(chesscom_entry()) == ImportedGame(
        external_id="live-123456",
        played_at=datetime.fromtimestamp(END_TIME, UTC),
        time_class="rapid",
        user_color="white",
        result="loss",
        user_rating=1500,
        opponent_rating=1450,
        moves=FOOLS_UCI,
    )


def test_the_users_side_decides_color_rating_and_result() -> None:
    as_black = game_of(chesscom_entry(), "bob")
    as_draw = game_of(chesscom_entry(pgn=pgn("1/2-1/2")), "bob")

    assert as_black is not None
    assert (as_black.user_color, as_black.user_rating, as_black.opponent_rating) == (
        "black",
        1450,
        1500,
    )
    assert as_black.result == "win"
    assert as_draw is not None
    assert as_draw.result == "draw"


def test_the_username_is_matched_whatever_its_case() -> None:
    entry = chesscom_entry(black={"rating": 1450, "username": "BOB"})

    assert game_of(entry, "bob") is not None


def test_the_result_comes_from_the_pgn_not_from_the_result_words() -> None:
    entry = chesscom_entry(
        white={"rating": 1500, "result": "win", "username": "Alice"},
        black={"rating": 1450, "result": "win", "username": "bob"},
    )

    result = game_of(entry)

    assert result is not None
    assert result.result == "loss"


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("bullet", "bullet"),
        ("blitz", "blitz"),
        ("rapid", "rapid"),
        ("daily", "correspondence"),
    ],
)
def test_time_classes_map_to_ours(kind: str, expected: str) -> None:
    result = game_of(chesscom_entry(time_class=kind))

    assert result is not None
    assert result.time_class == expected


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        ("https://www.chess.com/game/live/1", "live-1"),
        ("https://www.chess.com/game/daily/98765", "daily-98765"),
        ("https://www.chess.com/game/live/" + "9" * 20, "live-" + "9" * 20),
    ],
)
def test_the_id_is_the_type_and_number_from_the_address(
    number: str, expected: str
) -> None:
    result = game_of(chesscom_entry(url=number))

    assert result is not None
    assert result.external_id == expected


def test_live_and_daily_games_with_one_number_get_different_ids() -> None:
    live = game_of(chesscom_entry(url="https://www.chess.com/game/live/5"))
    daily = game_of(chesscom_entry(url="https://www.chess.com/game/daily/5"))

    assert live is not None
    assert daily is not None
    assert live.external_id != daily.external_id


BAD_ENTRIES: list[Any] = [
    None,
    "text",
    5,
    [],
    {},
    chesscom_entry(rules="chess960"),
    chesscom_entry(rules="crazyhouse"),
    chesscom_entry(rules=None),
    chesscom_entry(time_class="weird"),
    chesscom_entry(time_class=["rapid"]),
    chesscom_entry(time_class={"a": 1}),
    chesscom_entry(time_class=None),
    chesscom_entry(url="http://www.chess.com/game/live/1"),
    chesscom_entry(url="https://chess.com/game/live/1"),
    chesscom_entry(url="https://www.chess.com/game/puzzle/1"),
    chesscom_entry(url="https://www.chess.com/game/live/abc"),
    chesscom_entry(url="https://www.chess.com/game/live/1/extra"),
    chesscom_entry(url="https://www.chess.com/game/live/" + "1" * 21),
    chesscom_entry(url="https://www.chess.com/game/live/1\n"),
    chesscom_entry(url="https://www.chess.com/game/live/1?x=1"),
    chesscom_entry(url="https://www.chess.com.evil.example/game/live/1"),
    chesscom_entry(url=None),
    chesscom_entry(url=5),
    chesscom_entry(pgn=None),
    chesscom_entry(pgn=pgn("*", "1. f3 e5 2. g4 ")),
    chesscom_entry(pgn=pgn(moves="1. e5 ")),
    chesscom_entry(white=None),
    chesscom_entry(white="alice"),
    chesscom_entry(white={"rating": 1500}),
    chesscom_entry(white={"rating": 1500, "username": None}),
    chesscom_entry(white={"rating": 1500, "username": ["alice"]}),
    chesscom_entry(white={"username": "Alice"}),
    chesscom_entry(white={"rating": None, "username": "Alice"}),
    chesscom_entry(white={"rating": 99, "username": "Alice"}),
    chesscom_entry(white={"rating": 3501, "username": "Alice"}),
    chesscom_entry(white={"rating": True, "username": "Alice"}),
    chesscom_entry(white={"rating": "1500", "username": "Alice"}),
    chesscom_entry(white={"rating": 1500.5, "username": "Alice"}),
    chesscom_entry(black={"rating": 99, "username": "bob"}),
    chesscom_entry(black={"username": "bob"}),
    chesscom_entry(black=None),
    chesscom_entry(end_time=None),
    chesscom_entry(end_time="1700000000"),
    chesscom_entry(end_time=True),
    chesscom_entry(end_time=1.5),
    chesscom_entry(end_time=-1),
    chesscom_entry(end_time=0),
    chesscom_entry(end_time=10**30),
    chesscom_entry(
        white={"rating": 1500, "username": "carol"},
        black={"rating": 1450, "username": "dave"},
    ),
]


@pytest.mark.parametrize("entry", BAD_ENTRIES)
def test_a_game_that_does_not_qualify_is_skipped(entry: object) -> None:
    assert game_of(entry) is None


def test_a_game_the_user_played_against_themselves_is_skipped() -> None:
    entry = chesscom_entry(
        white={"rating": 1500, "username": "alice"},
        black={"rating": 1450, "username": "ALICE"},
    )

    assert game_of(entry) is None


STATS_FIXTURE = Path(__file__).parent / "fixtures" / "chesscom_stats.json"


def ratings_from(
    server: SiteServer, monkeypatch: pytest.MonkeyPatch
) -> list[SiteRating]:
    monkeypatch.setattr(chesscom, "API_PREFIX", f"{server.url}/pub/")
    return ChessCom(AGENT).ratings("alice")


def test_the_ratings_come_from_one_json_request_for_the_stats(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server:
        server.routes["/pub/player/alice/stats"] = json_reply(
            json.loads(STATS_FIXTURE.read_text())
        )

        found = ratings_from(server, monkeypatch)

        assert found == [
            SiteRating("bullet", 1511, False),
            SiteRating("blitz", 1604, False),
            SiteRating("rapid", 1688, False),
            SiteRating("correspondence", 1456, False),
        ]
        [seen] = server.requests
        assert (seen["method"], seen["path"]) == ("GET", "/pub/player/alice/stats")
        assert seen["headers"]["User-Agent"] == AGENT
        assert seen["headers"]["Accept"] == "application/json"
        assert not {"Authorization", "Cookie"} & set(seen["headers"])


def test_the_ratings_request_has_the_short_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(site_http, "QUICK_RESPONSE_BYTES", 100)
    with site_server() as server:
        server.routes["/pub/player/alice/stats"] = json_reply(
            json.loads(STATS_FIXTURE.read_text())
        )

        with pytest.raises(BadResponse):
            ratings_from(server, monkeypatch)


def test_a_404_for_the_stats_is_a_bad_response_not_an_unknown_username(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with site_server() as server, pytest.raises(NotFound):
        ratings_from(server, monkeypatch)


@pytest.mark.parametrize(
    ("status", "error"),
    [(429, SiteBusy), (503, SiteUnavailable), (500, SiteUnavailable)],
)
def test_other_answers_for_the_stats_are_passed_on(
    status: int, error: type[Exception], monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        server.routes["/pub/player/alice/stats"] = reply(status)

        with pytest.raises(error):
            ratings_from(server, monkeypatch)


@pytest.mark.parametrize("body", [b"<html>", b"", b"[" * 200_000, b"[]", b"null"])
def test_stats_that_are_not_an_object_are_a_bad_response(
    body: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        server.routes["/pub/player/alice/stats"] = reply(body=body)

        with pytest.raises(BadResponse):
            ratings_from(server, monkeypatch)


@pytest.mark.parametrize("username", ["../x", "a/b", "a?b=1", "", "ab", "a b"])
def test_a_username_the_site_could_not_have_is_unknown_without_any_stats_request(
    username: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with site_server() as server:
        monkeypatch.setattr(chesscom, "API_PREFIX", f"{server.url}/pub/")

        with pytest.raises(UserNotFound):
            ChessCom(AGENT).ratings(username)

        assert server.requests == []
