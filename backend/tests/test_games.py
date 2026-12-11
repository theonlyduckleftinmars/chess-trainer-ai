import logging
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NamedTuple, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.analysis_store import current_review
from app.games import decode_cursor, encode_cursor
from app.reviews import day_key
from tests.support import FakeCounter, FakeDatabase, user_of

CANARY = "canary-4e8b1"
GAME = uuid4()
PLAYED = datetime(2026, 12, 7, 10, 30, 15, 123456, tzinfo=UTC)
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
FOOLS_MATE = "f2f3 e7e5 g2g4 d8h4"
FOOLS_EVALS = [
    {"cp": 20, "best": "e2e4"},
    {"cp": -30, "best": "e7e5"},
    {"cp": -90, "best": "e2e4"},
    {"mate": -1, "best": "d8h4"},
    {"end": "checkmate"},
]
DROP_OF_TWELVE = [{"cp": 0, "best": "e2e4"}, {"cp": -131, "best": "e7e5"}]
BEFORE_PAGING = Path(__file__).parent / "fixtures" / "games_list_no_page.json"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> list[Any]:
    found: list[Any] = []
    for value in statement.compile(dialect=DIALECT).params.values():
        found.extend(value if isinstance(value, list) else [value])
    return found


class GameRow(NamedTuple):
    id: UUID
    site: str
    external_id: str
    played_at: datetime
    time_class: str
    user_color: str
    result: str
    user_rating: int
    opponent_rating: int
    analysis_status: str
    analysis_error: str | None
    opening_eco: str | None
    opening_name: str | None
    book_exit_ply: int | None
    book_exit_by: str | None
    moves: str
    evals: Any
    human_moves: Any = None
    current_review: bool = False


def game_row(**changes: Any) -> GameRow:
    row = GameRow(
        id=GAME,
        site="chesscom",
        external_id="live-123",
        played_at=PLAYED,
        time_class="rapid",
        user_color="white",
        result="loss",
        user_rating=900,
        opponent_rating=950,
        analysis_status="done",
        analysis_error=None,
        opening_eco="A02",
        opening_name="Bird Opening",
        book_exit_ply=3,
        book_exit_by="user",
        moves=FOOLS_MATE,
        evals=FOOLS_EVALS,
    )
    row = row._replace(**changes)
    if "current_review" in changes:
        return row
    return row._replace(current_review=row.human_moves is not None)


def results(*pages: Any) -> list[MagicMock]:
    made = []
    for page in pages:
        result = MagicMock()
        result.all.return_value = page
        result.one_or_none.return_value = page
        result.one.return_value = page
        made.append(result)
    return made


def goal_row(rating: int | None, site: str = "chesscom") -> SimpleNamespace | None:
    if rating is None:
        return None
    return SimpleNamespace(
        site=site, time_class="rapid", current_rating=rating - 100, goal_rating=rating
    )


@pytest.fixture
def database(client: TestClient, session: MagicMock) -> FakeDatabase:
    fake = FakeDatabase(session)
    cast(FastAPI, client.app).state.database = fake
    return fake


def test_a_cursor_is_the_time_and_id_of_the_last_game_and_survives_a_round_trip() -> (
    None
):
    cursor = encode_cursor(PLAYED, GAME)

    assert cursor == f"2026-12-07T10:30:15.123456Z_{GAME}"
    assert decode_cursor(cursor) == (PLAYED, GAME)


@pytest.mark.parametrize(
    "cursor",
    [
        "",
        "x",
        CANARY,
        f"2026-12-07T10:30:15Z_{GAME}",
        f"2026-12-07T10:30:15.123456_{GAME}",
        f"2026-12-07T10:30:15.123456+00:00_{GAME}",
        f"2026-13-07T10:30:15.123456Z_{GAME}",
        f"2026-02-30T10:30:15.123456Z_{GAME}",
        f"0000-12-07T10:30:15.123456Z_{GAME}",
        f"2026-12-07T25:30:15.123456Z_{GAME}",
        f"٢٠٢٦-12-07T10:30:15.123456Z_{GAME}",
        f" 2026-12-07T10:30:15.123456Z_{GAME}",
        f"2026-12-07T10:30:15.123456Z_{GAME}\n",
        f"2026-12-07T10:30:15.123456Z_{GAME} ",
        f"2026-12-07T10:30:15.123456Z_{str(GAME).upper()}",
        f"2026-12-07T10:30:15.123456Z_{{{GAME}}}",
        f"2026-12-07T10:30:15.123456Z_urn:uuid:{GAME}",
        f"2026-12-07T10:30:15.123456Z_{GAME.hex}",
        f"2026-12-07T10:30:15.123456Z_{GAME}_{GAME}",
        f"2026-12-07T10:30:15.123456Z_{GAME}'; drop table games; --",
        f"2026-12-07T10:30:15.123456Z_{str(GAME)[:-1]}",
    ],
)
def test_a_cursor_that_is_not_exactly_a_time_and_an_id_is_refused(cursor: str) -> None:
    with pytest.raises(Exception) as refused:  # noqa: B017, PT011
        decode_cursor(cursor)

    assert getattr(refused.value, "status_code", None) == 422
    assert getattr(refused.value, "code", None) == "invalid_cursor"
    assert CANARY not in str(getattr(refused.value, "message", ""))


def test_the_list_is_newest_first_with_counts_and_no_goal_means_the_middle_row(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([game_row()], [])

    response = client.get("/games", headers=auth(token))

    assert response.status_code == 200
    body = response.json()
    assert body["meta"] == {"limit": 20, "next_cursor": None}
    assert body["data"] == [
        {
            "id": str(GAME),
            "site": "chesscom",
            "external_id": "live-123",
            "played_at": "2026-12-07T10:30:15.123456Z",
            "time_class": "rapid",
            "user_color": "white",
            "result": "loss",
            "user_rating": 900,
            "opponent_rating": 950,
            "analysis_status": "done",
            "analysis_error": None,
            "opening": {"eco": "A02", "name": "Bird Opening"},
            "counts": {"inaccuracy": 0, "mistake": 0, "blunder": 1},
        }
    ]
    games = sql(session.execute.call_args_list[0].args[0])
    assert "FROM games LEFT OUTER JOIN analyses ON analyses.game_id = games.id" in games
    assert "ORDER BY games.played_at DESC, games.id DESC" in games
    assert 21 in params(session.execute.call_args_list[0].args[0])
    assert " LIMIT " in games


def test_a_game_with_no_opening_name_has_no_opening(
    client: TestClient, token: str, session: MagicMock
) -> None:
    untagged = game_row(opening_eco=None, opening_name=None, book_exit_ply=None)
    session.execute.side_effect = results([untagged], [])

    response = client.get("/games", headers=auth(token))

    assert response.json()["data"][0]["opening"] is None
    assert "book_exit" not in response.json()["data"][0]


def test_the_list_asks_for_the_opening_columns(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])

    client.get("/games", headers=auth(token))

    text = sql(session.execute.call_args_list[0].args[0])
    assert "games.opening_eco" in text
    assert "games.opening_name" in text


def test_one_query_serves_every_game_on_the_page_and_one_more_the_goals(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [game_row(id=uuid4(), external_id=f"live-{n}") for n in range(20)]
    session.execute.side_effect = results(rows, [])

    response = client.get("/games", headers=auth(token))

    assert len(response.json()["data"]) == 20
    assert session.execute.call_count == 2


def test_the_page_asks_for_one_game_more_to_know_whether_there_is_a_next_page(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [game_row(id=uuid4(), played_at=PLAYED.replace(second=s)) for s in (9, 8, 7)]
    session.execute.side_effect = results(rows, [])

    response = client.get("/games?limit=2", headers=auth(token))

    body = response.json()
    assert [g["id"] for g in body["data"]] == [str(rows[0].id), str(rows[1].id)]
    assert body["meta"] == {
        "limit": 2,
        "next_cursor": encode_cursor(rows[1].played_at, rows[1].id),
    }
    statement = session.execute.call_args_list[0].args[0]
    assert 3 in params(statement)


def test_a_cursor_asks_only_for_games_older_than_the_one_it_names(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])
    cursor = encode_cursor(PLAYED, GAME)

    response = client.get(f"/games?cursor={cursor}", headers=auth(token))

    assert response.status_code == 200
    statement = session.execute.call_args_list[0].args[0]
    text = sql(statement)
    assert "games.played_at < " in text
    assert "games.played_at = " in text
    assert "games.id < " in text
    assert {PLAYED, GAME, user_of(token)} <= set(params(statement))


@pytest.mark.parametrize(
    "query",
    ["cursor=x", f"cursor={CANARY}", f"cursor={'a' * 500}", "cursor=%27%20or%201=1"],
)
def test_a_bad_cursor_is_a_422_with_its_own_code_and_no_query(
    client: TestClient, token: str, session: MagicMock, query: str
) -> None:
    response = client.get(f"/games?{query}", headers=auth(token))

    assert response.status_code == 422
    assert response.json()["error"]["code"] in {"invalid_cursor", "invalid_request"}
    assert CANARY not in response.text
    session.execute.assert_not_called()


def where(statement: Any) -> str:
    return sql(statement).split(" WHERE ", 1)[1].split(" ORDER BY ", 1)[0]


def test_with_no_filters_the_list_asks_for_this_users_games_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])

    client.get("/games", headers=auth(token))

    text = where(session.execute.call_args_list[0].args[0])
    assert text.startswith("games.user_id = %(user_id_1)s")
    assert " AND " not in text


def test_each_filter_is_an_equality_check_on_a_bound_value(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])

    response = client.get(
        "/games?color=black&site=lichess&time_class=bullet&opening=Italian%20Game",
        headers=auth(token),
    )

    assert response.status_code == 200
    statement = session.execute.call_args_list[0].args[0]
    text = where(statement)
    assert text.startswith("games.user_id = %(user_id_1)s")
    for condition in (
        "games.user_color = %(user_color_1)s",
        "games.site = %(site_1)s",
        "games.time_class = %(time_class_1)s",
        "games.opening_name = %(opening_name_1)s",
        "split_part(games.opening_name, %(split_part_1)s::VARCHAR, ",
    ):
        assert condition in text
    assert {user_of(token), "black", "lichess", "bullet", "Italian Game"} <= set(
        params(statement)
    )


def test_an_opening_matches_its_whole_name_or_its_family(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])

    client.get("/games?opening=Sicilian%20Defense", headers=auth(token))

    statement = session.execute.call_args_list[0].args[0]
    assert "OR split_part(games.opening_name, " in where(statement)
    assert ":" in params(statement)


def test_a_filter_value_is_never_part_of_the_statement_text(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])
    hostile = "x' OR 1=1; drop table games; --"

    response = client.get("/games", params={"opening": hostile}, headers=auth(token))

    assert response.status_code == 200
    statement = session.execute.call_args_list[0].args[0]
    assert "drop table" not in sql(statement)
    assert hostile in params(statement)


def test_filters_and_a_cursor_work_together(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])
    cursor = encode_cursor(PLAYED, GAME)

    client.get(f"/games?site=chesscom&cursor={cursor}", headers=auth(token))

    text = where(session.execute.call_args_list[0].args[0])
    assert "games.site = " in text
    assert "games.played_at < " in text


def test_the_list_and_the_detail_count_as_reads(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    session.execute.side_effect = results([], [], game_row(), None)

    client.get("/games?color=white&opening=Italian%20Game", headers=auth(token))
    client.get(f"/games/{GAME}", headers=auth(token))

    user = user_of(token)
    assert counter.cells[f"rl:user:{user}:read"][0] == 2
    assert f"rl:user:{user}:write" not in counter.cells


@pytest.mark.parametrize(
    "query",
    [
        f"color={CANARY}",
        "color=",
        "color=White",
        "color=green",
        f"site={CANARY}",
        "site=chess.com",
        "site=",
        f"time_class={CANARY}",
        "time_class=daily",
        "time_class=",
        f"opening={'x' * 121}",
        "opening=",
        "opening=%00",
        f"opening={CANARY}%00",
        "opening=a%0Ab",
        "opening=a%1Fb",
        "opening=a%7Fb",
        "opening=a%C2%85b",
    ],
)
def test_a_filter_value_that_is_not_allowed_is_a_422_that_does_not_repeat_it(
    client: TestClient, token: str, session: MagicMock, query: str
) -> None:
    response = client.get(f"/games?{query}", headers=auth(token))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert CANARY not in response.text
    assert "xxxxxxxxxx" not in response.text
    session.execute.assert_not_called()


def test_an_opening_of_120_characters_and_one_with_a_colon_and_accents_are_allowed(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [], [], [])

    for value in ("x" * 120, "Réti Opening: Kingside Fianchetto"):
        response = client.get("/games", params={"opening": value}, headers=auth(token))
        assert response.status_code == 200


@pytest.mark.parametrize("limit", ["0", "-1", "51", "1000", "x", "1.5", ""])
def test_a_limit_outside_one_to_fifty_is_a_422(
    client: TestClient, token: str, session: MagicMock, limit: str
) -> None:
    response = client.get(f"/games?limit={limit}", headers=auth(token))

    assert response.status_code == 422
    session.execute.assert_not_called()


@pytest.mark.parametrize("limit", [1, 50])
def test_the_ends_of_the_limit_are_allowed(
    client: TestClient, token: str, session: MagicMock, limit: int
) -> None:
    session.execute.side_effect = results([], [])

    response = client.get(f"/games?limit={limit}", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["meta"]["limit"] == limit


def counted(total: int, reviewing: int = 0) -> tuple[int, int]:
    return (total, reviewing)


def numbered(count: int) -> list[GameRow]:
    return [game_row(id=uuid4(), external_id=f"live-{n}") for n in range(count)]


def test_without_page_the_answer_is_byte_for_byte_what_it_was_before_paging(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [
        game_row(id=UUID(int=1), external_id="live-1"),
        game_row(
            id=UUID(int=2),
            external_id="live-2",
            played_at=PLAYED.replace(second=14),
            opening_eco=None,
            opening_name=None,
            book_exit_ply=None,
            evals=None,
            analysis_status="queued",
        ),
        game_row(
            id=UUID(int=3), external_id="live-3", played_at=PLAYED.replace(second=13)
        ),
    ]
    session.execute.side_effect = results(rows, [])

    response = client.get("/games?limit=2", headers=auth(token))

    assert response.status_code == 200
    assert response.content == BEFORE_PAGING.read_bytes()
    assert session.execute.call_count == 2


def test_a_page_has_that_many_games_from_that_offset_and_the_totals(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = numbered(2)
    session.execute.side_effect = results(rows, [], counted(5, 1))

    response = client.get("/games?limit=2&page=2", headers=auth(token))

    assert response.status_code == 200
    body = response.json()
    assert [g["id"] for g in body["data"]] == [str(r.id) for r in rows]
    assert body["meta"] == {"limit": 2, "page": 2, "total": 5, "reviewing": 1}
    statement = session.execute.call_args_list[0].args[0]
    text = sql(statement)
    assert "ORDER BY games.played_at DESC, games.id DESC" in text
    assert " LIMIT " in text
    assert " OFFSET " in text
    assert {2, user_of(token)} <= set(params(statement))
    assert 3 not in params(statement)
    assert session.execute.call_count == 3


@pytest.mark.parametrize(
    ("query", "offset"),
    [
        ("page=1", 0),
        ("page=1&limit=1", 0),
        ("page=3", 40),
        ("page=500&limit=1", 499),
        ("page=500&limit=50", 24950),
    ],
)
def test_the_offset_is_the_pages_before_this_one_times_the_limit(
    client: TestClient, token: str, session: MagicMock, query: str, offset: int
) -> None:
    session.execute.side_effect = results([], [], counted(0))

    response = client.get(f"/games?{query}", headers=auth(token))

    assert response.status_code == 200
    statement = session.execute.call_args_list[0].args[0]
    assert statement._offset == offset


def test_a_page_past_the_end_is_an_empty_list_with_the_real_total(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [], counted(25, 2))

    response = client.get("/games?page=30", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["data"] == []
    assert response.json()["meta"] == {
        "limit": 20,
        "page": 30,
        "total": 25,
        "reviewing": 2,
    }


def test_an_account_with_no_games_answers_every_page_with_a_total_of_zero(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [], counted(0), [], [], counted(0))

    first = client.get("/games?page=1", headers=auth(token))
    later = client.get("/games?page=4", headers=auth(token))

    for response, page in ((first, 1), (later, 4)):
        assert response.status_code == 200
        assert response.json()["data"] == []
        assert response.json()["meta"] == {
            "limit": 20,
            "page": page,
            "total": 0,
            "reviewing": 0,
        }


def test_the_rows_are_shown_whatever_the_total_says(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(numbered(3), [], counted(0))

    response = client.get("/games?page=1", headers=auth(token))

    assert len(response.json()["data"]) == 3
    assert response.json()["meta"]["total"] == 0


def test_a_page_has_no_cursor_and_the_cursor_answer_has_no_page_keys(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [], counted(0), [], [])

    paged = client.get("/games?page=1", headers=auth(token)).json()["meta"]
    cursor = client.get("/games", headers=auth(token)).json()["meta"]

    assert "next_cursor" not in paged
    assert set(cursor) == {"limit", "next_cursor"}


def counting(session: MagicMock) -> Any:
    return session.execute.call_args_list[-1].args[0]


def test_the_total_and_the_reviewing_count_each_ask_for_this_users_games_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(numbered(1), [], counted(1))

    client.get("/games?page=1", headers=auth(token))

    statement = counting(session)
    text = sql(statement)
    assert text.count("games.user_id = ") == 2
    assert text.count("count(*)") == 2
    assert params(statement).count(user_of(token)) == 2
    assert "OFFSET" not in text


def test_the_filters_narrow_the_rows_and_the_total_but_not_the_reviewing_count(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [], counted(0))

    client.get(
        "/games?page=2&color=black&site=lichess&time_class=bullet&opening=Italian",
        headers=auth(token),
    )

    rows = session.execute.call_args_list[0].args[0]
    for condition in ("games.user_color = ", "games.site = ", "games.time_class = "):
        assert condition in where(rows)
    statement = counting(session)
    total, reviewing = sql(statement).split("count(*)")[1:]
    for condition in ("games.user_color = ", "games.site = ", "games.time_class = "):
        assert condition in total
        assert condition not in reviewing
    assert "games.user_id = " in reviewing
    assert {"black", "lichess", "bullet", "Italian"} <= set(params(statement))


def test_the_reviewing_count_is_queued_and_running_games_that_are_not_dead(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [], counted(0))

    client.get("/games?page=1", headers=auth(token))

    reviewing = sql(counting(session)).split("count(*)")[2]
    assert "CASE WHEN" in reviewing
    assert "games.analysis_started_at < now() - " in reviewing
    assert "ELSE games.analysis_status END IN (" in reviewing
    assert {"failed", "queued", "running"} <= set(params(counting(session)))


def test_a_filter_value_is_never_part_of_the_totals_statement_text(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [], counted(0))
    hostile = "x' OR 1=1; drop table games; --"

    client.get("/games", params={"page": 1, "opening": hostile}, headers=auth(token))

    assert "drop table" not in sql(counting(session))
    assert hostile in params(counting(session))


@pytest.mark.parametrize(
    "page",
    [
        "0",
        "-1",
        "501",
        "1000",
        "99999999999999999999999999",
        "x",
        "1.5",
        "1e2",
        "",
        "%20",
        "null",
        CANARY,
        "%27%20or%201=1",
    ],
)
def test_a_page_outside_one_to_five_hundred_is_a_422_that_reaches_no_query(
    client: TestClient, token: str, session: MagicMock, page: str
) -> None:
    response = client.get(f"/games?page={page}", headers=auth(token))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert CANARY not in response.text
    assert "or 1=1" not in response.text
    session.execute.assert_not_called()


@pytest.mark.parametrize("page", [1, 500])
def test_the_ends_of_the_page_are_allowed(
    client: TestClient, token: str, session: MagicMock, page: int
) -> None:
    session.execute.side_effect = results([], [], counted(0))

    response = client.get(f"/games?page={page}", headers=auth(token))

    assert response.status_code == 200
    assert response.json()["meta"]["page"] == page


def test_a_page_and_a_cursor_together_are_a_422_with_its_own_code_and_no_query(
    client: TestClient, token: str, session: MagicMock
) -> None:
    cursor = encode_cursor(PLAYED, GAME)

    response = client.get(f"/games?page=1&cursor={cursor}", headers=auth(token))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "page_and_cursor"
    session.execute.assert_not_called()


def test_a_page_needs_a_token_and_a_failed_token_runs_no_query(
    client: TestClient, session: MagicMock
) -> None:
    for headers in ({}, auth("not-a-token")):
        response = client.get("/games?page=1", headers=headers)
        assert response.status_code == 401
    session.execute.assert_not_called()


def test_a_page_counts_as_one_read(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    session.execute.side_effect = results([], [], counted(0))

    client.get("/games?page=1", headers=auth(token))

    assert counter.cells[f"rl:user:{user_of(token)}:read"][0] == 1


def test_a_game_with_no_review_has_no_counts_and_a_dead_one_comes_back_failed(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [
        game_row(analysis_status="none", evals=None),
        game_row(
            id=uuid4(),
            analysis_status="failed",
            analysis_error="analysis_timed_out",
            evals=None,
        ),
    ]
    session.execute.side_effect = results(rows, [])

    body = client.get("/games", headers=auth(token)).json()

    assert [g["counts"] for g in body["data"]] == [None, None]
    assert body["data"][1]["analysis_status"] == "failed"
    assert body["data"][1]["analysis_error"] == "analysis_timed_out"
    text = sql(session.execute.call_args_list[0].args[0])
    assert "games.analysis_started_at < now() - " in text


def test_the_counts_follow_the_goal_of_each_game_site_and_time_class(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [
        game_row(evals=DROP_OF_TWELVE, moves="f2f3"),
        game_row(id=uuid4(), evals=DROP_OF_TWELVE, moves="f2f3", time_class="blitz"),
        game_row(id=uuid4(), evals=DROP_OF_TWELVE, moves="f2f3", site="lichess"),
    ]
    goals = [
        SimpleNamespace(site="chesscom", time_class="rapid", goal_rating=1700),
        SimpleNamespace(site="chesscom", time_class="blitz", goal_rating=800),
    ]
    session.execute.side_effect = results(rows, goals)

    body = client.get("/games", headers=auth(token)).json()

    assert [g["counts"] for g in body["data"]] == [
        {"inaccuracy": 0, "mistake": 1, "blunder": 0},
        {"inaccuracy": 0, "mistake": 0, "blunder": 0},
        {"inaccuracy": 0, "mistake": 1, "blunder": 0},
    ]


def test_the_detail_has_moves_chances_flagged_moves_and_the_goal_used(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(game_row(), goal_row(1700))

    response = client.get(f"/games/{GAME}", headers=auth(token))

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["moves"] == ["f2f3", "e7e5", "g2g4", "d8h4"]
    assert data["goal"] == {
        "site": "chesscom",
        "time_class": "rapid",
        "current_rating": 1600,
        "goal_rating": 1700,
    }
    chances = data["win_chances"]
    assert len(chances) == 5
    assert chances[0] == pytest.approx(51.8, abs=0.1)
    assert chances[4] == pytest.approx(2.5, abs=0.1)
    assert all(0 <= c <= 100 for c in chances)
    [flagged] = data["flagged"]
    assert flagged["half_move"] == 3
    assert flagged["move"] == "g2g4"
    assert flagged["best_move"] == "e2e4"
    assert flagged["severity"] == "blunder"
    assert flagged["chance_before"] == pytest.approx(chances[2], abs=0.05)
    assert flagged["chance_after"] == pytest.approx(chances[3], abs=0.05)
    assert flagged["explanation"] == (
        "This move lets your opponent give checkmate next move. Better was e4."
    )
    assert "evals" not in data
    assert data["counts"] == {"inaccuracy": 0, "mistake": 0, "blunder": 1}


def test_the_detail_has_the_opening_and_where_the_game_left_the_named_lines(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(game_row(), None)

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert data["opening"] == {"eco": "A02", "name": "Bird Opening"}
    assert data["book_exit"] == {"ply": 3, "by": "user"}


@pytest.mark.parametrize(
    ("changes", "book_exit"),
    [
        ({"book_exit_ply": None, "book_exit_by": None}, None),
        ({"book_exit_ply": 12, "book_exit_by": None}, {"ply": 12, "by": None}),
        (
            {"book_exit_ply": 2, "book_exit_by": "opponent"},
            {"ply": 2, "by": "opponent"},
        ),
    ],
)
def test_a_game_that_ended_in_book_has_no_exit_and_an_exit_may_have_no_player(
    client: TestClient,
    token: str,
    session: MagicMock,
    changes: dict[str, Any],
    book_exit: dict[str, Any] | None,
) -> None:
    session.execute.side_effect = results(game_row(**changes), None)

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert data["book_exit"] == book_exit


def test_a_game_with_no_opening_has_neither_an_opening_nor_an_exit(
    client: TestClient, token: str, session: MagicMock
) -> None:
    untagged = game_row(
        opening_eco=None, opening_name=None, book_exit_ply=None, book_exit_by=None
    )
    session.execute.side_effect = results(untagged, None)

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert (data["opening"], data["book_exit"]) == (None, None)


def test_chances_are_from_the_players_side_for_black(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(game_row(user_color="black"), None)

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert data["win_chances"][0] == pytest.approx(48.2, abs=0.1)
    assert data["win_chances"][4] == pytest.approx(97.5, abs=0.1)
    assert data["flagged"] == []
    assert data["goal"] is None


def test_no_goal_is_said_plainly_and_the_middle_row_is_used(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(
        game_row(evals=DROP_OF_TWELVE, moves="f2f3"), None
    )

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert data["goal"] is None
    assert [f["severity"] for f in data["flagged"]] == ["mistake"]


@pytest.mark.parametrize(("goal", "severities"), [(800, []), (1700, ["mistake"])])
def test_changing_the_goal_changes_what_an_old_review_flags(
    client: TestClient,
    token: str,
    session: MagicMock,
    goal: int,
    severities: list[str],
) -> None:
    session.execute.side_effect = results(
        game_row(evals=DROP_OF_TWELVE, moves="f2f3"), goal_row(goal)
    )

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert [f["severity"] for f in data["flagged"]] == severities


BEST_MOVE_PLAYED = [{"cp": 0, "best": "f2f3"}, {"cp": -400, "best": "e7e5"}]


def test_a_move_that_is_the_engines_own_best_move_is_not_counted_whatever_the_drop(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(
        [game_row(evals=BEST_MOVE_PLAYED, moves="f2f3")], []
    )

    body = client.get("/games", headers=auth(token)).json()

    assert body["data"][0]["counts"] == {"inaccuracy": 0, "mistake": 0, "blunder": 0}


def test_a_move_that_is_the_engines_own_best_move_is_not_flagged_whatever_the_drop(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(
        game_row(evals=BEST_MOVE_PLAYED, moves="f2f3"), None
    )

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert data["flagged"] == []
    assert data["counts"] == {"inaccuracy": 0, "mistake": 0, "blunder": 0}


def test_the_list_asks_for_the_moves_because_the_counts_need_them(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])

    client.get("/games", headers=auth(token))

    assert "games.moves" in sql(session.execute.call_args_list[0].args[0])


@pytest.mark.parametrize("best", ["e2e5", "a1a1", "e7e5"])
def test_a_best_move_that_is_not_legal_is_neither_returned_nor_named(
    client: TestClient, token: str, session: MagicMock, best: str
) -> None:
    evals = [{"cp": 0, "best": best}, {"cp": -400, "best": "e7e5"}]
    session.execute.side_effect = results(game_row(evals=evals, moves="f2f3"), None)

    [flagged] = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"][
        "flagged"
    ]

    assert flagged["best_move"] is None
    assert "Better was" not in flagged["explanation"]


def test_a_game_with_no_review_has_empty_chances_and_no_flags(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(
        game_row(analysis_status="none", evals=None), None
    )

    data = client.get(f"/games/{GAME}", headers=auth(token)).json()["data"]

    assert data["win_chances"] == []
    assert data["flagged"] == []
    assert data["counts"] is None
    assert data["moves"] == ["f2f3", "e7e5", "g2g4", "d8h4"]


def test_the_detail_query_is_for_this_user_and_this_game_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(game_row(), None)

    client.get(f"/games/{GAME}", headers=auth(token))

    statement = session.execute.call_args_list[0].args[0]
    assert "games.id = " in sql(statement)
    assert {GAME, user_of(token)} <= set(params(statement))
    goal = session.execute.call_args_list[1].args[0]
    assert {user_of(token), "chesscom", "rapid"} <= set(params(goal))


def test_another_users_or_unknown_game_is_a_404_and_no_goal_is_looked_up(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(None)

    response = client.get(f"/games/{GAME}", headers=auth(token))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert session.execute.call_count == 1


@pytest.mark.parametrize("path", ["x", CANARY, "123", str(GAME) + "x"])
def test_a_game_id_that_is_not_a_uuid_is_a_422(
    client: TestClient, token: str, session: MagicMock, path: str
) -> None:
    response = client.get(f"/games/{path}", headers=auth(token))

    assert response.status_code == 422
    assert CANARY not in response.text
    session.execute.assert_not_called()


def test_the_games_endpoints_need_a_token(client: TestClient) -> None:
    assert client.get("/games").status_code == 401
    assert client.get(f"/games/{GAME}").status_code == 401
    assert client.post(f"/games/{GAME}/analysis").status_code == 401


def start(session: MagicMock, status: tuple[str, bool] | None, reserved: bool) -> None:
    found = MagicMock()
    found.one_or_none.return_value = status
    session.execute.return_value = found
    session.scalar.return_value = GAME if reserved else None


def post(client: TestClient, token: str, game: Any = GAME) -> Any:
    return client.post(f"/games/{game}/analysis", headers=auth(token))


def assert_error(response: Any, status: int, code: str) -> None:
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert CANARY not in response.text


@pytest.mark.parametrize(
    "status", [("none", False), ("failed", False), ("done", False)]
)
def test_a_review_is_saved_as_queued_then_queued_and_answered_with_202(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    status: tuple[str, bool],
) -> None:
    queue = cast(FastAPI, client.app).state.analysis_queue
    start(session, status, reserved=True)

    response = post(client, token)

    assert response.status_code == 202
    assert response.json()["data"] == {"id": str(GAME), "analysis_status": "queued"}
    assert queue.queued == [(GAME, user_of(token))]
    assert database.opened_for == [user_of(token)] * 2


def test_a_game_that_is_not_there_or_not_the_users_is_a_404_and_costs_no_review(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    counter: FakeCounter,
) -> None:
    start(session, None, reserved=False)

    response = post(client, token)

    assert_error(response, 404, "not_found")
    assert not [key for key in counter.calls if ":reviews:" in key]
    assert cast(FastAPI, client.app).state.analysis_queue.queued == []


@pytest.mark.parametrize("status", ["queued", "running"])
def test_a_review_that_is_waiting_or_running_is_a_409_and_costs_no_review(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    counter: FakeCounter,
    status: str,
) -> None:
    start(session, (status, False), reserved=False)

    response = post(client, token)

    assert_error(response, 409, "analysis_in_progress")
    assert not [key for key in counter.calls if ":reviews:" in key]
    assert cast(FastAPI, client.app).state.analysis_queue.queued == []


def test_a_game_that_already_has_a_review_from_this_engine_is_a_409(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    counter: FakeCounter,
) -> None:
    start(session, ("done", True), reserved=False)

    response = post(client, token)

    assert_error(response, 409, "already_reviewed")
    assert not [key for key in counter.calls if ":reviews:" in key]


def test_a_game_taken_by_someone_else_between_the_check_and_the_save_is_a_409(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
) -> None:
    start(session, ("none", False), reserved=False)

    response = post(client, token)

    assert_error(response, 409, "analysis_in_progress")
    assert cast(FastAPI, client.app).state.analysis_queue.queued == []


def test_the_thirty_first_review_of_the_day_is_a_429_with_its_own_code_and_a_wait(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    counter: FakeCounter,
) -> None:
    start(session, ("none", False), reserved=True)
    key = day_key(user_of(token), datetime.now(UTC))
    counter.cells[key] = (28, counter.now() + 3600)

    results_ = [post(client, token) for _ in range(3)]

    assert [r.status_code for r in results_] == [202, 202, 429]
    assert_error(results_[2], 429, "daily_review_limit_reached")
    assert 0 < int(results_[2].headers["retry-after"]) <= 3600
    assert len(cast(FastAPI, client.app).state.analysis_queue.queued) == 2
    assert counter.cells[key][0] == 31


def test_the_review_limit_is_counted_by_utc_day(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    counter: FakeCounter,
) -> None:
    start(session, ("none", False), reserved=True)

    post(client, token)

    [key] = [k for k in counter.cells if ":reviews:" in k]
    assert key.rsplit(":", 1)[1] == datetime.now(UTC).strftime("%Y-%m-%d")
    remaining = counter.cells[key][1] - counter.now()
    assert 0 < remaining <= 86_400


def test_when_the_limiter_is_down_a_review_is_a_503_and_nothing_is_saved(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    counter: FakeCounter,
) -> None:
    start(session, ("none", False), reserved=True)
    counter.failure = ConnectionError("redis is down")
    counter.failing_prefix = f"rl:user:{user_of(token)}:reviews"

    response = post(client, token)

    assert_error(response, 503, "service_unavailable")
    session.scalar.assert_not_called()
    assert cast(FastAPI, client.app).state.analysis_queue.queued == []


def test_when_queueing_fails_the_game_is_marked_failed_and_the_answer_is_a_503(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
    caplog: pytest.LogCaptureFixture,
) -> None:
    queue = cast(FastAPI, client.app).state.analysis_queue
    start(session, ("none", False), reserved=True)
    queue.failure = ConnectionError(f"redis://{CANARY}@example.com is down")

    with caplog.at_level(logging.DEBUG):
        response = post(client, token)

    assert_error(response, 503, "service_unavailable")
    assert CANARY not in caplog.text
    assert "review not queued ConnectionError" in caplog.text
    mark = session.execute.call_args_list[-1].args[0]
    assert {"failed", "queue_unavailable", GAME, user_of(token)} <= set(params(mark))
    assert queue.queued == []


@pytest.mark.parametrize("game", ["x", CANARY, "123"])
def test_a_game_id_that_is_not_a_uuid_costs_no_review_and_touches_nothing(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    game: str,
) -> None:
    response = post(client, token, game)

    assert_error(response, 422, "invalid_request")
    session.execute.assert_not_called()
    assert not [key for key in counter.calls if ":reviews:" in key]


def test_the_body_is_not_read_and_no_id_comes_from_the_client(
    client: TestClient,
    token: str,
    session: MagicMock,
    database: FakeDatabase,
) -> None:
    start(session, ("none", False), reserved=True)

    response = client.post(
        f"/games/{GAME}/analysis",
        json={"id": str(uuid4()), "user_id": str(uuid4()), "status": "done"},
        headers=auth(token),
    )

    assert response.status_code == 202
    assert cast(FastAPI, client.app).state.analysis_queue.queued == [
        (GAME, user_of(token))
    ]


def lines(ply: int = 3) -> list[dict[str, Any]]:
    """The same three moves in every group, with the group's number as the first chance
    so a test can tell which group the answer came from."""
    buckets = [[["e2e4", 40 + n], ["d2d4", 20], ["g1h3", 10]] for n in range(11)]
    return [{"ply": ply, "buckets": buckets}]


def detail(
    client: TestClient,
    token: str,
    session: MagicMock,
    row: GameRow,
    goal: SimpleNamespace | None,
) -> dict[str, Any]:
    session.execute.side_effect = results(row, goal)
    data: dict[str, Any] = client.get(f"/games/{GAME}", headers=auth(token)).json()[
        "data"
    ]
    return data


def test_a_flagged_move_has_what_players_near_the_goal_play_and_the_rating_used(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = detail(client, token, session, game_row(human_moves=lines()), goal_row(1700))

    [flagged] = data["flagged"]
    assert flagged["human_moves"] == [
        {"san": "e4", "uci": "e2e4", "pct": 48},
        {"san": "d4", "uci": "d2d4", "pct": 20},
        {"san": "Nh3", "uci": "g1h3", "pct": 10},
    ]
    assert data["human_rating"] == 1700
    assert data["review_outdated"] is False


@pytest.mark.parametrize(
    ("site", "goal", "group"),
    [
        ("lichess", 1099, 0),
        ("lichess", 1100, 1),
        ("lichess", 1700, 7),
        ("lichess", 2400, 10),
        ("chesscom", 1000, 4),
        ("chesscom", 1200, 5),
        ("chesscom", 1700, 8),
        ("chesscom", 2500, 10),
    ],
)
def test_the_group_comes_from_the_goal_on_the_lichess_scale_but_the_page_gets_the_goal(
    client: TestClient,
    token: str,
    session: MagicMock,
    site: str,
    goal: int,
    group: int,
) -> None:
    row = game_row(site=site, human_moves=lines())

    data = detail(client, token, session, row, goal_row(goal, site))

    assert data["flagged"][0]["human_moves"][0]["pct"] == 40 + group
    assert data["human_rating"] == goal


def test_with_no_goal_there_are_no_lines_and_no_rating_but_the_review_is_current(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = detail(client, token, session, game_row(human_moves=lines()), None)

    assert [f["human_moves"] for f in data["flagged"]] == [None]
    assert data["human_rating"] is None
    assert data["review_outdated"] is False


def test_a_review_from_phase_one_is_outdated_and_has_no_lines(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = detail(client, token, session, game_row(human_moves=None), goal_row(1700))

    assert data["review_outdated"] is True
    assert [f["human_moves"] for f in data["flagged"]] == [None]
    assert data["human_rating"] is None
    assert len(data["flagged"]) == 1


def test_a_game_with_no_review_is_not_outdated(
    client: TestClient, token: str, session: MagicMock
) -> None:
    row = game_row(analysis_status="none", evals=None)

    data = detail(client, token, session, row, goal_row(1700))

    assert data["review_outdated"] is False
    assert data["human_rating"] is None
    assert data["flagged"] == []


def test_a_review_that_flagged_nothing_for_maia_leaves_the_move_without_a_line(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = detail(client, token, session, game_row(human_moves=[]), goal_row(1700))

    assert [f["human_moves"] for f in data["flagged"]] == [None]
    assert data["review_outdated"] is False
    assert data["human_rating"] == 1700


def test_a_move_of_maia_that_is_not_legal_is_left_out_and_never_a_500(
    client: TestClient, token: str, session: MagicMock
) -> None:
    stored = lines()
    stored[0]["buckets"] = [[["e2e5", 60], ["e2e4", 30], ["a1a8", 5]]] * 11

    data = detail(client, token, session, game_row(human_moves=stored), goal_row(1700))

    assert data["flagged"][0]["human_moves"] == [
        {"san": "e4", "uci": "e2e4", "pct": 30}
    ]


def test_a_line_of_only_illegal_moves_is_no_line(
    client: TestClient, token: str, session: MagicMock
) -> None:
    stored = lines()
    stored[0]["buckets"] = [[["e2e5", 60], ["a1a8", 5]]] * 11

    data = detail(client, token, session, game_row(human_moves=stored), goal_row(1700))

    assert data["flagged"][0]["human_moves"] is None


def test_lines_are_matched_to_flagged_moves_by_their_half_move(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = detail(
        client,
        token,
        session,
        game_row(human_moves=lines(ply=1)),
        goal_row(1700),
    )

    assert [f["human_moves"] for f in data["flagged"]] == [None]


def test_stored_lines_that_do_not_fit_the_shape_are_a_500_without_their_content(
    client: TestClient, token: str, session: MagicMock
) -> None:
    broken = [{"ply": 3, "buckets": [[[CANARY, 1]]] * 11}]
    session.execute.side_effect = results(game_row(human_moves=broken), None)

    response = client.get(f"/games/{GAME}", headers=auth(token))

    assert response.status_code == 500
    assert CANARY not in response.text


def test_the_list_never_asks_for_the_lines_and_the_detail_does(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results([], [])
    client.get("/games", headers=auth(token))
    listed = sql(session.execute.call_args_list[0].args[0])
    session.execute.side_effect = results(game_row(), None)
    client.get(f"/games/{GAME}", headers=auth(token))
    shown = sql(session.execute.call_args_list[-2].args[0])

    assert "human_moves" not in listed
    assert "analyses.human_moves" in shown


def test_a_review_by_another_engine_or_node_limit_is_outdated_whatever_its_lines(
    client: TestClient, token: str, session: MagicMock
) -> None:
    stale = game_row(human_moves=lines(), current_review=False)

    data = detail(client, token, session, stale, goal_row(1700))

    assert data["review_outdated"] is True
    assert data["flagged"][-1]["human_moves"][0]["san"] == "e4"
    assert data["human_rating"] == 1700


@pytest.mark.parametrize(
    ("lines_stored", "current", "outdated"),
    [(True, True, False), (True, False, True), (False, False, True)],
)
def test_the_review_is_outdated_exactly_when_the_review_test_says_it_is_not_current(
    client: TestClient,
    token: str,
    session: MagicMock,
    lines_stored: bool,
    current: bool,
    outdated: bool,
) -> None:
    row = game_row(
        human_moves=lines() if lines_stored else None, current_review=current
    )

    data = detail(client, token, session, row, None)

    assert data["review_outdated"] is outdated


def test_a_game_with_no_review_is_never_outdated_whatever_the_test_says(
    client: TestClient, token: str, session: MagicMock
) -> None:
    row = game_row(analysis_status="none", evals=None, current_review=False)

    assert detail(client, token, session, row, None)["review_outdated"] is False


def test_the_detail_asks_the_database_the_same_question_that_reserving_a_review_does(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = results(game_row(), None)

    client.get(f"/games/{GAME}", headers=auth(token))

    statement = session.execute.call_args_list[0].args[0]
    text = sql(statement)
    assert "AS current_review" in text
    assert "analyses.engine = " in text
    assert "analyses.node_limit = " in text
    assert "analyses.human_moves IS NOT NULL" in text
    assert {"Stockfish 19", 250_000} <= set(params(statement))
    shared = sql(select(current_review()))
    assert shared.count("analyses.human_moves IS NOT NULL") == 1
