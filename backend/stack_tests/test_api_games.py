"""A real API and the real database. Nothing listens to the `analysis` queue here, so
a queued review stays queued and the test can look at it.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from redis import Redis
from sqlalchemy import Engine, delete, select, update

from app.reviews import day_key
from stack_tests.api import ApiProcess
from stack_tests.data import table
from stack_tests.people import Person, call, count, wipe
from stack_tests.review_helpers import (
    DROP_OF_TWELVE,
    FOOLS_EVALS,
    add_game,
    add_review,
    game_row,
    list_games,
    queued_for,
    read_game,
    reviews_of,
    set_game,
    start_review,
)
from stack_tests.sync_helpers import forget_reviews

pytestmark = pytest.mark.usefixtures("clean_limits")
LINES = [{"ply": 3, "buckets": [[["e2e4", 40 + n], ["d2d4", 20]] for n in range(11)]}]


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


def reviewed(admin_engine: Engine, person: Person, number: int = 0) -> str:
    game_id = add_game(admin_engine, person.user_id, number=number, moves="f2f3")
    add_review(admin_engine, person.user_id, game_id, DROP_OF_TWELVE)
    return str(game_id)


def test_a_review_is_queued_with_ids_only_and_the_game_shows_it_is_waiting(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)

    started = start_review(api, person_a, game_id)

    assert started.status_code == 202
    assert started.json()["data"] == {"id": str(game_id), "analysis_status": "queued"}
    row = game_row(admin_engine, game_id)
    assert (row["analysis_status"], row["analysis_error"]) == ("queued", None)
    assert row["analysis_started_at"] is not None
    assert queued_for(redis_client, person_a) == [[str(game_id), str(person_a.user_id)]]
    shown = read_game(api, person_a, game_id)
    assert (shown["analysis_status"], shown["win_chances"], shown["flagged"]) == (
        "queued",
        [],
        [],
    )
    [listed] = list_games(api, person_a).json()["data"]
    assert (listed["analysis_status"], listed["counts"]) == ("queued", None)


def test_a_review_that_is_waiting_cannot_be_started_again(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    start_review(api, person_a, game_id)

    again = start_review(api, person_a, game_id)

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "analysis_in_progress"
    assert len(queued_for(redis_client, person_a)) == 1


def test_a_game_with_a_review_from_this_engine_is_409_and_one_from_another_is_not(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    done = reviewed(admin_engine, person_a, 1)
    old = reviewed(admin_engine, person_a, 2)
    analyses = table("analyses")
    with admin_engine.begin() as connection:
        connection.execute(
            update(analyses)
            .where(analyses.c.game_id == old)
            .values(engine="Stockfish 18")
        )

    refused = start_review(api, person_a, done)
    allowed = start_review(api, person_a, old)

    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "already_reviewed"
    assert allowed.status_code == 202
    assert len(reviews_of(admin_engine, old)) == 1
    assert len(queued_for(redis_client, person_a)) == 1


def test_a_failed_review_can_be_started_again(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id, status="failed")
    set_game(admin_engine, game_id, analysis_error="engine_failed")

    started = start_review(api, person_a, game_id)

    assert started.status_code == 202
    row = game_row(admin_engine, game_id)
    assert (row["analysis_status"], row["analysis_error"]) == ("queued", None)


def test_a_dead_review_shows_as_failed_and_a_live_one_does_not(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    ages = {
        "dead_running": ("running", 21),
        "live_running": ("running", 19),
        "dead_queued": ("queued", 361),
        "live_queued": ("queued", 21),
    }
    ids = {
        name: add_game(
            admin_engine,
            person_a.user_id,
            number=number,
            status=status,
            age_minutes=age,
        )
        for number, (name, (status, age)) in enumerate(ages.items(), start=1)
    }

    listed = {g["id"]: g for g in list_games(api, person_a).json()["data"]}

    for name in ("dead_running", "dead_queued"):
        shown = read_game(api, person_a, ids[name])
        assert (shown["analysis_status"], shown["analysis_error"]) == (
            "failed",
            "analysis_timed_out",
        )
        assert listed[str(ids[name])]["analysis_status"] == "failed"
        assert listed[str(ids[name])]["analysis_error"] == "analysis_timed_out"
    for name, status in (("live_running", "running"), ("live_queued", "queued")):
        assert read_game(api, person_a, ids[name])["analysis_status"] == status
        assert listed[str(ids[name])]["analysis_status"] == status
        assert start_review(api, person_a, ids[name]).status_code == 409


@pytest.mark.parametrize(("status", "age"), [("queued", 361), ("running", 21)])
def test_a_dead_review_can_be_started_again(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    status: str,
    age: int,
) -> None:
    dead = add_game(admin_engine, person_a.user_id, status=status, age_minutes=age)

    started = start_review(api, person_a, dead)

    assert started.status_code == 202
    row = game_row(admin_engine, dead)
    assert row["analysis_status"] == "queued"
    assert datetime.now(UTC) - row["analysis_started_at"] < timedelta(minutes=1)
    assert len(queued_for(redis_client, person_a)) == 1


def test_the_thirty_first_review_of_the_day_is_a_429_and_changes_nothing(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    first = add_game(admin_engine, person_a.user_id, number=1)
    second = add_game(admin_engine, person_a.user_id, number=2)
    key = day_key(person_a.user_id, datetime.now(UTC))
    redis_client.set(key, 29, ex=3600)

    allowed = start_review(api, person_a, first)
    refused = start_review(api, person_a, second)

    assert allowed.status_code == 202
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "daily_review_limit_reached"
    assert 0 < int(refused.headers["retry-after"]) <= 3600
    assert game_row(admin_engine, second)["analysis_status"] == "none"
    assert len(queued_for(redis_client, person_a)) == 1


def test_a_refused_start_does_not_use_up_a_review(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    start_review(api, person_a, game_id)
    key = day_key(person_a.user_id, datetime.now(UTC))

    start_review(api, person_a, game_id)
    start_review(api, person_a, "00000000-0000-4000-8000-000000000000")

    assert redis_client.get(key) == b"1"


def test_the_review_limit_is_for_the_user_not_for_everyone(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> None:
    redis_client.set(day_key(person_a.user_id, datetime.now(UTC)), 30, ex=3600)
    mine = add_game(admin_engine, person_a.user_id)
    theirs = add_game(admin_engine, person_b.user_id)

    assert start_review(api, person_a, mine).status_code == 429
    assert start_review(api, person_b, theirs).status_code == 202


def test_user_b_cannot_see_or_start_anything_of_user_as(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> None:
    secret = reviewed(admin_engine, person_a, 1)
    idle = add_game(admin_engine, person_a.user_id, number=2)
    cursor = f"2099-01-01T00:00:00.000000Z_{idle}"
    assert list_games(api, person_a).json()["data"]

    assert call(api, "GET", f"/games/{secret}", person_b.token).status_code == 404
    assert list_games(api, person_b).json()["data"] == []
    assert list_games(api, person_b, f"?cursor={cursor}").json()["data"] == []
    refused = start_review(api, person_b, idle)
    assert refused.status_code == 404
    assert refused.json()["error"]["code"] == "not_found"
    assert game_row(admin_engine, idle)["analysis_status"] == "none"
    assert queued_for(redis_client, person_b) == []
    assert queued_for(redis_client, person_a) == []
    assert redis_client.get(day_key(person_b.user_id, datetime.now(UTC))) is None
    assert read_game(api, person_a, secret)["id"] == secret


def test_a_stranger_or_unknown_game_looks_the_same(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    mine = add_game(admin_engine, person_a.user_id)

    other = call(api, "GET", f"/games/{mine}", person_b.token)
    unknown = call(
        api, "GET", "/games/00000000-0000-4000-8000-000000000000", person_b.token
    )

    assert (other.status_code, other.json()["error"]["code"]) == (
        unknown.status_code,
        unknown.json()["error"]["code"],
    )
    assert other.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_the_list_pages_newest_first_without_gaps_or_repeats_even_for_equal_times(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    same = datetime(2026, 6, 10, tzinfo=UTC)
    ids = [
        add_game(admin_engine, person_a.user_id, number=n, played_at=when)
        for n, when in enumerate(
            [same + timedelta(hours=h) for h in (0, 1, 2, 2, 2, 3, 4, 5)]
        )
    ]
    games = table("games")
    with admin_engine.connect() as connection:
        expected = [
            str(found)
            for found in connection.execute(
                select(games.c.id)
                .where(games.c.user_id == person_a.user_id)
                .order_by(games.c.played_at.desc(), games.c.id.desc())
            ).scalars()
        ]
    assert set(expected) == {str(i) for i in ids}

    seen: list[str] = []
    cursor = ""
    pages = 0
    while True:
        response = list_games(api, person_a, f"?limit=3{cursor}")
        assert response.status_code == 200
        body = response.json()
        seen += [g["id"] for g in body["data"]]
        pages += 1
        if body["meta"]["next_cursor"] is None:
            break
        cursor = f"&cursor={body['meta']['next_cursor']}"

    assert seen == expected
    assert pages == 3
    assert body["meta"]["limit"] == 3


def test_games_added_between_pages_never_repeat_or_skip_an_older_game(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    base = datetime(2026, 6, 10, tzinfo=UTC)
    original = [
        str(
            add_game(
                admin_engine,
                person_a.user_id,
                number=n,
                played_at=base + timedelta(hours=n),
            )
        )
        for n in range(6)
    ]
    first = list_games(api, person_a, "?limit=2").json()
    assert [g["id"] for g in first["data"]] == [original[5], original[4]]

    newer = str(
        add_game(
            admin_engine,
            person_a.user_id,
            number=10,
            played_at=base + timedelta(days=9),
        )
    )
    between = str(
        add_game(
            admin_engine,
            person_a.user_id,
            number=11,
            played_at=base + timedelta(hours=1, minutes=30),
        )
    )
    rest = list_games(
        api, person_a, f"?limit=50&cursor={first['meta']['next_cursor']}"
    ).json()["data"]

    assert [g["id"] for g in rest] == [
        original[3],
        original[2],
        between,
        original[1],
        original[0],
    ]
    assert newer not in [g["id"] for g in rest]


def test_a_page_marker_still_works_when_its_game_has_been_deleted(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    base = datetime(2026, 6, 10, tzinfo=UTC)
    ids = [
        str(
            add_game(
                admin_engine,
                person_a.user_id,
                number=n,
                played_at=base + timedelta(hours=n),
            )
        )
        for n in range(5)
    ]
    first = list_games(api, person_a, "?limit=2").json()
    games = table("games")
    with admin_engine.begin() as connection:
        connection.execute(delete(games).where(games.c.id == ids[3]))

    rest = list_games(api, person_a, f"?cursor={first['meta']['next_cursor']}").json()[
        "data"
    ]

    assert [g["id"] for g in rest] == [ids[2], ids[1], ids[0]]


@pytest.mark.parametrize(
    "query",
    [
        "?cursor=x",
        "?cursor=2026-06-10T00:00:00.000000Z_not-a-uuid",
        "?cursor=2026-13-10T00:00:00.000000Z_00000000-0000-4000-8000-000000000000",
        "?cursor=%27%3B%20drop%20table%20games%3B--",
        "?limit=0",
        "?limit=51",
        "?limit=x",
    ],
)
def test_a_bad_cursor_or_limit_is_a_422_and_never_reaches_the_database(
    api: ApiProcess, person_a: Person, query: str
) -> None:
    response = list_games(api, person_a, query)

    assert response.status_code == 422
    assert "drop table" not in response.text


def test_the_list_gives_the_fifty_game_maximum_in_one_request(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    for n in range(55):
        add_game(admin_engine, person_a.user_id, number=n)

    body = list_games(api, person_a, "?limit=50").json()

    assert len(body["data"]) == 50
    assert body["meta"]["next_cursor"] is not None


def test_changing_a_goal_changes_what_an_old_review_flags(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)

    def severities() -> list[str]:
        return [f["severity"] for f in read_game(api, person_a, game_id)["flagged"]]

    def counts() -> dict[str, int]:
        [listed] = list_games(api, person_a).json()["data"]
        counted: dict[str, int] = listed["counts"]
        return counted

    assert read_game(api, person_a, game_id)["goal"] is None
    assert severities() == ["mistake"]
    for goal, expected in ((800, []), (1700, ["mistake"]), (900, [])):
        body = {"current_rating": goal - 100, "goal_rating": goal}
        put = call(api, "PUT", "/goals/chesscom/rapid", person_a.token, json=body)
        assert put.status_code == 200
        assert severities() == expected
        assert sum(counts().values()) == len(expected)
    call(api, "DELETE", "/goals/chesscom/rapid", person_a.token)
    assert read_game(api, person_a, game_id)["goal"] is None
    assert severities() == ["mistake"]


def test_a_goal_for_another_time_class_or_site_does_not_apply(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    for path in ("/goals/chesscom/blitz", "/goals/lichess/rapid"):
        body = {"current_rating": 700, "goal_rating": 800}
        call(api, "PUT", path, person_a.token, json=body)

    shown = read_game(api, person_a, game_id)

    assert shown["goal"] is None
    assert [f["severity"] for f in shown["flagged"]] == ["mistake"]


def test_the_detail_of_a_reviewed_game_matches_its_saved_evaluations(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(admin_engine, person_a.user_id, game_id, FOOLS_EVALS)

    shown = read_game(api, person_a, game_id)

    assert shown["moves"] == ["f2f3", "e7e5", "g2g4", "d8h4"]
    assert len(shown["win_chances"]) == 5
    assert all(0 <= chance <= 100 for chance in shown["win_chances"])
    [flagged] = shown["flagged"]
    assert (flagged["half_move"], flagged["move"], flagged["best_move"]) == (
        3,
        "g2g4",
        "b1c3",
    )
    assert flagged["explanation"] == (
        "This move lets your opponent give checkmate next move. Better was Nc3."
    )
    assert "evals" not in shown
    assert shown["counts"] == {"inaccuracy": 0, "mistake": 0, "blunder": 1}


def test_unlinking_an_account_deletes_its_games_and_reviews(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)

    removed = call(api, "DELETE", "/chess-accounts/chesscom", person_a.token)

    assert removed.status_code == 200
    assert call(api, "GET", f"/games/{game_id}", person_a.token).status_code == 404
    assert count(admin_engine, "analyses", person_a.user_id) == 0
    assert count(admin_engine, "games", person_a.user_id) == 0


def set_goal(api: ApiProcess, person: Person, goal: int) -> None:
    body = {"current_rating": goal - 100, "goal_rating": goal}
    put = call(api, "PUT", "/goals/chesscom/rapid", person.token, json=body)
    assert put.status_code == 200


def test_the_detail_gives_the_line_of_the_goals_group_and_follows_the_goal(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(admin_engine, person_a.user_id, game_id, FOOLS_EVALS, human_moves=LINES)

    def line() -> tuple[object, object]:
        shown = read_game(api, person_a, game_id)
        assert shown["review_outdated"] is False
        [blunder] = [f for f in shown["flagged"] if f["half_move"] == 3]
        return blunder["human_moves"], shown["human_rating"]

    assert line() == (None, None)
    set_goal(api, person_a, 1700)
    assert line() == (
        [
            {"san": "e4", "uci": "e2e4", "pct": 48},
            {"san": "d4", "uci": "d2d4", "pct": 20},
        ],
        1700,
    )
    set_goal(api, person_a, 1000)
    moves, rating = line()
    assert moves[0]["pct"] == 44  # type: ignore[index]
    assert rating == 1000
    call(api, "DELETE", "/goals/chesscom/rapid", person_a.token)
    assert line() == (None, None)


def test_a_review_from_phase_one_is_outdated_and_can_be_started_again(
    api: ApiProcess, admin_engine: Engine, redis_client: Redis, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(admin_engine, person_a.user_id, game_id, FOOLS_EVALS, human_moves=None)
    set_goal(api, person_a, 1700)

    shown = read_game(api, person_a, game_id)
    started = start_review(api, person_a, game_id)

    assert shown["review_outdated"] is True
    assert shown["flagged"][0]["human_moves"] is None
    assert shown["human_rating"] is None
    assert started.status_code == 202
    assert len(queued_for(redis_client, person_a)) == 1
    assert read_game(api, person_a, game_id)["review_outdated"] is True


def test_a_review_with_an_empty_list_of_lines_is_current_and_not_started_again(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(admin_engine, person_a.user_id, game_id, FOOLS_EVALS, human_moves=[])
    set_goal(api, person_a, 1700)

    shown = read_game(api, person_a, game_id)
    refused = start_review(api, person_a, game_id)

    assert shown["review_outdated"] is False
    assert shown["flagged"][0]["human_moves"] is None
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "already_reviewed"


def test_user_b_cannot_read_the_lines_of_user_a_in_the_game_or_the_export(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(admin_engine, person_a.user_id, game_id, FOOLS_EVALS, human_moves=LINES)

    assert call(api, "GET", f"/games/{game_id}", person_b.token).status_code == 404
    mine = call(api, "GET", "/account/export", person_a.token).json()["data"]
    theirs = call(api, "GET", "/account/export", person_b.token).json()["data"]

    assert [a["human_moves"] for a in mine["analyses"]] == [LINES]
    assert theirs["analyses"] == []


@pytest.mark.parametrize(
    "stale",
    [{"engine": "Stockfish 18"}, {"node_limit": 100_000}],
    ids=["engine", "nodes"],
)
def test_a_review_by_another_engine_or_node_limit_is_outdated_even_with_its_lines(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    stale: dict[str, object],
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(
        admin_engine,
        person_a.user_id,
        game_id,
        FOOLS_EVALS,
        human_moves=LINES,
        **stale,  # type: ignore[arg-type]
    )
    set_goal(api, person_a, 1700)

    shown = read_game(api, person_a, game_id)
    started = start_review(api, person_a, game_id)

    assert shown["review_outdated"] is True
    assert started.status_code == 202
    assert len(queued_for(redis_client, person_a)) == 1


def test_a_review_by_this_engine_and_node_limit_with_its_lines_is_not_outdated(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    add_review(admin_engine, person_a.user_id, game_id, FOOLS_EVALS, human_moves=LINES)

    assert read_game(api, person_a, game_id)["review_outdated"] is False
