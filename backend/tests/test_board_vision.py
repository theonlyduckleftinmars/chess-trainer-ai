from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any, Self, cast
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app import board_vision
from app.board_vision_rules import ITEMS, STAGES
from app.db import DEADLOCK
from app.ratelimit import USER_WRITE_LIMIT
from tests.support import FakeCounter, user_of

CANARY = "canary-6f2b1"
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
TODAY = "2026-12-13"
YESTERDAY = date(2026, 12, 12)
LATEST = datetime(2026, 12, 12, 8, 30, tzinfo=UTC)
FIND = ("find", "white")


class Frozen(datetime):
    @classmethod
    def now(cls, tz: Any = None) -> Self:
        return cls(2026, 12, 13, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(board_vision, "datetime", Frozen)


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> dict[str, Any]:
    return dict(statement.compile(dialect=DIALECT).params)


def listed(found: list[Any]) -> MagicMock:
    made = MagicMock()
    made.all.return_value = found
    return made


def stored(
    skill: str = "find",
    side: str = "white",
    item: str = "e4",
    state: str = "learning",
    run: int = 1,
    run_days: int = 1,
    last_day: date | None = YESTERDAY,
    due_on: date = YESTERDAY,
    updated_at: datetime = LATEST,
) -> Any:
    return SimpleNamespace(
        skill=skill,
        side=side,
        item=item,
        state=state,
        run=run,
        run_days=run_days,
        last_day=last_day,
        due_on=due_on,
        updated_at=updated_at,
    )


def mastered_stage(skill: str, side: str) -> list[Any]:
    return [
        stored(skill, side, item, "mastered", 3, 3, YESTERDAY, YESTERDAY)
        for item in ITEMS[skill]
    ]


def answer(item: str = "e4", **changes: Any) -> dict[str, Any]:
    return {
        "skill": "find",
        "side": "white",
        "item": item,
        "right": True,
        "ms": 900,
        **changes,
    }


def batch(*answers: dict[str, Any], played_on: Any = TODAY, **extra: Any) -> Any:
    return {"answers": list(answers), "played_on": played_on, **extra}


def script(session: MagicMock, existing: list[Any], saved: list[Any]) -> None:
    session.execute.side_effect = [MagicMock(), listed(existing), listed(saved)]


def post(client: TestClient, token: str, body: Any) -> Any:
    return client.post("/board-vision/answers", headers=auth(token), json=body)


def upserts(session: MagicMock) -> list[Any]:
    return [
        c.args[0]
        for c in session.execute.call_args_list
        if sql(c.args[0]).startswith("INSERT INTO board_vision_progress")
    ]


def written(session: MagicMock) -> dict[str, Any]:
    [statement] = upserts(session)
    return params(statement)


def test_a_user_with_no_progress_gets_no_items_and_no_check(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value = listed([])

    response = client.get("/board-vision/progress", headers=auth(token))

    assert response.status_code == 200
    body = response.json()
    assert (body["success"], body["error"]) == (True, None)
    assert body["data"] == {"items": [], "next_check_at": None}


def test_the_read_selects_this_users_rows_only(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value = listed([stored()])

    client.get("/board-vision/progress", headers=auth(token))

    [statement] = [c.args[0] for c in session.execute.call_args_list]
    assert "FROM board_vision_progress" in sql(statement)
    assert "board_vision_progress.user_id = %(user_id_1)s::UUID" in sql(statement)
    assert user_of(token) in params(statement).values()


def test_the_items_come_in_stage_order_and_carry_only_the_progress_fields(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value = listed(
        [
            stored("move", "white", "pawn"),
            stored("find", "black", "a8"),
            stored("name", "white", "a1"),
            stored("find", "white", "b2"),
            stored("find", "white", "a1"),
        ]
    )

    data = client.get("/board-vision/progress", headers=auth(token)).json()["data"]

    assert [(i["skill"], i["side"], i["item"]) for i in data["items"]] == [
        ("find", "white", "a1"),
        ("find", "white", "b2"),
        ("name", "white", "a1"),
        ("find", "black", "a8"),
        ("move", "white", "pawn"),
    ]
    assert set(data) == {"items", "next_check_at"}
    assert set(data["items"][0]) == {
        "skill",
        "side",
        "item",
        "state",
        "run",
        "run_days",
        "last_day",
        "due_on",
    }
    assert data["items"][0]["last_day"] == "2026-12-12"
    assert data["items"][0]["due_on"] == "2026-12-12"


def everything_mastered() -> list[Any]:
    return [row for skill, side in STAGES for row in mastered_stage(skill, side)]


def test_the_check_is_the_latest_update_plus_21_days_once_all_261_are_mastered(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = everything_mastered()
    rows[7].updated_at = LATEST + timedelta(days=2)
    session.execute.return_value = listed(rows)

    data = client.get("/board-vision/progress", headers=auth(token)).json()["data"]

    assert len(rows) == 261 == len(data["items"])
    assert datetime.fromisoformat(data["next_check_at"]) == LATEST + timedelta(days=23)


def test_there_is_no_check_while_one_item_is_not_mastered(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = everything_mastered()
    rows[-1] = stored("move", "white", "check", "known", 3, 1)
    session.execute.return_value = listed(rows)

    data = client.get("/board-vision/progress", headers=auth(token)).json()["data"]

    assert data["next_check_at"] is None


def test_there_is_no_check_while_an_item_has_no_row(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.return_value = listed(everything_mastered()[:-1])

    data = client.get("/board-vision/progress", headers=auth(token)).json()["data"]

    assert data["next_check_at"] is None


def test_both_routes_need_a_token(client: TestClient, session: MagicMock) -> None:
    got = client.get("/board-vision/progress")
    posted = client.post("/board-vision/answers", json=batch(answer()))

    assert (got.status_code, posted.status_code) == (401, 401)
    assert session.execute.call_count == 0


def test_the_reads_count_as_reads_and_the_posts_as_writes_with_no_bucket_of_their_own(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    session.execute.return_value = listed([])
    client.get("/board-vision/progress", headers=auth(token))
    script(session, [], [stored()])
    post(client, token, batch(answer()))

    user = user_of(token)
    per_user = [key for key in counter.calls if key.startswith("rl:user:")]
    assert per_user == [f"rl:user:{user}:read", f"rl:user:{user}:write"]
    assert not [key for key in counter.calls if "board_vision" in key]


def test_the_eleventh_post_in_a_minute_is_limited_by_the_shared_write_limit(
    client: TestClient, token: str, session: MagicMock
) -> None:
    statuses = [
        post(client, token, {}).status_code for _ in range(USER_WRITE_LIMIT + 1)
    ]

    assert statuses == [422] * USER_WRITE_LIMIT + [429]
    assert session.execute.call_count == 0


def test_a_batch_saves_in_one_transaction_that_takes_the_user_lock_first(
    client: TestClient, token: str, session: MagicMock
) -> None:
    saved = stored(updated_at=NOW)
    script(session, [], [saved])
    database = cast(FastAPI, client.app).state.database

    response = post(client, token, batch(answer()))

    assert response.status_code == 200, response.text
    assert database.opened_for == [user_of(token)]
    lock, read, write = (c.args[0] for c in session.execute.call_args_list)
    assert sql(lock) == "select pg_advisory_xact_lock(hashtextextended(%(name)s, 0))"
    assert sql(read).startswith("SELECT board_vision_progress.skill")
    assert "board_vision_progress.user_id = %(user_id_1)s::UUID" in sql(read)
    assert user_of(token) in params(read).values()
    assert sql(write).startswith("INSERT INTO board_vision_progress")


def test_the_lock_is_keyed_by_the_user(
    client: TestClient, token: str, session: MagicMock
) -> None:
    script(session, [], [stored(updated_at=NOW)])

    post(client, token, batch(answer()))

    lock_call = session.execute.call_args_list[0]
    assert lock_call.args[1] == {"name": f"board_vision:{user_of(token)}"}


def test_the_upsert_changes_only_a_row_of_this_user_and_sets_the_update_time(
    client: TestClient, token: str, session: MagicMock
) -> None:
    script(session, [], [stored(updated_at=NOW)])

    post(client, token, batch(answer()))

    text = sql(upserts(session)[0])
    assert "ON CONFLICT (user_id, skill, side, item) DO UPDATE SET state = " in text
    assert "updated_at = now()" in text
    assert "WHERE board_vision_progress.user_id = %(user_id_1)s::UUID" in text
    values = written(session)
    assert values["user_id_1"] == user_of(token) == values["user_id_m0"]


def test_a_new_item_is_written_with_its_run_its_day_and_its_due_day(
    client: TestClient, token: str, session: MagicMock
) -> None:
    script(session, [], [stored(updated_at=NOW)])

    post(client, token, batch(answer("e4"), played_on="2026-12-13"))

    values = written(session)
    assert [
        values[f"{name}_m0"]
        for name in ("skill", "side", "item", "state", "run", "run_days")
    ] == ["find", "white", "e4", "learning", 1, 1]
    assert values["last_day_m0"] == date(2026, 12, 13)
    assert values["due_on_m0"] == date(2026, 12, 13)


def test_answers_apply_in_order_and_each_touched_item_is_written_once(
    client: TestClient, token: str, session: MagicMock
) -> None:
    script(session, [], [stored(updated_at=NOW), stored(item="d4", updated_at=NOW)])

    post(
        client,
        token,
        batch(answer("e4"), answer("d4"), answer("e4"), answer("e4", right=False)),
    )

    values = written(session)
    assert [values["item_m0"], values["item_m1"]] == ["e4", "d4"]
    assert "item_m2" not in values
    assert (values["run_m0"], values["run_days_m0"], values["state_m0"]) == (
        0,
        0,
        "learning",
    )
    assert values["last_day_m0"] is None
    assert values["run_m1"] == 1


def test_three_quick_answers_in_one_batch_make_an_item_known_due_the_next_day(
    client: TestClient, token: str, session: MagicMock
) -> None:
    script(session, [], [stored(updated_at=NOW)])

    post(client, token, batch(answer(), answer(), answer()))

    values = written(session)
    assert (values["state_m0"], values["run_m0"], values["run_days_m0"]) == (
        "known",
        3,
        1,
    )
    assert values["due_on_m0"] == date(2026, 12, 14)


def test_a_quick_answer_on_a_known_item_the_next_day_masters_it(
    client: TestClient, token: str, session: MagicMock
) -> None:
    known = stored(state="known", run=3, run_days=1, last_day=YESTERDAY)
    script(session, [known], [stored(updated_at=NOW)])

    post(client, token, batch(answer()))

    values = written(session)
    assert (values["state_m0"], values["run_days_m0"]) == ("mastered", 2)
    assert values["due_on_m0"] == date(2026, 12, 13) + timedelta(days=21)


def test_a_fourth_quick_answer_and_one_on_a_mastered_item_are_accepted(
    client: TestClient, token: str, session: MagicMock
) -> None:
    done = stored(state="mastered", run=3, run_days=3, last_day=YESTERDAY)
    script(session, [done], [stored(updated_at=NOW)])

    response = post(client, token, batch(answer(), answer(), answer(), answer()))

    assert response.status_code == 200, response.text
    values = written(session)
    assert (values["state_m0"], values["run_m0"], values["run_days_m0"]) == (
        "mastered",
        3,
        3,
    )


def test_the_same_batch_twice_leaves_a_valid_state_and_adds_no_day(
    client: TestClient, token: str, session: MagicMock
) -> None:
    first_pass = [answer(), answer()]
    script(session, [], [stored(run=2, run_days=1, last_day=date(2026, 12, 13))])
    post(client, token, batch(*first_pass))
    first = written(session)
    session.execute.reset_mock()
    again = stored(state="learning", run=2, run_days=1, last_day=date(2026, 12, 13))
    script(session, [again], [stored(updated_at=NOW)])

    response = post(client, token, batch(*first_pass))

    assert response.status_code == 200
    second = written(session)
    assert (first["run_m0"], first["run_days_m0"]) == (2, 1)
    assert (second["state_m0"], second["run_m0"], second["run_days_m0"]) == (
        "known",
        3,
        1,
    )
    assert second["last_day_m0"] == date(2026, 12, 13)


def test_an_answer_for_an_earlier_day_adds_no_day_and_keeps_the_later_day(
    client: TestClient, token: str, session: MagicMock
) -> None:
    today = stored(last_day=date(2026, 12, 13), due_on=date(2026, 12, 13))
    script(session, [today], [stored(updated_at=NOW)])

    post(client, token, batch(answer(), played_on="2026-12-12"))

    values = written(session)
    assert (values["run_m0"], values["run_days_m0"]) == (2, 1)
    assert values["last_day_m0"] == date(2026, 12, 13)


def test_the_response_holds_every_item_with_the_saved_ones_in_their_new_state(
    client: TestClient, token: str, session: MagicMock
) -> None:
    other = stored(item="a1", state="known", run=3, run_days=1)
    script(session, [other], [stored(run=1, updated_at=NOW)])

    data = post(client, token, batch(answer())).json()["data"]

    assert [(i["item"], i["state"], i["run"]) for i in data["items"]] == [
        ("a1", "known", 3),
        ("e4", "learning", 1),
    ]
    assert data["next_check_at"] is None


def test_the_response_has_the_check_when_this_batch_masters_the_last_item(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = everything_mastered()
    last = rows.pop()
    known = stored("move", "white", "check", "known", 3, 1, YESTERDAY, YESTERDAY)
    done = stored(
        "move", "white", "check", "mastered", 3, 2, date(2026, 12, 13), updated_at=NOW
    )
    assert last.item == "check"
    script(session, [*rows, known], [done])

    data = post(
        client,
        token,
        batch(answer("check", skill="move"), answer("check", skill="move")),
    ).json()["data"]

    assert datetime.fromisoformat(data["next_check_at"]) == NOW + timedelta(days=21)


def test_an_answer_for_a_stage_that_is_not_open_is_a_422_that_writes_and_echoes_nothing(
    client: TestClient, token: str, session: MagicMock
) -> None:
    script(session, [], [])

    response = post(
        client, token, batch(answer(), answer("a1", skill="name"), answer("b1"))
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["code"], error["message"]) == (
        "stage_locked",
        "That step is not open yet.",
    )
    assert set(error) == {"code", "message", "request_id"}
    assert response.json()["data"] is None
    assert upserts(session) == []
    shown = f"{error['code']} {error['message']}"
    for echoed in ("a1", "b1", "e4", "name", "find", "white"):
        assert echoed not in shown


def test_a_stage_the_user_has_already_opened_still_saves_after_a_miss_in_an_earlier_one(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [
        *mastered_stage("find", "white")[1:],
        stored("find", "white", "a1", "learning", 0, 0, None, YESTERDAY),
        stored("name", "white", "a1"),
    ]
    script(session, rows, [stored("name", "white", "b1", updated_at=NOW)])

    response = post(client, token, batch(answer("b1", skill="name")))

    assert response.status_code == 200, response.text
    assert written(session)["item_m0"] == "b1"


def test_a_stage_that_was_never_opened_writes_nothing_even_in_a_batch_with_good_answers(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [
        *mastered_stage("find", "white")[1:],
        stored("find", "white", "a1", "learning", 0, 0, None, YESTERDAY),
        stored("name", "white", "a1"),
    ]
    script(session, rows, [])

    response = post(
        client,
        token,
        batch(answer("b1", skill="name"), answer("a8", side="black")),
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "stage_locked"
    assert upserts(session) == []


def with_answer(**changes: Any) -> Any:
    return batch({**answer(), **changes})


def without(name: str) -> Any:
    return batch({k: v for k, v in answer().items() if k != name})


BAD_BODIES = {
    "no answers": batch(),
    "41 answers": batch(*[answer()] * 41),
    "answers is one object": {"answers": answer(), "played_on": TODAY},
    "answers is missing": {"played_on": TODAY},
    "an extra field": {**batch(answer()), CANARY: 1},
    "an extra field in an answer": with_answer(**{CANARY: 1}),
    "no played_on": {"answers": [answer()]},
    "played_on null": batch(answer(), played_on=None),
    "played_on empty": batch(answer(), played_on=""),
    "played_on canary": batch(answer(), played_on=CANARY),
    "played_on month 13": batch(answer(), played_on="2026-13-01"),
    "played_on day 32": batch(answer(), played_on="2026-12-32"),
    "played_on a number": batch(answer(), played_on=20261213),
    "played_on a timestamp": batch(answer(), played_on=1_765_584_000),
    "played_on with a time": batch(answer(), played_on="2026-12-13T00:00:00"),
    "played_on in the local style": batch(answer(), played_on="12/13/2026"),
    "played_on with a newline": batch(answer(), played_on="2026-12-13\n"),
    "played_on in other digits": batch(answer(), played_on="٢٠٢٦-١٢-١٣"),
    "no skill": without("skill"),
    "no side": without("side"),
    "no item": without("item"),
    "no right": without("right"),
    "no ms": without("ms"),
    "skill canary": with_answer(skill=CANARY),
    "skill upper case": with_answer(skill="FIND"),
    "skill a number": with_answer(skill=1),
    "side canary": with_answer(side=CANARY),
    "side upper case": with_answer(side="White"),
    "item canary": with_answer(item=CANARY),
    "item off the board": with_answer(item="i9"),
    "item rank 9": with_answer(item="a9"),
    "item rank 0": with_answer(item="a0"),
    "item upper case": with_answer(item="E4"),
    "item empty": with_answer(item=""),
    "item a number": with_answer(item=44),
    "item null": with_answer(item=None),
    "item too long": with_answer(item="e" * 1000),
    "item with a newline": with_answer(item="e4\n"),
    "a kind for a square skill": with_answer(item="pawn"),
    "a square for play the move": with_answer(skill="move", item="e4"),
    "a kind that is not one": with_answer(skill="move", item="knight"),
    "play the move for black": with_answer(skill="move", side="black", item="pawn"),
    "ms below 0": with_answer(ms=-1),
    "ms above 600000": with_answer(ms=600_001),
    "ms a string": with_answer(ms="900"),
    "ms a float": with_answer(ms=900.5),
    "ms a whole float": with_answer(ms=900.0),
    "ms a boolean": with_answer(ms=True),
    "ms null": with_answer(ms=None),
    "right a string": with_answer(right="true"),
    "right 1": with_answer(right=1),
    "right 0": with_answer(right=0),
    "right null": with_answer(right=None),
    "one bad answer among good ones": batch(answer(), answer(ms=-1), answer()),
    "a list for the body": [batch(answer())],
    "a string for the body": CANARY,
}


@pytest.mark.parametrize("name", BAD_BODIES)
def test_a_body_that_is_not_valid_is_a_generic_422_and_touches_nothing(
    client: TestClient, token: str, session: MagicMock, name: str
) -> None:
    response = post(client, token, BAD_BODIES[name])

    assert response.status_code == 422
    error = response.json()["error"]
    assert (error["code"], error["message"]) == (
        "invalid_request",
        "The request is not valid.",
    )
    assert set(error) == {"code", "message", "request_id"}
    assert CANARY not in response.text
    assert session.execute.call_count == 0


def test_a_body_that_is_not_json_is_a_generic_422(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = client.post(
        "/board-vision/answers",
        headers={**auth(token), "Content-Type": "application/json"},
        content=f"{{{CANARY}".encode(),
    )

    assert response.status_code == 422
    assert CANARY not in response.text
    assert session.execute.call_count == 0


@pytest.mark.parametrize(
    "answers", [1, 40], ids=["the least, 1 answer", "the most, 40 answers"]
)
def test_one_and_forty_answers_are_accepted(
    client: TestClient, token: str, session: MagicMock, answers: int
) -> None:
    script(session, [], [stored(updated_at=NOW)])

    response = post(client, token, batch(*[answer()] * answers))

    assert response.status_code == 200, response.text


@pytest.mark.parametrize("ms", [0, 3000, 3001, 600_000])
def test_ms_from_0_to_600000_is_accepted(
    client: TestClient, token: str, session: MagicMock, ms: int
) -> None:
    script(session, [], [stored(updated_at=NOW)])

    response = post(client, token, batch(answer(ms=ms)))

    assert response.status_code == 200, response.text


@pytest.mark.parametrize("played_on", ["2026-12-12", "2026-12-13", "2026-12-14"])
def test_a_day_within_one_of_the_servers_utc_date_is_accepted(
    client: TestClient, token: str, session: MagicMock, played_on: str
) -> None:
    script(session, [], [stored(updated_at=NOW)])

    response = post(client, token, batch(answer(), played_on=played_on))

    assert response.status_code == 200, response.text
    assert written(session)["last_day_m0"] == date.fromisoformat(played_on)


@pytest.mark.parametrize(
    "played_on", ["2026-12-11", "2026-12-15", "2025-12-13", "2027-12-13", "0001-01-01"]
)
def test_a_day_more_than_one_from_the_servers_utc_date_is_a_generic_422(
    client: TestClient, token: str, session: MagicMock, played_on: str
) -> None:
    response = post(client, token, batch(answer(), played_on=played_on))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert played_on not in response.text
    assert session.execute.call_count == 0


@pytest.mark.parametrize("kind", [IntegrityError, ProgrammingError, DBAPIError])
def test_a_deleted_users_token_gets_a_401_and_nothing_is_kept(
    client: TestClient, token: str, session: MagicMock, kind: type[DBAPIError]
) -> None:
    session.execute.side_effect = [
        MagicMock(),
        listed([]),
        kind("insert", None, Exception({"C": "23503"})),
    ]

    response = post(client, token, batch(answer()))

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "unauthorized"


def test_a_deadlock_is_retried_in_a_new_transaction(
    client: TestClient, token: str, session: MagicMock
) -> None:
    deadlock = DBAPIError("insert", None, Exception({"C": DEADLOCK}))
    session.execute.side_effect = [
        MagicMock(),
        listed([]),
        deadlock,
        MagicMock(),
        listed([]),
        listed([stored(updated_at=NOW)]),
    ]
    database = cast(FastAPI, client.app).state.database

    response = post(client, token, batch(answer()))

    assert response.status_code == 200, response.text
    assert database.opened_for == [user_of(token)] * 2


def test_another_database_error_is_a_500_that_shows_nothing(
    client: TestClient, token: str, session: MagicMock
) -> None:
    session.execute.side_effect = DBAPIError(
        "insert", None, Exception({"C": "XX000", "M": CANARY})
    )

    response = post(client, token, batch(answer()))

    assert response.status_code == 500
    assert CANARY not in response.text
