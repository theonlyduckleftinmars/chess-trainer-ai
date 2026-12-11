"""A real API and the real database: puzzles from the newest reviewed games, the
schedule of the tries, and no puzzle, row or answer of anybody else's.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from redis import Redis
from sqlalchemy import Engine, insert, select, update
from sqlalchemy.exc import DBAPIError

from app.db import Database
from app.envelope import ApiError
from app.puzzles import record_try
from stack_tests.api import ApiProcess
from stack_tests.data import (
    FOREIGN_KEY_VIOLATION,
    INSUFFICIENT_PRIVILEGE,
    pg_error,
    table,
)
from stack_tests.people import Person, call, wipe
from stack_tests.review_helpers import FOOLS_EVALS, add_game, add_review
from stack_tests.sync_helpers import forget_reviews

pytestmark = pytest.mark.usefixtures("clean_limits")

FLAGGED = 3
BEST = "b1c3"
PLAYED = "g2g4"
ELSEWHERE = "a2a3"
CANARY = "canary-8e2a6"
DAY = 86400
SCHEDULE = {
    ("clean", None): (1, 3),
    ("clean", 0): (1, 3),
    ("clean", 1): (2, 7),
    ("clean", 2): (3, 14),
    ("clean", 3): (4, 30),
    ("clean", 4): (4, 30),
    ("helped", None): (0, 1),
    ("helped", 0): (0, 1),
    ("helped", 1): (1, 3),
    ("helped", 2): (2, 7),
    ("helped", 3): (3, 14),
    ("helped", 4): (4, 30),
    ("missed", None): (0, 1),
    ("missed", 0): (0, 1),
    ("missed", 1): (0, 1),
    ("missed", 2): (0, 1),
    ("missed", 3): (0, 1),
    ("missed", 4): (0, 1),
}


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


def reviewed(admin_engine: Engine, person: Person, number: int = 0) -> UUID:
    game_id = add_game(admin_engine, person.user_id, number=number)
    add_review(admin_engine, person.user_id, game_id, FOOLS_EVALS)
    return game_id


def batch(api: ApiProcess, person: Person, query: str = "") -> dict[str, Any]:
    response = call(api, "GET", f"/puzzles{query}", person.token)
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def attempt(
    api: ApiProcess,
    person: Person,
    game_id: UUID | str,
    move: str | None = BEST,
    wrong_tries: int = 0,
    hints: int = 0,
    half_move: int = FLAGGED,
) -> Any:
    body = {
        "game_id": str(game_id),
        "half_move": half_move,
        "move": move,
        "wrong_tries": wrong_tries,
        "hints": hints,
    }
    return call(api, "POST", "/puzzles/attempts", person.token, json=body)


def tried(
    admin_engine: Engine, game_id: UUID | str, half_move: int = FLAGGED
) -> dict[str, Any] | None:
    progress = table("puzzle_progress")
    with admin_engine.connect() as connection:
        found = (
            connection.execute(
                select(progress).where(
                    progress.c.game_id == game_id, progress.c.half_move == half_move
                )
            )
            .mappings()
            .one_or_none()
        )
    return None if found is None else dict(found)


def seed_try(
    admin_engine: Engine,
    person: Person,
    game_id: UUID | str,
    step: int,
    due_in: timedelta,
) -> dict[str, Any]:
    values = {
        "game_id": game_id,
        "half_move": FLAGGED,
        "user_id": person.user_id,
        "step": step,
        "due_at": datetime.now(UTC) + due_in,
        "last_result": "clean",
        "updated_at": datetime.now(UTC) - timedelta(days=2),
    }
    with admin_engine.begin() as connection:
        connection.execute(insert(table("puzzle_progress")).values(**values))
    return values


def make_due(admin_engine: Engine, game_id: UUID | str) -> None:
    progress = table("puzzle_progress")
    with admin_engine.begin() as connection:
        connection.execute(
            update(progress)
            .where(progress.c.game_id == game_id)
            .values(due_at=datetime.now(UTC) - timedelta(hours=1))
        )


def just_now(row: dict[str, Any]) -> bool:
    return bool(datetime.now(UTC) - row["updated_at"] < timedelta(minutes=5))


def days_until(row: dict[str, Any]) -> float:
    seconds: float = (row["due_at"] - datetime.now(UTC)).total_seconds()
    return seconds / DAY


def fresh_budget(redis_client: Redis) -> None:
    for key in redis_client.scan_iter("rl:*"):
        redis_client.delete(key)


def test_a_reviewed_game_gives_a_puzzle_and_the_try_runs_through_its_schedule(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)

    first = batch(api, person_a)

    assert (first["due"], first["new"], first["games"]) == (0, 1, 1)
    assert first["next_due_at"] is None
    [puzzle] = first["puzzles"]
    assert puzzle["game_id"] == str(game_id)
    assert (puzzle["half_move"], puzzle["severity"]) == (FLAGGED, "blunder")
    assert (
        puzzle["fen"] == "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2"
    )
    assert (puzzle["previous_move"], puzzle["previous_san"]) == ("e7e5", "e5")
    assert (puzzle["hint_square"], puzzle["hint_piece"]) == ("b1", "knight")
    assert puzzle["repeat"] is False
    assert tried(admin_engine, game_id) is None

    solved = attempt(api, person_a, game_id)

    assert solved.status_code == 200, solved.text
    assert solved.json()["data"]["result"] == "solved"
    assert solved.json()["data"]["answer"]["best_san"] == "Nc3"
    row = tried(admin_engine, game_id)
    assert row is not None
    assert (row["step"], row["last_result"]) == (1, "clean")
    assert days_until(row) == pytest.approx(3, abs=0.01)
    waiting = batch(api, person_a)
    assert (waiting["puzzles"], waiting["due"], waiting["new"]) == ([], 0, 0)
    assert waiting["next_due_at"] is not None
    make_due(admin_engine, game_id)
    again = batch(api, person_a)
    assert [p["repeat"] for p in again["puzzles"]] == [True]
    assert (again["due"], again["new"], again["next_due_at"]) == (1, 0, None)
    assert attempt(api, person_a, game_id).json()["data"]["result"] == "solved"
    row = tried(admin_engine, game_id)
    assert row is not None
    assert (row["step"], row["last_result"]) == (2, "clean")
    assert days_until(row) == pytest.approx(7, abs=0.01)


@pytest.mark.parametrize(("outcome", "step"), list(SCHEDULE))
def test_every_result_at_every_step_moves_the_schedule_as_designed(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    outcome: str,
    step: int | None,
) -> None:
    game_id = reviewed(admin_engine, person_a)
    seeded = None
    if step is not None:
        seeded = seed_try(admin_engine, person_a, game_id, step, timedelta(hours=-1))
    move, wrong, hints = {
        "clean": (BEST, 0, 0),
        "helped": (BEST, 1, 1),
        "missed": (None, 0, 0),
    }[outcome]

    response = attempt(api, person_a, game_id, move, wrong, hints)

    assert response.status_code == 200, response.text
    wanted_step, wanted_days = SCHEDULE[(outcome, step)]
    row = tried(admin_engine, game_id)
    assert row is not None
    assert (row["step"], row["last_result"]) == (wanted_step, outcome)
    assert days_until(row) == pytest.approx(wanted_days, abs=0.01)
    assert just_now(row)
    if seeded is not None:
        assert row["due_at"] > seeded["due_at"]
        assert row["updated_at"] > seeded["updated_at"]


def test_a_finished_try_on_a_puzzle_that_is_not_due_changes_nothing_but_still_answers(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    assert attempt(api, person_a, game_id).status_code == 200
    before = tried(admin_engine, game_id)
    assert before is not None
    assert before["step"] == 1

    for move, wrong in ((BEST, 0), (BEST, 2), (None, 0)):
        again = attempt(api, person_a, game_id, move, wrong)

        assert again.status_code == 200
        assert again.json()["data"]["answer"]["best_san"] == "Nc3"
        assert tried(admin_engine, game_id) == before
    waiting = reviewed(admin_engine, person_a, 1)
    seeded = seed_try(admin_engine, person_a, waiting, 2, timedelta(days=5))
    for move in (BEST, None):
        assert attempt(api, person_a, waiting, move).status_code == 200
        row = tried(admin_engine, waiting)
        assert row is not None
        assert {k: row[k] for k in seeded} == seeded


def test_a_second_tab_posting_a_due_puzzle_cannot_move_the_step_twice(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    seed_try(admin_engine, person_a, game_id, 1, timedelta(hours=-1))

    first = attempt(api, person_a, game_id)
    second = attempt(api, person_a, game_id)

    assert first.status_code == second.status_code == 200
    row = tried(admin_engine, game_id)
    assert row is not None
    assert row["step"] == 2


def test_the_game_s_move_and_a_move_nobody_checked_end_nothing_and_write_nothing(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)

    played = attempt(api, person_a, game_id, PLAYED, wrong_tries=1).json()["data"]
    elsewhere = attempt(api, person_a, game_id, ELSEWHERE).json()["data"]

    assert played["result"] == "game_move"
    assert played["reply"] == "Qh4#"
    assert played["answer"] is None
    assert (played["chance_before"], played["chance_after"]) == (43.8, 2.5)
    assert elsewhere["result"] == "not_checked"
    assert elsewhere["reason"] == "no_engine"
    assert elsewhere["chance_after"] is None
    assert elsewhere["answer"] is None
    assert tried(admin_engine, game_id) is None


def test_the_pool_is_the_one_weak_spots_reads_and_its_counts_agree_with_it(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    ids = {str(reviewed(admin_engine, person_a, number)) for number in range(4)}
    add_game(admin_engine, person_a.user_id, number=9)

    puzzles = batch(api, person_a)
    spots = call(api, "GET", "/weaknesses", person_a.token).json()["data"]

    flagged = sum(sum(row["flagged"].values()) for row in spots["phases"])
    assert (puzzles["new"], puzzles["games"]) == (flagged, spots["games"]) == (4, 4)
    assert {p["game_id"] for p in puzzles["puzzles"]} == ids
    assert {e["game_id"] for t in spots["types"] for e in t["examples"]} < ids


def test_the_type_and_phase_filters_narrow_the_batch(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    reviewed(admin_engine, person_a)

    assert batch(api, person_a, "?type=allowed_mate&phase=opening")["new"] == 1
    assert batch(api, person_a, "?type=other")["new"] == 0
    assert batch(api, person_a, "?phase=endgame")["puzzles"] == []


def test_user_b_gets_no_puzzle_from_user_a_and_cannot_try_user_a_s_game(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    mine = reviewed(admin_engine, person_a)
    seed_try(admin_engine, person_a, mine, 3, timedelta(hours=-1))
    before = tried(admin_engine, mine)

    empty = batch(api, person_b)
    assert (empty["puzzles"], empty["due"], empty["new"], empty["games"]) == (
        [],
        0,
        0,
        0,
    )
    for move in (BEST, None, PLAYED, ELSEWHERE):
        refused = attempt(api, person_b, mine, move)
        assert refused.status_code == 404, refused.text
        assert str(mine) not in refused.text
    assert tried(admin_engine, mine) == before
    theirs = reviewed(admin_engine, person_b, 7)
    found = batch(api, person_b)
    assert [p["game_id"] for p in found["puzzles"]] == [str(theirs)]
    assert str(mine) not in str(found)
    assert [p["game_id"] for p in batch(api, person_a)["puzzles"]] == [str(mine)]
    assert str(theirs) not in str(batch(api, person_a))


def test_user_b_posting_onto_a_game_with_a_due_row_is_a_404_and_never_a_500(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
    redis_client: Redis,
) -> None:
    mine = reviewed(admin_engine, person_a)
    seeded = seed_try(admin_engine, person_a, mine, 3, timedelta(hours=-1))

    for move in (BEST, None, PLAYED, ELSEWHERE):
        fresh_budget(redis_client)
        refused = attempt(api, person_b, mine, move, 0, 0)
        assert refused.status_code == 404, refused.text
    row = tried(admin_engine, mine)
    assert row is not None
    assert {k: row[k] for k in seeded} == seeded
    assert "Traceback" not in api.output()
    assert str(mine) not in api.output()


def test_user_b_in_sql_sees_changes_and_inserts_none_of_user_a_s_rows(
    api: ApiProcess,
    admin_engine: Engine,
    database: Database,
    person_a: Person,
    person_b: Person,
) -> None:
    mine = reviewed(admin_engine, person_a)
    seed_try(admin_engine, person_a, mine, 3, timedelta(hours=-1))
    before = tried(admin_engine, mine)
    progress = table("puzzle_progress")

    with database.transaction(person_b.user_id) as session:
        assert session.execute(select(progress)).all() == []
        changed = session.execute(
            update(progress)
            .where(progress.c.game_id == mine)
            .values(step=0)
            .returning(progress.c.step)
        )
        assert changed.all() == []
    with pytest.raises(DBAPIError) as refused_key:
        record_try(database, person_b.user_id, mine, FLAGGED, "missed")
    assert pg_error(refused_key.value)["C"] == INSUFFICIENT_PRIVILEGE
    with pytest.raises(ApiError) as lost:
        record_try(database, person_b.user_id, mine, 7, "missed")
    assert lost.value.status_code == 404
    for owner in (person_b.user_id, person_a.user_id):
        with (
            pytest.raises(DBAPIError) as refused,
            database.transaction(person_b.user_id) as session,
        ):
            session.execute(
                insert(progress).values(
                    game_id=mine,
                    half_move=7,
                    user_id=owner,
                    step=0,
                    due_at=datetime.now(UTC),
                    last_result="missed",
                )
            )
        error = pg_error(refused.value)
        assert error["C"] in (FOREIGN_KEY_VIOLATION, INSUFFICIENT_PRIVILEGE)
    assert tried(admin_engine, mine) == before
    assert tried(admin_engine, mine, 7) is None


def test_a_game_gone_before_the_write_is_a_404_from_the_games_foreign_key(
    admin_engine: Engine, database: Database, person_a: Person
) -> None:
    gone = uuid4()

    with pytest.raises(ApiError) as lost:
        record_try(database, person_a.user_id, gone, FLAGGED, "clean")

    assert lost.value.status_code == 404
    with (
        pytest.raises(DBAPIError) as refused,
        database.transaction(person_a.user_id) as session,
    ):
        session.execute(
            insert(table("puzzle_progress")).values(
                game_id=gone,
                half_move=FLAGGED,
                user_id=person_a.user_id,
                step=0,
                due_at=datetime.now(UTC),
                last_result="missed",
            )
        )
    error = pg_error(refused.value)
    assert error["C"] == FOREIGN_KEY_VIOLATION
    assert error["n"] == "puzzle_progress_game_id_user_id_fkey"


def test_a_user_gone_before_the_write_is_a_404_too_because_the_code_decides(
    database: Database,
) -> None:
    with pytest.raises(ApiError) as lost:
        record_try(database, uuid4(), uuid4(), FLAGGED, "clean")

    assert lost.value.status_code == 404


def test_a_game_with_no_review_and_a_move_that_is_not_flagged_are_refused(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    unreviewed = add_game(admin_engine, person_a.user_id, number=1)
    game_id = reviewed(admin_engine, person_a, 2)

    assert attempt(api, person_a, unreviewed).status_code == 404
    assert attempt(api, person_a, uuid4()).status_code == 404
    for half_move in (1, 2, 4):
        refused = attempt(api, person_a, game_id, half_move=half_move)
        assert refused.status_code == 422
        assert refused.json()["error"]["code"] == "not_flagged"
    illegal = attempt(api, person_a, game_id, "e7e5")
    assert illegal.status_code == 422
    assert illegal.json()["error"]["code"] == "illegal_move"
    assert "e7e5" not in illegal.text
    assert tried(admin_engine, game_id) is None
    assert tried(admin_engine, unreviewed) is None


def test_a_bad_value_is_a_422_that_echoes_nothing_and_no_token_is_a_401(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    for query in ("?type=other_kind", f"?type={CANARY}", f"?phase={CANARY}"):
        refused = call(api, "GET", f"/puzzles{query}", person_a.token)
        assert refused.status_code == 422
        assert CANARY not in refused.text
    for body in (
        {"game_id": str(game_id), "half_move": 3, "move": CANARY},
        {"game_id": str(game_id), "half_move": 3, "move": BEST, "hints": 3},
        {"game_id": CANARY, "half_move": 3, "move": BEST},
        {"game_id": str(game_id), "half_move": 3, "move": BEST, "extra": CANARY},
    ):
        full = {"wrong_tries": 0, "hints": 0, **body}
        refused = call(api, "POST", "/puzzles/attempts", person_a.token, json=full)
        assert refused.status_code == 422, full
        assert CANARY not in refused.text
    assert call(api, "GET", "/puzzles").status_code == 401
    assert call(api, "GET", "/puzzles", "not-a-token").status_code == 401
    assert call(api, "POST", "/puzzles/attempts", json={}).status_code == 401
    assert tried(admin_engine, game_id) is None


def test_puzzles_share_the_summary_s_budget_and_attempts_the_write_budget(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    redis_client: Redis,
) -> None:
    game_id = reviewed(admin_engine, person_a)
    for n in range(10):
        path = "/puzzles" if n % 2 else "/weaknesses"
        assert call(api, "GET", path, person_a.token).status_code == 200

    refused = call(api, "GET", "/puzzles", person_a.token)

    assert refused.status_code == 429
    assert 0 < int(refused.headers["retry-after"]) <= 60
    assert 0 < redis_client.ttl(f"rl:user:{person_a.user_id}:weaknesses") <= 60
    assert redis_client.get(f"rl:user:{person_a.user_id}:puzzles") is None
    fresh_budget(redis_client)
    statuses = [attempt(api, person_a, game_id, PLAYED).status_code for _ in range(11)]
    assert statuses == [200] * 10 + [429]


def test_no_log_line_holds_a_move_a_position_or_an_id(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    batch(api, person_a)
    for move in (BEST, ELSEWHERE, PLAYED, "e7e5", None):
        attempt(api, person_a, game_id, move)
    attempt(api, person_a, uuid4())

    output = api.output()

    assert "puzzles" in output
    for secret in (str(game_id), str(person_a.user_id), "rnbqkbnr", BEST, ELSEWHERE):
        assert secret not in output
