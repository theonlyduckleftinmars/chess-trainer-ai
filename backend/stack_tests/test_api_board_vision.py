"""A real API and the real database: board vision answers are applied by the server's
rules, in one locked transaction, and nobody sees or changes anyone else's progress.
"""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from redis import Redis
from sqlalchemy import Engine, insert, select

from app.board_vision_rules import ITEMS, STAGES, TOTAL_ITEMS
from app.ratelimit import USER_WRITE_LIMIT
from stack_tests.api import ApiProcess
from stack_tests.data import table
from stack_tests.people import Person, call, count, wipe

pytestmark = pytest.mark.usefixtures("clean_limits")

PROGRESS = "/board-vision/progress"
ANSWERS = "/board-vision/answers"
VISION = "board_vision_progress"
CANARY = "canary-4d7e0"
LONG_AGO = datetime(2026, 11, 1, 8, 0, tzinfo=UTC)
COLUMNS = {
    "skill",
    "side",
    "item",
    "state",
    "run",
    "run_days",
    "last_day",
    "due_on",
}


@pytest.fixture(autouse=True)
def clean(admin_engine: Engine, person_a: Person, person_b: Person) -> Iterator[None]:
    wipe(admin_engine, person_a.user_id, person_b.user_id)
    yield
    wipe(admin_engine, person_a.user_id, person_b.user_id)


@pytest.fixture
def day() -> date:
    return datetime.now(UTC).date()


def quick(item: str = "e4", **changes: Any) -> dict[str, Any]:
    return {
        "skill": "find",
        "side": "white",
        "item": item,
        "right": True,
        "ms": 900,
        **changes,
    }


def send(
    api: ApiProcess, person: Person, played_on: date, *answers: dict[str, Any]
) -> Any:
    body = {"answers": list(answers), "played_on": played_on.isoformat()}
    return call(api, "POST", ANSWERS, person.token, json=body)


def progress_of(api: ApiProcess, person: Person) -> dict[str, Any]:
    response = call(api, "GET", PROGRESS, person.token)
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def rows_of(admin_engine: Engine, user_id: UUID) -> dict[tuple[str, str, str], Any]:
    progress = table(VISION)
    with admin_engine.connect() as connection:
        found = connection.execute(
            select(progress).where(progress.c.user_id == user_id)
        ).mappings()
        return {(r["skill"], r["side"], r["item"]): dict(r) for r in found}


def stored_row(day: date, **changes: Any) -> dict[str, Any]:
    yesterday = day - timedelta(days=1)
    return {
        "skill": "find",
        "side": "white",
        "item": "e4",
        "state": "mastered",
        "run": 3,
        "run_days": 3,
        "last_day": yesterday,
        "due_on": yesterday + timedelta(days=21),
        "updated_at": LONG_AGO,
        **changes,
    }


def add_rows(admin_engine: Engine, user_id: UUID, rows: list[dict[str, Any]]) -> None:
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table(VISION)), [{"user_id": user_id, **row} for row in rows]
        )


def everything_mastered(day: date) -> list[dict[str, Any]]:
    return [
        stored_row(day, skill=skill, side=side, item=item)
        for skill, side in STAGES
        for item in ITEMS[skill]
    ]


def test_a_new_user_has_no_progress_and_no_check(
    api: ApiProcess, person_a: Person
) -> None:
    assert progress_of(api, person_a) == {"items": [], "next_check_at": None}


def test_both_routes_refuse_a_request_with_no_token(api: ApiProcess) -> None:
    assert call(api, "GET", PROGRESS).status_code == 401
    assert call(api, "POST", ANSWERS, json={}).status_code == 401


def test_a_batch_is_saved_by_the_servers_rules_and_the_read_gives_it_back(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    response = send(
        api,
        person_a,
        day,
        quick("e4"),
        quick("e4", ms=2999),
        quick("e4", ms=3000),
        quick("d4", right=False),
        quick("a1", ms=3001),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["success"], body["error"]) == (True, None)
    items = {i["item"]: i for i in body["data"]["items"]}
    assert set(items) == {"e4", "d4", "a1"}
    assert set(items["e4"]) == COLUMNS
    assert (items["e4"]["state"], items["e4"]["run"], items["e4"]["run_days"]) == (
        "known",
        3,
        1,
    )
    assert items["e4"]["last_day"] == day.isoformat()
    assert items["e4"]["due_on"] == (day + timedelta(days=1)).isoformat()
    assert (items["d4"]["state"], items["d4"]["run"], items["d4"]["last_day"]) == (
        "learning",
        0,
        None,
    )
    assert (items["a1"]["state"], items["a1"]["run"]) == ("learning", 0)
    assert body["data"]["next_check_at"] is None
    assert progress_of(api, person_a) == body["data"]
    saved = rows_of(admin_engine, person_a.user_id)
    assert set(saved) == {("find", "white", item) for item in ("e4", "d4", "a1")}
    assert all(row["updated_at"] is not None for row in saved.values())


def test_a_user_never_sees_or_changes_another_users_progress(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person, day: date
) -> None:
    send(api, person_a, day, quick("e4"), quick("e4"))
    before = rows_of(admin_engine, person_a.user_id)

    assert progress_of(api, person_b) == {"items": [], "next_check_at": None}
    response = send(api, person_b, day, quick("e4", right=False), quick("d4"))

    assert response.status_code == 200
    assert {i["item"] for i in response.json()["data"]["items"]} == {"e4", "d4"}
    assert rows_of(admin_engine, person_a.user_id) == before
    mine = {i["item"]: i for i in progress_of(api, person_a)["items"]}
    assert (mine["e4"]["run"], set(mine)) == (2, {"e4"})
    assert count(admin_engine, VISION, person_b.user_id) == 2


def test_an_answer_for_a_stage_that_is_not_open_is_a_422_and_nothing_is_written(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    response = send(api, person_a, day, quick("e4"), quick("a1", skill="name"))

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["code"], error["message"]) == (
        "stage_locked",
        "That step is not open yet.",
    )
    assert count(admin_engine, VISION, person_a.user_id) == 0


def test_after_a_stage_one_miss_an_opened_stage_still_saves_and_a_new_one_does_not(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    rows = [stored_row(day, item=item) for item in ITEMS["find"] if item != "e4"]
    rows.append(
        stored_row(day, state="learning", run=0, run_days=0, last_day=None, due_on=day)
    )
    rows.append(
        stored_row(day, skill="name", item="a1", state="learning", run=1, run_days=1)
    )
    add_rows(admin_engine, person_a.user_id, rows)
    before = rows_of(admin_engine, person_a.user_id)

    saved = send(api, person_a, day, quick("b1", skill="name"))
    refused = send(api, person_a, day, quick("a8", side="black"))

    assert saved.status_code == 200, saved.text
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "stage_locked"
    after = rows_of(admin_engine, person_a.user_id)
    assert set(after) - set(before) == {("name", "white", "b1")}
    assert not [key for key in after if key[1] == "black"]


def test_a_stage_opens_in_the_same_batch_that_masters_the_last_item_before_it(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    rows = [stored_row(day, item=item) for item in ITEMS["find"] if item != "h8"]
    rows.append(
        stored_row(day, item="h8", state="known", run=3, run_days=1, due_on=day)
    )
    add_rows(admin_engine, person_a.user_id, rows)

    response = send(api, person_a, day, quick("h8"), quick("a1", skill="name"))

    assert response.status_code == 200, response.text
    saved = rows_of(admin_engine, person_a.user_id)
    assert saved[("find", "white", "h8")]["state"] == "mastered"
    assert ("name", "white", "a1") in saved


def test_a_fourth_quick_answer_and_one_on_a_mastered_item_are_accepted(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    add_rows(admin_engine, person_a.user_id, [stored_row(day)])

    response = send(api, person_a, day, quick("e4"), quick("e4"), quick("e4"))

    assert response.status_code == 200, response.text
    row = rows_of(admin_engine, person_a.user_id)[("find", "white", "e4")]
    assert (row["state"], row["run"], row["run_days"]) == ("mastered", 3, 3)
    assert row["due_on"] == day + timedelta(days=21)


def test_the_same_batch_twice_leaves_a_valid_state_and_adds_no_day(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    batch = [quick("e4"), quick("e4")]

    first = send(api, person_a, day, *batch)
    second = send(api, person_a, day, *batch)
    third = send(api, person_a, day, *batch)

    assert [r.status_code for r in (first, second, third)] == [200, 200, 200]
    rows = rows_of(admin_engine, person_a.user_id)
    assert len(rows) == 1
    row = rows[("find", "white", "e4")]
    assert (row["state"], row["run"], row["run_days"]) == ("known", 3, 1)
    assert row["last_day"] == day


def test_an_answer_for_an_earlier_day_adds_no_day(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    later = day + timedelta(days=1)
    send(api, person_a, later, quick("e4"))

    response = send(api, person_a, day, quick("e4"))

    assert response.status_code == 200, response.text
    row = rows_of(admin_engine, person_a.user_id)[("find", "white", "e4")]
    assert (row["run"], row["run_days"], row["last_day"]) == (2, 1, later)


def test_a_day_more_than_one_from_the_servers_date_is_a_422_and_nothing_is_written(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    for offset in (-3, 3):
        response = send(api, person_a, day + timedelta(days=offset), quick("e4"))

        assert response.status_code == 422

    assert count(admin_engine, VISION, person_a.user_id) == 0


def test_parallel_batches_lose_nothing_and_none_is_a_server_error(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    def post(number: int) -> Any:
        return send(api, person_a, day, quick("e4"), quick(f"b{number}"))

    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(post, [1, 2, 3]))

    assert [r.status_code for r in responses] == [200, 200, 200], [
        r.text for r in responses
    ]
    rows = rows_of(admin_engine, person_a.user_id)
    assert set(rows) == {("find", "white", item) for item in ("e4", "b1", "b2", "b3")}
    row = rows[("find", "white", "e4")]
    assert (row["state"], row["run"], row["run_days"]) == ("known", 3, 1)
    assert all(rows[("find", "white", f"b{n}")]["run"] == 1 for n in (1, 2, 3))


def test_a_deleted_users_token_gets_a_401_and_nothing_is_kept(
    api: ApiProcess, admin_engine: Engine, new_person: Callable[[], Person], day: date
) -> None:
    gone = new_person()
    assert call(api, "DELETE", "/account", gone.token).status_code == 200

    response = send(api, gone, day, quick("e4"))

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert count(admin_engine, VISION, gone.user_id) == 0


def test_a_body_that_is_not_valid_is_a_generic_422_that_echoes_nothing(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    for body in (
        {"answers": [quick(CANARY)], "played_on": day.isoformat()},
        {"answers": [quick()], "played_on": CANARY},
        {"answers": [quick()], "played_on": day.isoformat(), CANARY: 1},
        {"answers": [quick(ms=-1)], "played_on": day.isoformat()},
        {"answers": [], "played_on": day.isoformat()},
        {"answers": [quick()] * 41, "played_on": day.isoformat()},
    ):
        response = call(api, "POST", ANSWERS, person_a.token, json=body)

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_request"
        assert CANARY not in response.text
    assert count(admin_engine, VISION, person_a.user_id) == 0


def test_posts_count_against_the_shared_write_limit_and_no_bucket_of_their_own(
    api: ApiProcess, person_a: Person, redis_client: Redis, day: date
) -> None:
    statuses = [
        send(api, person_a, day, quick()).status_code
        for _ in range(USER_WRITE_LIMIT + 1)
    ]

    assert statuses == [200] * USER_WRITE_LIMIT + [429]
    keys = {
        key.decode() for key in redis_client.scan_iter(f"rl:user:{person_a.user_id}*")
    }
    assert keys == {f"rl:user:{person_a.user_id}:write"}


def test_the_check_is_21_days_after_the_latest_update_once_all_261_are_mastered(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    rows = everything_mastered(day)
    assert len(rows) == TOTAL_ITEMS
    add_rows(admin_engine, person_a.user_id, rows)

    data = progress_of(api, person_a)

    assert len(data["items"]) == 261
    assert datetime.fromisoformat(data["next_check_at"]) == LONG_AGO + timedelta(
        days=21
    )


def test_practising_after_full_mastery_moves_the_check(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    add_rows(admin_engine, person_a.user_id, everything_mastered(day))

    response = send(api, person_a, day, quick("e4"))

    assert response.status_code == 200, response.text
    moved = datetime.fromisoformat(response.json()["data"]["next_check_at"])
    assert moved > datetime.now(UTC) + timedelta(days=20)
    assert datetime.fromisoformat(progress_of(api, person_a)["next_check_at"]) == moved


def test_a_miss_at_the_check_sends_the_item_back_to_learning_and_cancels_the_check(
    api: ApiProcess, admin_engine: Engine, person_a: Person, day: date
) -> None:
    add_rows(admin_engine, person_a.user_id, everything_mastered(day))

    response = send(api, person_a, day, quick("e4", right=False))

    data = response.json()["data"]
    assert data["next_check_at"] is None
    missed = next(
        i
        for i in data["items"]
        if i["item"] == "e4" and i["skill"] == "find" and i["side"] == "white"
    )
    assert (missed["state"], missed["run"]) == ("learning", 0)


def test_the_export_holds_the_progress_rows_without_the_user_id(
    api: ApiProcess, person_a: Person, person_b: Person, day: date
) -> None:
    send(api, person_a, day, quick("e4"))
    send(api, person_b, day, quick("e4"), quick("d4"))

    response = call(api, "GET", "/account/export", person_a.token)

    assert response.status_code == 200
    exported = response.json()["data"][VISION]
    assert [row["item"] for row in exported] == ["e4"]
    assert set(exported[0]) == COLUMNS | {"updated_at"}
    assert str(person_a.user_id) not in response.text
