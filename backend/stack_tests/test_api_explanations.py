"""A real API, the real database and a scripted provider that the API process is given
by `/test/explainer`. Nothing in `app/` holds that provider, and a fresh API process
has none, as in production.
"""

import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from redis import Redis
from sqlalchemy import Engine, delete, func, insert, select, text

from app.limits import (
    LLM_EXPLANATIONS_PER_DAY,
    LLM_GLOBAL_PER_DAY,
    LLM_GLOBAL_PER_MINUTE,
    LLM_PROVIDER_CALLS,
)
from stack_tests.api import ApiProcess
from stack_tests.data import table
from stack_tests.people import Person, call, wipe
from stack_tests.review_helpers import FOOLS_EVALS, add_game, add_review, read_game
from stack_tests.sync_helpers import forget_reviews

pytestmark = pytest.mark.usefixtures("clean_limits")
GOOD = "g4 let your opponent play Qh4, which is checkmate. Better was Nc3."
OTHER = "After g4 your chance of winning fell from 44% to 2%. Better was Nc3."
TEMPLATE = "This move lets your opponent give checkmate next move. Better was Nc3."
FLAGGED = 3
LINES = [
    {"ply": FLAGGED, "buckets": [[["e2e4", 40 + n], ["d2d4", 20]] for n in range(11)]}
]
WAIT_SECONDS = 20.0
POLL_SECONDS = 0.3
IN_TRANSACTION = text(
    "select count(*) from pg_stat_activity "
    "where usename = 'app_api' and state like 'idle in transaction%'"
)


@pytest.fixture(autouse=True)
def clean(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> Iterator[None]:
    def clean_up() -> None:
        call(api, "DELETE", "/test/explainer")
        forget_reviews(redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    yield
    clean_up()


def attach(api: ApiProcess, *answers: Any, hold: bool = False) -> None:
    attached = call(
        api, "POST", "/test/explainer", json={"answers": list(answers), "hold": hold}
    )
    assert attached.status_code == 200


def state(api: ApiProcess) -> dict[str, int]:
    found: dict[str, int] = call(api, "GET", "/test/explainer").json()["data"]
    return found


def reviewed(
    admin_engine: Engine,
    person: Person,
    number: int = 0,
    lines: list[Any] | None = None,
) -> str:
    game_id = add_game(admin_engine, person.user_id, number=number)
    add_review(
        admin_engine, person.user_id, game_id, FOOLS_EVALS, human_moves=lines or ()
    )
    return str(game_id)


def set_goal(admin_engine: Engine, user_id: UUID, goal_rating: int) -> None:
    goals = table("rating_goals")
    with admin_engine.begin() as connection:
        connection.execute(delete(goals).where(goals.c.user_id == user_id))
        connection.execute(
            insert(goals).values(
                user_id=user_id,
                site="chesscom",
                time_class="rapid",
                current_rating=goal_rating - 100,
                goal_rating=goal_rating,
            )
        )


def ask(api: ApiProcess, person: Person, game_id: str, half_move: Any = FLAGGED) -> Any:
    return call(
        api,
        "POST",
        f"/games/{game_id}/explanations",
        person.token,
        json={"half_move": half_move},
    )


def rows(admin_engine: Engine, user_id: UUID) -> list[Any]:
    explanations = table("explanations")
    with admin_engine.connect() as connection:
        return list(
            connection.execute(
                select(explanations).where(explanations.c.user_id == user_id)
            ).mappings()
        )


def wait_until(check: Any) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while not check():
        assert time.monotonic() < deadline, "The condition was never met"
        time.sleep(POLL_SECONDS)


def test_with_no_provider_the_game_says_so_and_the_answer_is_the_template(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)

    response = ask(api, person_a, game_id)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "half_move": FLAGGED,
        "text": TEMPLATE,
        "source": "template",
        "reason": "no_provider",
    }
    shown = read_game(api, person_a, game_id)
    assert shown["llm_available"] is False
    assert [m["llm_explanation"] for m in shown["flagged"]] == [None]
    assert rows(admin_engine, person_a.user_id) == []


def test_an_answer_is_stored_once_shown_on_the_game_and_not_asked_for_again(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, GOOD, OTHER)

    first = ask(api, person_a, game_id)
    again = ask(api, person_a, game_id)

    assert (
        first.json()["data"]
        == again.json()["data"]
        == {
            "half_move": FLAGGED,
            "text": GOOD,
            "source": "llm",
            "reason": None,
        }
    )
    assert state(api)["calls"] == 1
    [stored] = rows(admin_engine, person_a.user_id)
    assert (stored["game_id"], stored["half_move"], stored["text"]) == (
        UUID(game_id),
        FLAGGED,
        GOOD,
    )
    assert (stored["provider"], stored["model"], stored["prompt_version"]) == (
        "stack",
        "stack-1",
        1,
    )
    assert len(stored["facts_sha256"]) == 64
    shown = read_game(api, person_a, game_id)
    assert shown["llm_available"] is True
    assert [m["llm_explanation"] for m in shown["flagged"]] == [GOOD]


def test_a_changed_goal_changes_the_facts_so_the_move_is_asked_for_again_and_replaced(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a, lines=LINES)
    set_goal(admin_engine, person_a.user_id, 1100)
    attach(api, GOOD, OTHER)
    ask(api, person_a, game_id)
    [before] = rows(admin_engine, person_a.user_id)

    set_goal(admin_engine, person_a.user_id, 1900)
    shown = ask(api, person_a, game_id)

    assert shown.json()["data"]["text"] == OTHER
    assert state(api)["calls"] == 2
    [after] = rows(admin_engine, person_a.user_id)
    assert (after["text"], after["half_move"]) == (OTHER, FLAGGED)
    assert after["facts_sha256"] != before["facts_sha256"]
    flagged = read_game(api, person_a, game_id)["flagged"]
    assert {m["half_move"]: m["llm_explanation"] for m in flagged} == {
        1: None,
        FLAGGED: OTHER,
    }


def test_user_b_cannot_ask_for_read_or_replace_an_explanation_of_user_a_game(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, GOOD, OTHER)
    ask(api, person_a, game_id)
    [mine] = rows(admin_engine, person_a.user_id)

    asked = ask(api, person_b, game_id)
    read = call(api, "GET", f"/games/{game_id}", person_b.token)

    assert (asked.status_code, read.status_code) == (404, 404)
    assert asked.json()["error"]["code"] == "not_found"
    assert GOOD not in asked.text + read.text
    assert state(api)["calls"] == 1
    assert rows(admin_engine, person_b.user_id) == []
    assert rows(admin_engine, person_a.user_id) == [mine]


def test_each_user_has_their_own_row_for_the_same_move_of_their_own_game(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    mine, theirs = reviewed(admin_engine, person_a), reviewed(admin_engine, person_b)
    attach(api, GOOD, OTHER)

    ask(api, person_a, mine)
    ask(api, person_b, theirs)

    [a_row] = rows(admin_engine, person_a.user_id)
    [b_row] = rows(admin_engine, person_b.user_id)
    assert (a_row["text"], b_row["text"]) == (GOOD, OTHER)
    assert a_row["game_id"] != b_row["game_id"]


def test_a_game_with_no_review_or_that_is_gone_is_not_found(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    unreviewed = str(add_game(admin_engine, person_a.user_id))
    attach(api, GOOD)

    refusals = [
        ask(api, person_a, unreviewed),
        ask(api, person_a, "00000000-0000-4000-8000-000000000000"),
    ]

    assert [r.status_code for r in refusals] == [404, 404]
    assert state(api)["calls"] == 0


@pytest.mark.parametrize("half_move", [1, 2, 4, 5])
def test_a_move_that_is_not_flagged_at_the_current_goal_is_refused(
    api: ApiProcess, admin_engine: Engine, person_a: Person, half_move: int
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, GOOD)

    response = ask(api, person_a, game_id, half_move)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_flagged"
    assert state(api)["calls"] == 0


@pytest.mark.parametrize("half_move", [0, 601, "3", 3.5, None])
def test_a_half_move_that_is_not_an_integer_from_1_to_600_is_refused(
    api: ApiProcess, admin_engine: Engine, person_a: Person, half_move: Any
) -> None:
    game_id = reviewed(admin_engine, person_a)

    response = ask(api, person_a, game_id, half_move)

    assert response.status_code == 422


def test_a_request_without_a_token_is_refused(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)

    response = call(
        api, "POST", f"/games/{game_id}/explanations", json={"half_move": FLAGGED}
    )

    assert response.status_code == 401


def test_the_daily_limit_counts_attempts_and_answers_429_with_nothing_called(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, GOOD)
    key = f"rl:user:{person_a.user_id}:explanations:{datetime.now(UTC):%Y-%m-%d}"
    redis_client.set(key, LLM_EXPLANATIONS_PER_DAY, ex=300)

    response = ask(api, person_a, game_id)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "daily_explanation_limit_reached"
    assert int(response.headers["retry-after"]) > 0
    assert state(api)["calls"] == 0
    assert rows(admin_engine, person_a.user_id) == []


@pytest.mark.parametrize(
    ("key", "limit"),
    [
        (f"rl:llm:day:{datetime.now(UTC):%Y-%m-%d}", LLM_GLOBAL_PER_DAY),
        ("rl:llm:minute", LLM_GLOBAL_PER_MINUTE),
    ],
)
def test_over_a_global_limit_the_template_is_shown_and_nothing_is_called(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    key: str,
    limit: int,
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, GOOD)
    redis_client.set(key, limit, ex=300)

    response = ask(api, person_a, game_id)

    assert response.status_code == 200
    assert response.json()["data"]["reason"] == "rate_limited"
    assert response.json()["data"]["text"] == TEMPLATE
    assert state(api)["calls"] == 0


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ({"error": "timeout"}, "timeout"),
        ({"error": "rate_limited"}, "rate_limited"),
        ({"error": "unavailable"}, "unavailable"),
        ("g4 forks your pieces.", "check_word"),
        ("<b>g4</b> was bad.", "check_characters"),
    ],
)
def test_a_provider_that_fails_or_an_answer_that_fails_the_check_gives_the_template(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    answer: Any,
    reason: str,
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, answer)

    response = ask(api, person_a, game_id)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "half_move": FLAGGED,
        "text": TEMPLATE,
        "source": "template",
        "reason": reason,
    }
    assert rows(admin_engine, person_a.user_id) == []


def test_no_transaction_is_open_while_the_provider_is_called(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, GOOD, hold=True)

    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(ask, api, person_a, game_id)
        wait_until(lambda: state(api)["waiting"] == 1)
        with admin_engine.connect() as connection:
            open_now = connection.execute(IN_TRANSACTION).scalar_one()
            states = (
                connection.execute(
                    text(
                        "select distinct state from pg_stat_activity "
                        "where usename = 'app_api'"
                    )
                )
                .scalars()
                .all()
            )
        call(api, "POST", "/test/explainer/release")
        response = pending.result(timeout=WAIT_SECONDS)

    assert open_now == 0
    assert "active" not in states
    assert response.json()["data"]["source"] == "llm"
    assert len(rows(admin_engine, person_a.user_id)) == 1


def test_at_most_four_provider_calls_run_at_once_and_a_fifth_gets_the_template(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, *[GOOD] * LLM_PROVIDER_CALLS, hold=True)

    with ThreadPoolExecutor(LLM_PROVIDER_CALLS) as pool:
        held = [
            pool.submit(ask, api, person_a, game_id) for _ in range(LLM_PROVIDER_CALLS)
        ]
        wait_until(lambda: state(api)["waiting"] == LLM_PROVIDER_CALLS)

        fifth = ask(api, person_a, game_id)
        waiting_after = state(api)["waiting"]
        call(api, "POST", "/test/explainer/release")
        answers = [future.result(timeout=WAIT_SECONDS) for future in held]

    assert fifth.status_code == 200
    assert fifth.json()["data"]["source"] == "template"
    assert fifth.json()["data"]["reason"] == "busy"
    assert waiting_after == LLM_PROVIDER_CALLS
    assert state(api)["calls"] == LLM_PROVIDER_CALLS
    assert [a.json()["data"]["source"] for a in answers] == ["llm"] * 4


def test_the_database_holds_one_row_per_flagged_move_after_a_race(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = reviewed(admin_engine, person_a)
    attach(api, *[GOOD] * 3, hold=True)

    with ThreadPoolExecutor(3) as pool:
        racers = [pool.submit(ask, api, person_a, game_id) for _ in range(3)]
        wait_until(lambda: state(api)["waiting"] == 3)
        call(api, "POST", "/test/explainer/release")
        answers = [racer.result(timeout=WAIT_SECONDS) for racer in racers]

    assert [a.status_code for a in answers] == [200, 200, 200]
    explanations = table("explanations")
    with admin_engine.connect() as connection:
        found = connection.execute(
            select(func.count())
            .select_from(explanations)
            .where(explanations.c.user_id == person_a.user_id)
        ).scalar_one()
    assert found == 1
