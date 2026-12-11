"""A real API and the real database: the weakness summary over the newest reviewed
games, for the user who asks and nobody else.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from redis import Redis
from sqlalchemy import Engine, delete, insert

from stack_tests.api import ApiProcess
from stack_tests.data import table
from stack_tests.people import Person, call, wipe
from stack_tests.review_helpers import (
    DROP_OF_TWELVE,
    FOOLS_EVALS,
    add_game,
    add_review,
    read_game,
)
from stack_tests.sync_helpers import forget_reviews

pytestmark = pytest.mark.usefixtures("clean_limits")

PICKS = [["e2e4", 50], ["d2d4", 30], ["g2g4", 12]]
LINE = {"ply": 3, "buckets": [PICKS] * 11}
NO_DROP = [{"cp": 0, "best": "e2e4"}, {"cp": 0, "best": "e7e5"}]
ZERO = {"inaccuracy": 0, "mistake": 0, "blunder": 0}
CANARY = "canary-5b8e1"
WINDOW = 100


@pytest.fixture(autouse=True)
def clean(
    admin_engine: Engine, redis_client: Redis, person_a: Person, person_b: Person
) -> Iterator[None]:
    def clean_up() -> None:
        forget_reviews(redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    yield
    clean_up()


def summary(api: ApiProcess, person: Person, query: str = "") -> dict[str, Any]:
    response = call(api, "GET", f"/weaknesses{query}", person.token)
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def set_goal(
    api: ApiProcess,
    person: Person,
    goal: int,
    site: str = "chesscom",
    kind: str = "rapid",
) -> None:
    body = {"current_rating": goal - 100, "goal_rating": goal}
    put = call(api, "PUT", f"/goals/{site}/{kind}", person.token, json=body)
    assert put.status_code == 200


def reviewed(admin_engine: Engine, person: Person, number: int = 0, **game: Any) -> str:
    game_id = add_game(
        admin_engine, person.user_id, number=number, moves="f2f3", **game
    )
    add_review(admin_engine, person.user_id, game_id, DROP_OF_TWELVE)
    return str(game_id)


def test_the_summary_counts_a_reviewed_game_and_agrees_with_its_review_page(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(admin_engine, person_a.user_id, game_id, FOOLS_EVALS, human_moves=[LINE])
    set_goal(api, person_a, 1500)

    data = summary(api, person_a)

    assert data == {
        "games": 1,
        "phases": [
            {
                "phase": "opening",
                "your_moves": 2,
                "flagged": {"inaccuracy": 0, "mistake": 0, "blunder": 1},
            },
            {"phase": "middlegame", "your_moves": 0, "flagged": ZERO},
            {"phase": "endgame", "your_moves": 0, "flagged": ZERO},
        ],
        "types": [
            {
                "type": "allowed_mate",
                "flagged": {"inaccuracy": 0, "mistake": 0, "blunder": 1},
                "also_at_goal": 1,
                "rare_at_goal": 0,
                "unknown_at_goal": 0,
                "examples": [{"game_id": str(game_id), "half_move": 3}],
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
    [flagged] = read_game(api, person_a, game_id)["flagged"]
    assert flagged["half_move"] == 3
    assert "lets your opponent give checkmate" in flagged["explanation"]
    call(api, "DELETE", "/goals/chesscom/rapid", person_a.token)
    data = summary(api, person_a)
    assert data["goals"] == []
    assert [t["unknown_at_goal"] for t in data["types"]] == [1]


def test_user_b_gets_nothing_of_user_as_reviewed_games_or_goals(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    mine = [reviewed(admin_engine, person_a, number) for number in range(3)]
    set_goal(api, person_a, 1500)

    empty = summary(api, person_b)
    assert empty["games"] == 0
    assert empty["types"] == []
    assert empty["goals"] == []
    assert sum(p["your_moves"] for p in empty["phases"]) == 0
    theirs = reviewed(admin_engine, person_b, 9)
    found = summary(api, person_b)
    assert found["games"] == 1
    assert [e["game_id"] for t in found["types"] for e in t["examples"]] == [theirs]
    assert found["goals"] == []
    for query in ("", "?site=chesscom", "?time_class=rapid"):
        assert not set(mine) & {
            e["game_id"]
            for t in summary(api, person_b, query)["types"]
            for e in t["examples"]
        }
    assert summary(api, person_a)["games"] == 3
    assert theirs not in str(summary(api, person_a))


def test_only_the_newest_hundred_reviewed_games_count_and_unreviewed_ones_take_no_place(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    oldest = reviewed(admin_engine, person_a, 0)
    base = datetime(2026, 7, 1, tzinfo=UTC)
    games, reviews = table("games"), table("analyses")
    ids = [uuid4() for _ in range(WINDOW)]
    with admin_engine.begin() as connection:
        connection.execute(
            insert(games),
            [
                {
                    "id": found,
                    "user_id": person_a.user_id,
                    "site": "chesscom",
                    "external_id": f"window-{n}",
                    "played_at": base + timedelta(minutes=n),
                    "time_class": "rapid",
                    "user_color": "white",
                    "result": "win",
                    "user_rating": 1000,
                    "opponent_rating": 1000,
                    "moves": "f2f3",
                    "analysis_status": "done",
                }
                for n, found in enumerate(ids)
            ],
        )
        connection.execute(
            insert(reviews),
            [
                {
                    "game_id": found,
                    "user_id": person_a.user_id,
                    "engine": "Stockfish 19",
                    "node_limit": 250_000,
                    "evals": NO_DROP,
                }
                for found in ids
            ],
        )
    for number in range(100, 105):
        add_game(
            admin_engine,
            person_a.user_id,
            number=number,
            played_at=base + timedelta(days=1, minutes=number),
        )

    data = summary(api, person_a)

    assert data["games"] == WINDOW
    assert data["types"] == []
    assert sum(p["your_moves"] for p in data["phases"]) == WINDOW
    with admin_engine.begin() as connection:
        connection.execute(delete(reviews).where(reviews.c.game_id == ids[0]))
    data = summary(api, person_a)
    assert data["games"] == WINDOW
    assert [e["game_id"] for t in data["types"] for e in t["examples"]] == [oldest]


def test_the_site_and_time_class_filters_narrow_the_summary_and_the_goals(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    reviewed(admin_engine, person_a, 1)
    reviewed(admin_engine, person_a, 2, site="lichess", time_class="blitz")
    reviewed(admin_engine, person_a, 3, site="lichess", time_class="rapid")
    set_goal(api, person_a, 1500)
    set_goal(api, person_a, 1600, "lichess", "blitz")
    set_goal(api, person_a, 1700, "lichess", "bullet")

    def seen(query: str) -> tuple[int, list[tuple[str, str]]]:
        data = summary(api, person_a, query)
        return data["games"], [(g["site"], g["time_class"]) for g in data["goals"]]

    both = [("chesscom", "rapid"), ("lichess", "blitz")]
    assert seen("") == (3, both)
    assert seen("?site=lichess") == (2, [("lichess", "blitz")])
    assert seen("?time_class=rapid") == (2, [("chesscom", "rapid")])
    assert seen("?site=lichess&time_class=blitz") == (1, [("lichess", "blitz")])
    assert seen("?site=chesscom&time_class=blitz") == (0, [])


def test_a_bad_value_is_a_422_that_echoes_nothing_and_no_token_is_a_401(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    reviewed(admin_engine, person_a)
    for query in (
        "?site=other",
        "?time_class=daily",
        f"?site={CANARY}",
        "?site=%27%20OR%20%271%27%3D%271",
        f"?time_class={CANARY}",
    ):
        refused = call(api, "GET", f"/weaknesses{query}", person_a.token)
        assert refused.status_code == 422, query
        assert refused.json()["error"]["code"] == "invalid_request"
        assert CANARY not in refused.text
    assert call(api, "GET", "/weaknesses").status_code == 401
    assert call(api, "GET", "/weaknesses", "not-a-token").status_code == 401
    assert summary(api, person_a)["games"] == 1


def test_the_eleventh_summary_in_a_minute_is_a_429_and_the_counter_expires(
    api: ApiProcess, person_a: Person, redis_client: Redis
) -> None:
    for _ in range(10):
        assert call(api, "GET", "/weaknesses", person_a.token).status_code == 200

    refused = call(api, "GET", "/weaknesses", person_a.token)

    assert refused.status_code == 429
    assert 0 < int(refused.headers["retry-after"]) <= 60
    assert 0 < redis_client.ttl(f"rl:user:{person_a.user_id}:weaknesses") <= 60
    assert call(api, "GET", "/games", person_a.token).status_code == 200
