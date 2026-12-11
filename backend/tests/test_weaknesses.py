from types import SimpleNamespace
from typing import Any, NamedTuple, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app import weakness_tags, weaknesses
from tests.support import FakeCounter, FakeDatabase, user_of
from tests.weakness_data import worst_game

CANARY = "canary-7d3f9"
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
FOOLS_MOVES = "f2f3 e7e5 g2g4 d8h4"
FOOLS_EVALS: list[dict[str, Any]] = [
    {"cp": 20, "best": "e2e4"},
    {"cp": -30, "best": "e7e5"},
    {"cp": -90, "best": "e2e4"},
    {"mate": -1, "best": "d8h4"},
    {"end": "checkmate"},
]
ZERO = {"inaccuracy": 0, "mistake": 0, "blunder": 0}
BLUNDER = {"inaccuracy": 0, "mistake": 0, "blunder": 1}


class GameRow(NamedTuple):
    id: UUID
    site: str
    time_class: str
    user_color: str
    moves: str
    evals: Any
    human_moves: Any


def game(**changes: Any) -> GameRow:
    row = GameRow(
        id=uuid4(),
        site="chesscom",
        time_class="rapid",
        user_color="white",
        moves=FOOLS_MOVES,
        evals=FOOLS_EVALS,
        human_moves=None,
    )
    return row._replace(**changes)


def goal(site: str = "chesscom", time_class: str = "rapid", rating: int = 1500) -> Any:
    return SimpleNamespace(
        site=site,
        time_class=time_class,
        current_rating=rating - 100,
        goal_rating=rating,
    )


def answers(rows: list[Any], goals: list[Any] | None = None) -> list[MagicMock]:
    made = []
    for found in (rows, goals or []):
        result = MagicMock()
        result.all.return_value = found
        made.append(result)
    return made


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> list[Any]:
    return list(statement.compile(dialect=DIALECT).params.values())


def read(
    client: TestClient,
    token: str,
    session: MagicMock,
    rows: list[Any],
    goals: list[Any] | None = None,
    query: str = "",
) -> dict[str, Any]:
    session.execute.side_effect = answers(rows, goals)
    response = client.get(f"/weaknesses{query}", headers=auth(token))
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def test_with_nothing_reviewed_every_phase_is_there_with_zeros(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = read(client, token, session, [])

    assert data == {
        "games": 0,
        "phases": [
            {"phase": "opening", "your_moves": 0, "flagged": ZERO},
            {"phase": "middlegame", "your_moves": 0, "flagged": ZERO},
            {"phase": "endgame", "your_moves": 0, "flagged": ZERO},
        ],
        "types": [],
        "goals": [],
    }


def test_one_reviewed_game_gives_its_moves_phases_types_and_the_goal_used(
    client: TestClient, token: str, session: MagicMock
) -> None:
    mine = game()

    data = read(client, token, session, [mine], [goal(), goal("lichess", "bullet")])

    assert data == {
        "games": 1,
        "phases": [
            {"phase": "opening", "your_moves": 2, "flagged": BLUNDER},
            {"phase": "middlegame", "your_moves": 0, "flagged": ZERO},
            {"phase": "endgame", "your_moves": 0, "flagged": ZERO},
        ],
        "types": [
            {
                "type": "allowed_mate",
                "flagged": BLUNDER,
                "also_at_goal": 0,
                "rare_at_goal": 0,
                "unknown_at_goal": 1,
                "examples": [{"game_id": str(mine.id), "half_move": 3}],
            }
        ],
        "goals": [
            {
                "site": "chesscom",
                "time_class": "rapid",
                "current_rating": 1400,
                "goal_rating": 1500,
            }
        ],
    }


def test_the_goal_tag_counts_come_from_the_stored_line_of_the_goal_s_group(
    client: TestClient, token: str, session: MagicMock
) -> None:
    picks = [["g2g4", 12], ["d2d4", 30], ["b1c3", 15]]
    line = {"ply": 3, "buckets": [picks] * 11}

    data = read(client, token, session, [game(human_moves=[line])], [goal()])

    [row] = data["types"]
    assert [row[k] for k in ("also_at_goal", "rare_at_goal", "unknown_at_goal")] == [
        1,
        0,
        0,
    ]


def test_each_game_is_judged_at_the_goal_of_its_own_site_and_time_class(
    client: TestClient, token: str, session: MagicMock
) -> None:
    evals = [FOOLS_EVALS[0], {"cp": -60, "best": "e7e5"}, *FOOLS_EVALS[2:]]
    rapid, blitz = game(evals=evals), game(evals=evals, time_class="blitz")

    data = read(client, token, session, [rapid, blitz], [goal(rating=1700)])

    [opening, *_] = data["phases"]
    assert opening["flagged"] == {"inaccuracy": 1, "mistake": 0, "blunder": 2}
    [other, mate] = data["types"]
    assert (other["type"], other["flagged"]) == (
        "allowed_mate",
        {"inaccuracy": 0, "mistake": 0, "blunder": 2},
    )
    assert mate["type"] == "other"


def test_types_come_most_common_first_with_three_examples_newest_first(
    client: TestClient, token: str, session: MagicMock
) -> None:
    games = [game() for _ in range(4)]

    data = read(client, token, session, games)

    [row] = data["types"]
    assert row["flagged"] == {"inaccuracy": 0, "mistake": 0, "blunder": 4}
    assert row["examples"] == [
        {"game_id": str(found.id), "half_move": 3} for found in games[:3]
    ]


def test_the_answer_holds_no_moves_positions_names_or_opponents(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = read(client, token, session, [game()], [goal()])

    assert set(data) == {"games", "phases", "types", "goals"}
    assert set(data["types"][0]["examples"][0]) == {"game_id", "half_move"}
    assert set(data["goals"][0]) == {
        "site",
        "time_class",
        "current_rating",
        "goal_rating",
    }


def test_the_read_is_this_users_newest_reviewed_games_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    read(client, token, session, [])

    statement = session.execute.call_args_list[0].args[0]
    text = sql(statement)
    assert "FROM games JOIN analyses ON analyses.game_id = games.id" in text
    assert "WHERE games.user_id = %(user_id_1)s::UUID ORDER BY" in text
    assert "ORDER BY games.played_at DESC, games.id DESC" in text
    assert user_of(token) in params(statement)
    assert 100 in params(statement)
    assert "human_moves" in text
    goals = sql(session.execute.call_args_list[1].args[0])
    assert "WHERE rating_goals.user_id = %(user_id_1)s::UUID" in goals


def test_the_filters_are_equality_checks_on_bound_values(
    client: TestClient, token: str, session: MagicMock
) -> None:
    read(client, token, session, [], query="?site=lichess&time_class=bullet")

    statement = session.execute.call_args_list[0].args[0]
    text = sql(statement)
    assert "games.site = %(site_1)s" in text
    assert "games.time_class = %(time_class_1)s" in text
    assert {"lichess", "bullet"} <= set(params(statement))


@pytest.mark.parametrize(
    "query",
    [
        "site=other",
        "time_class=daily",
        f"site={CANARY}",
        f"time_class={CANARY}",
        "site=%27%20or%201=1",
        "site=",
        f"site=chesscom&time_class={CANARY}",
    ],
)
def test_a_value_outside_the_vocabulary_is_a_422_that_does_not_echo_it(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    query: str,
) -> None:
    response = client.get(f"/weaknesses?{query}", headers=auth(token))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert CANARY not in response.text
    session.execute.assert_not_called()
    assert not [key for key in counter.calls if key.endswith(":weaknesses")]


def test_the_transaction_ends_before_the_replay_starts(
    client: TestClient, token: str, session: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    events: list[str] = []
    cast(FastAPI, client.app).state.database = FakeDatabase(session, events)
    replay = weakness_tags.tag_game

    def watched(row: Any, rating: int | None) -> Any:
        events.append("replay")
        return replay(row, rating)

    monkeypatch.setattr(weaknesses, "tag_game", watched)

    read(client, token, session, [game(), game()], [goal()])

    assert events == ["open", "close", "replay", "replay"]


def test_the_eleventh_summary_in_a_minute_is_a_429_with_a_wait(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    session.execute.return_value.all.return_value = []

    statuses = [client.get("/weaknesses", headers=auth(token)) for _ in range(11)]

    assert [r.status_code for r in statuses] == [200] * 10 + [429]
    assert 0 < int(statuses[-1].headers["retry-after"]) <= 60
    key = f"rl:user:{user_of(token)}:weaknesses"
    assert counter.cells[key][0] == 11


def test_the_limit_is_kept_for_each_user(
    client: TestClient, token: str, signer: Any, jwks: Any, session: MagicMock
) -> None:
    session.execute.return_value.all.return_value = []
    other = signer.token(jwks.url)
    for _ in range(10):
        client.get("/weaknesses", headers=auth(token))

    assert client.get("/weaknesses", headers=auth(token)).status_code == 429
    assert client.get("/weaknesses", headers=auth(other)).status_code == 200


def test_when_the_limiter_is_down_the_summary_is_a_503_and_nothing_is_read(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    counter.failure = ConnectionError("redis is down")
    counter.failing_prefix = f"rl:user:{user_of(token)}:weaknesses"

    response = client.get("/weaknesses", headers=auth(token))

    assert response.status_code == 503
    session.execute.assert_not_called()


def test_a_request_with_no_valid_token_is_a_401_and_reads_nothing(
    client: TestClient, session: MagicMock
) -> None:
    for headers in ({}, auth("not-a-token")):
        response = client.get("/weaknesses", headers=headers)

        assert response.status_code == 401

    session.execute.assert_not_called()


TWO_FLAGGED = [FOOLS_EVALS[0], {"cp": -60, "best": "e7e5"}, *FOOLS_EVALS[2:]]


def line(*picks: tuple[str, int]) -> dict[str, Any]:
    return {"ply": 3, "buckets": [[list(pick) for pick in picks]] * 11}


def test_games_are_taken_newest_first_until_the_flagged_moves_reach_the_cap(
    client: TestClient,
    token: str,
    session: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(weaknesses, "WEAKNESS_FLAGGED", 3)
    games = [game() for _ in range(5)]

    data = read(client, token, session, games)

    assert data["games"] == 3
    assert sum(p["your_moves"] for p in data["phases"]) == 6
    [row] = data["types"]
    assert row["flagged"] == {"inaccuracy": 0, "mistake": 0, "blunder": 3}
    assert [e["game_id"] for e in row["examples"]] == [str(g.id) for g in games[:3]]


def test_one_flagged_move_short_of_the_cap_the_next_game_is_taken_whole(
    client: TestClient,
    token: str,
    session: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(weaknesses, "WEAKNESS_FLAGGED", 5)
    games = [game(evals=TWO_FLAGGED) for _ in range(4)]

    data = read(client, token, session, games, [goal(rating=1700)])

    assert data["games"] == 3
    assert sum(sum(p["flagged"].values()) for p in data["phases"]) == 6
    assert {t["type"]: t["flagged"] for t in data["types"]} == {
        "allowed_mate": {"inaccuracy": 0, "mistake": 0, "blunder": 3},
        "other": {"inaccuracy": 3, "mistake": 0, "blunder": 0},
    }
    ids = {e["game_id"] for t in data["types"] for e in t["examples"]}
    assert ids == {str(g.id) for g in games[:3]}


def test_the_newest_game_counts_even_when_it_alone_is_over_the_cap(
    client: TestClient,
    token: str,
    session: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(weaknesses, "WEAKNESS_FLAGGED", 1)

    data = read(
        client,
        token,
        session,
        [game(evals=TWO_FLAGGED), game(evals=TWO_FLAGGED)],
        [goal(rating=1700)],
    )

    assert data["games"] == 1
    assert sum(sum(p["flagged"].values()) for p in data["phases"]) == 2


def test_a_goal_that_only_games_past_the_cap_use_is_left_out(
    client: TestClient,
    token: str,
    session: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(weaknesses, "WEAKNESS_FLAGGED", 1)
    rows = [game(), game(site="lichess", time_class="blitz")]

    data = read(client, token, session, rows, [goal(), goal("lichess", "blitz")])

    assert [(g["site"], g["time_class"]) for g in data["goals"]] == [
        ("chesscom", "rapid")
    ]


def test_below_the_cap_every_game_is_taken(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = read(client, token, session, [game() for _ in range(20)])

    assert data["games"] == 20


def test_for_every_type_the_goal_tags_add_up_to_its_severities(
    client: TestClient, token: str, session: MagicMock
) -> None:
    also = line(("g2g4", 12), ("d2d4", 30), ("e2e4", 40))
    rare = line(("e2e4", 50), ("d2d4", 30), ("b1c3", 8))
    rows = [
        game(evals=TWO_FLAGGED, human_moves=[also]),
        game(evals=TWO_FLAGGED, human_moves=[rare]),
        game(evals=TWO_FLAGGED),
        game(),
    ]

    data = read(client, token, session, rows, [goal(rating=1700)])

    assert {t["type"] for t in data["types"]} == {"allowed_mate", "other"}
    for row in data["types"]:
        tags = row["also_at_goal"] + row["rare_at_goal"] + row["unknown_at_goal"]
        assert tags == sum(row["flagged"].values())
    by_type = {t["type"]: t for t in data["types"]}
    assert [by_type["allowed_mate"][k] for k in ("also_at_goal", "rare_at_goal")] == [
        1,
        1,
    ]


def test_the_real_cap_stops_a_request_between_3000_and_3299_flagged_moves(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [game(**worst_game(seed=seed)) for seed in range(1, 14)]

    data = read(client, token, session, rows, [goal()])

    flagged = sum(sum(p["flagged"].values()) for p in data["phases"])
    assert 3000 <= flagged <= 3299
    assert data["games"] < len(rows)
