import itertools
import threading
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import chess
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisDown
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError

from app import explanations
from app.evals import EVALS
from app.explainer import Explainer, ExplainerError, Reply
from app.explanation_cache import cache_key, facts_at
from app.explanation_prompt import PROMPT_VERSION, render
from app.judging import cutoffs_for, judge
from app.limits import (
    LLM_EXPLANATIONS_PER_DAY,
    LLM_GLOBAL_PER_DAY,
    LLM_GLOBAL_PER_MINUTE,
    LLM_PROVIDER_CALLS,
)
from app.ratelimit import USER_WRITE_LIMIT
from tests.fake_provider import FakeProvider
from tests.support import FakeCounter, FakeDatabase, build_app, settings_for, user_of
from tests.test_games import game_row

GAME = uuid4()
MOVES = "f2f3 e7e5 g2g4 d8h4"
ROW = SimpleNamespace(
    site="chesscom",
    time_class="rapid",
    user_color="white",
    moves=MOVES,
    evals=[
        {"cp": 20, "best": "e2e4"},
        {"cp": -30, "best": "e7e5"},
        {"cp": -90, "best": "e2e4"},
        {"mate": -1, "best": "d8h4"},
        {"end": "checkmate"},
    ],
    human_moves=None,
)
TEMPLATE = "This move lets your opponent give checkmate next move. Better was e4."
GOOD = "g4 let your opponent play Qh4, which is checkmate. Better was e4."
ALSO_GOOD = "Your chance of winning fell from 42% to 2% after g4."
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sheet() -> Any:
    positions = EVALS.validate_python(ROW.evals)
    moves = MOVES.split(" ")
    board = chess.Board()
    for uci in moves[:2]:
        board.push_uci(uci)
    flag = judge(positions, moves, "white", cutoffs_for("chesscom", None))[0]
    return facts_at(
        board,
        chess.Move.from_uci(moves[2]),
        positions[2],
        positions[3],
        flag,
        None,
        None,
    )


FACTS = sheet()
KEY = cache_key(FACTS, FakeProvider.provider, FakeProvider.model)


def result(**fields: Any) -> MagicMock:
    made = MagicMock()
    made.one_or_none.return_value = fields.get("one")
    made.scalar_one_or_none.return_value = fields.get("scalar")
    return made


def reads(
    row: Any = ROW, goal: int | None = None, stored: tuple[str, str] | None = None
) -> list[MagicMock]:
    found = (
        None
        if stored is None
        else SimpleNamespace(facts_sha256=stored[0], text=stored[1])
    )
    return [result(one=row), result(scalar=goal), result(one=found)]


def script(session: MagicMock, *first: MagicMock) -> None:
    session.execute.side_effect = itertools.chain(first, itertools.repeat(MagicMock()))


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> dict[str, Any]:
    return dict(statement.compile(dialect=DIALECT).params)


def ask(
    client: TestClient, token: str, half_move: object = 3, game: UUID = GAME
) -> Any:
    return client.post(
        f"/games/{game}/explanations",
        headers=auth(token),
        json={"half_move": half_move},
    )


def provide(client: TestClient, explainer: Explainer | None) -> None:
    cast(FastAPI, client.app).state.explainer = explainer


def day() -> str:
    return f"{datetime.now(UTC):%Y-%m-%d}"


def user_day_key(token: str) -> str:
    return f"rl:user:{user_of(token)}:explanations:{day()}"


def asked_for_an_explanation(counter: FakeCounter) -> list[str]:
    return [
        key
        for key in counter.calls
        if ":explanations:" in key or key.startswith("rl:llm:")
    ]


def test_with_no_provider_the_answer_is_the_template_and_nothing_is_counted(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    script(session, *reads())

    response = ask(client, token)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "half_move": 3,
        "text": TEMPLATE,
        "source": "template",
        "reason": "no_provider",
    }
    assert asked_for_an_explanation(counter) == []
    assert session.execute.call_count == 3


def test_an_answer_that_passes_the_check_is_shown_and_stored_as_the_one_row_of_the_move(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider(GOOD)
    provide(client, provider)
    script(session, *reads())

    response = ask(client, token)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "half_move": 3,
        "text": GOOD,
        "source": "llm",
        "reason": None,
    }
    assert provider.calls == [render(FACTS)]
    delete, insert = (call.args[0] for call in session.execute.call_args_list[3:])
    assert sql(delete).startswith("DELETE FROM explanations WHERE")
    assert "explanations.user_id = " in sql(delete)
    assert params(delete) == {
        "game_id_1": GAME,
        "user_id_1": user_of(token),
        "half_move_1": 3,
    }
    assert sql(insert).endswith("ON CONFLICT DO NOTHING")
    assert params(insert) == {
        "game_id": GAME,
        "half_move": 3,
        "user_id": user_of(token),
        "facts_sha256": KEY,
        "text": GOOD,
        "provider": "fake",
        "model": "fake-1",
        "prompt_version": PROMPT_VERSION,
    }
    assert asked_for_an_explanation(counter) == [
        user_day_key(token),
        f"rl:llm:day:{day()}",
        "rl:llm:minute",
    ]


def test_the_requests_own_user_and_game_are_what_the_database_is_asked_for(
    client: TestClient, token: str, session: MagicMock
) -> None:
    provide(client, FakeProvider(GOOD))
    script(session, *reads())

    ask(client, token)

    game, goal, stored = (call.args[0] for call in session.execute.call_args_list[:3])
    assert "JOIN analyses ON analyses.game_id = games.id" in sql(game)
    assert params(game) == {"id_1": GAME, "user_id_1": user_of(token)}
    assert params(goal)["user_id_1"] == user_of(token)
    assert "explanations.user_id = " in sql(stored)
    assert params(stored) == {
        "game_id_1": GAME,
        "user_id_1": user_of(token),
        "half_move_1": 3,
    }


def test_the_transactions_close_before_the_provider_is_called_and_a_new_one_stores(
    client: TestClient, token: str, session: MagicMock
) -> None:
    events: list[str] = []

    class Recording(FakeProvider):
        def explain(self, prompt: Any, exclude: tuple[str, ...] = ()) -> Reply:
            events.append("call")
            return super().explain(prompt, exclude)

    cast(FastAPI, client.app).state.database = FakeDatabase(session, events)
    provide(client, Recording(GOOD))
    script(session, *reads())

    assert ask(client, token).status_code == 200

    assert events == ["open", "close", "call", "open", "close"]


def test_a_stored_answer_for_the_same_facts_is_returned_with_no_call_and_no_count(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider()
    provide(client, provider)
    script(session, *reads(stored=(KEY, ALSO_GOOD)))

    response = ask(client, token)

    assert response.json()["data"] == {
        "half_move": 3,
        "text": ALSO_GOOD,
        "source": "llm",
        "reason": None,
    }
    assert provider.calls == []
    assert asked_for_an_explanation(counter) == []
    assert session.execute.call_count == 3


def test_a_stored_answer_is_still_given_when_every_limit_is_used_up(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provide(client, FakeProvider())
    script(session, *reads(stored=(KEY, ALSO_GOOD)))
    for key, limit in (
        (user_day_key(token), LLM_EXPLANATIONS_PER_DAY),
        (f"rl:llm:day:{day()}", LLM_GLOBAL_PER_DAY),
        ("rl:llm:minute", LLM_GLOBAL_PER_MINUTE),
    ):
        counter.cells[key] = (limit, counter.now() + 1000)

    assert ask(client, token).json()["data"]["text"] == ALSO_GOOD


def test_a_stored_answer_for_other_facts_is_asked_for_again_and_replaced(
    client: TestClient, token: str, session: MagicMock
) -> None:
    provider = FakeProvider(GOOD)
    provide(client, provider)
    script(session, *reads(stored=("0" * 64, ALSO_GOOD)))

    response = ask(client, token)

    assert response.json()["data"]["text"] == GOOD
    assert len(provider.calls) == 1
    kinds = [sql(call.args[0]).split(" ")[0] for call in session.execute.call_args_list]
    assert kinds[3:] == ["DELETE", "INSERT"]


def test_a_changed_goal_changes_the_facts_and_so_the_stored_answer_is_not_used(
    client: TestClient, token: str, session: MagicMock
) -> None:
    provider = FakeProvider(GOOD)
    provide(client, provider)
    other = SimpleNamespace(
        **{**vars(ROW), "human_moves": [{"ply": 3, "buckets": [[["e2e4", 40]]] * 11}]}
    )
    script(session, *reads(row=other, goal=1700, stored=(KEY, ALSO_GOOD)))

    response = ask(client, token)

    assert response.json()["data"]["text"] == GOOD
    assert len(provider.calls) == 1


def test_a_game_that_is_not_the_users_or_has_no_review_is_not_found(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider()
    provide(client, provider)
    script(session, result(one=None))

    response = ask(client, token)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert provider.calls == []
    assert asked_for_an_explanation(counter) == []


@pytest.mark.parametrize("half_move", [1, 2, 4, 5, 600])
def test_a_move_the_judge_does_not_flag_at_the_current_goal_is_refused(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    half_move: int,
) -> None:
    provider = FakeProvider()
    provide(client, provider)
    script(session, *reads())

    response = ask(client, token, half_move)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_flagged"
    assert provider.calls == []
    assert asked_for_an_explanation(counter) == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"half_move": 0},
        {"half_move": -1},
        {"half_move": 601},
        {"half_move": "3"},
        {"half_move": 3.0},
        {"half_move": True},
        {"half_move": None},
        {"half_move": 3, "text": "g4 was best"},
        {"half_move": 3, "user_id": str(uuid4())},
    ],
)
def test_a_request_that_is_not_exactly_a_half_move_is_refused(
    client: TestClient, token: str, session: MagicMock, body: dict[str, Any]
) -> None:
    provider = FakeProvider()
    provide(client, provider)

    response = client.post(
        f"/games/{GAME}/explanations", headers=auth(token), json=body
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"
    assert provider.calls == []
    assert session.execute.call_count == 0


def test_a_game_id_that_is_not_a_uuid_is_refused(
    client: TestClient, token: str
) -> None:
    response = client.post(
        "/games/not-a-uuid/explanations", headers=auth(token), json={"half_move": 3}
    )

    assert response.status_code == 422


def test_a_request_with_no_token_is_refused_before_anything_else(
    client: TestClient, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider()
    provide(client, provider)

    response = client.post(f"/games/{GAME}/explanations", json={"half_move": 3})

    assert response.status_code == 401
    assert session.execute.call_count == 0
    assert provider.calls == []


def test_the_write_limit_applies_to_asking_for_an_explanation(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider()
    provide(client, provider)
    counter.cells[f"rl:user:{user_of(token)}:write"] = (
        USER_WRITE_LIMIT,
        counter.now() + 1000,
    )

    response = ask(client, token)

    assert response.status_code == 429
    assert provider.calls == []
    assert session.execute.call_count == 0


def test_the_daily_limit_refuses_with_a_429_and_calls_nothing(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider()
    provide(client, provider)
    script(session, *reads())
    counter.cells[user_day_key(token)] = (
        LLM_EXPLANATIONS_PER_DAY,
        counter.now() + 1000,
    )

    response = ask(client, token)

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "daily_explanation_limit_reached"
    assert int(response.headers["retry-after"]) > 0
    assert provider.calls == []
    assert f"rl:llm:day:{day()}" not in counter.calls
    assert session.execute.call_count == 3


def test_the_twenty_first_attempt_of_a_day_is_the_first_one_refused(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider(*([GOOD] * LLM_EXPLANATIONS_PER_DAY))
    provide(client, provider)
    counter.cells[user_day_key(token)] = (
        LLM_EXPLANATIONS_PER_DAY - 1,
        counter.now() + 1000,
    )
    script(session, *reads())
    assert ask(client, token).status_code == 200
    script(session, *reads())

    assert ask(client, token).status_code == 429
    assert len(provider.calls) == 1


@pytest.mark.parametrize(
    ("key", "limit"),
    [
        (f"rl:llm:day:{day()}", LLM_GLOBAL_PER_DAY),
        ("rl:llm:minute", LLM_GLOBAL_PER_MINUTE),
    ],
)
def test_over_a_global_limit_the_answer_is_the_template_and_nothing_is_called(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
    key: str,
    limit: int,
) -> None:
    provider = FakeProvider()
    provide(client, provider)
    script(session, *reads())
    counter.cells[key] = (limit, counter.now() + 1000)

    response = ask(client, token)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "half_move": 3,
        "text": TEMPLATE,
        "source": "template",
        "reason": "rate_limited",
    }
    assert provider.calls == []
    assert session.execute.call_count == 3


def test_a_limiter_that_is_down_refuses_the_request_and_calls_nothing(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    provider = FakeProvider()
    provide(client, provider)
    script(session, *reads())
    counter.failure = RedisDown("down")
    counter.failing_prefix = "rl:llm:"

    response = ask(client, token)

    assert response.status_code == 503
    assert provider.calls == []


@pytest.mark.parametrize("reason", ["timeout", "unavailable"])
def test_a_provider_that_fails_gives_the_template_with_the_reason_and_stores_nothing(
    client: TestClient, token: str, session: MagicMock, reason: Any
) -> None:
    provider = FakeProvider(ExplainerError(reason))
    provide(client, provider)
    script(session, *reads())

    response = ask(client, token)

    assert response.json()["data"] == {
        "half_move": 3,
        "text": TEMPLATE,
        "source": "template",
        "reason": reason,
    }
    assert session.execute.call_count == 3
    assert not explanations.ProviderGate().busy


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        ("g4 forks your pieces.", "check_word"),
        ("<b>g4</b> was bad.", "check_characters"),
        ("Qa5 was needed.", "check_move"),
        (None, "bad_answer"),
        (RuntimeError("canary"), "provider_error"),
    ],
)
def test_an_answer_that_fails_the_check_or_is_not_text_is_not_stored(
    client: TestClient,
    token: str,
    session: MagicMock,
    answer: object,
    reason: str,
) -> None:
    provide(client, FakeProvider(answer))
    script(session, *reads())

    response = ask(client, token)

    assert response.json()["data"] == {
        "half_move": 3,
        "text": TEMPLATE,
        "source": "template",
        "reason": reason,
    }
    assert session.execute.call_count == 3
    assert "canary" not in response.text


def test_after_a_provider_429_the_next_requests_get_the_template_for_a_minute_uncounted(
    client: TestClient,
    token: str,
    session: MagicMock,
    counter: FakeCounter,
) -> None:
    clock = [1000.0]
    cast(FastAPI, client.app).state.llm_gate = explanations.ProviderGate(
        lambda: clock[0]
    )
    provider = FakeProvider(ExplainerError("rate_limited"), GOOD)
    provide(client, provider)
    script(session, *reads())
    assert ask(client, token).json()["data"]["reason"] == "rate_limited"
    counted = len(asked_for_an_explanation(counter))
    script(session, *reads())

    clock[0] += 59
    second = ask(client, token)

    assert second.json()["data"]["reason"] == "rate_limited"
    assert len(provider.calls) == 1
    assert len(asked_for_an_explanation(counter)) == counted
    script(session, *reads())

    clock[0] += 2
    third = ask(client, token)

    assert third.json()["data"]["source"] == "llm"
    assert len(provider.calls) == 2


def test_a_fifth_call_at_once_gets_the_template_with_busy() -> None:
    gate = explanations.ProviderGate()
    release = threading.Event()
    started = threading.Barrier(LLM_PROVIDER_CALLS + 1)

    class Held(FakeProvider):
        def explain(self, prompt: Any, exclude: tuple[str, ...] = ()) -> Reply:
            self.calls.append(prompt)
            if len(self.calls) <= LLM_PROVIDER_CALLS:
                started.wait(timeout=10)
                release.wait(timeout=10)
            return Reply(GOOD)

    provider = Held()
    answers: list[Any] = []
    threads = [
        threading.Thread(target=lambda: answers.append(gate.call(provider, FACTS)))
        for _ in range(LLM_PROVIDER_CALLS)
    ]
    for thread in threads:
        thread.start()
    started.wait(timeout=10)

    fifth = gate.call(provider, FACTS)
    release.set()
    for thread in threads:
        thread.join(timeout=10)
    sixth = gate.call(provider, FACTS)

    assert (fifth.source, fifth.reason) == ("template", "busy")
    assert len(provider.calls) == LLM_PROVIDER_CALLS + 1
    assert [a.source for a in answers] == ["llm"] * LLM_PROVIDER_CALLS
    assert sixth.source == "llm"
    assert not gate.busy


def test_the_gate_is_released_when_the_provider_raises() -> None:
    gate = explanations.ProviderGate()
    provider = FakeProvider(*[RuntimeError("down")] * (LLM_PROVIDER_CALLS + 1))

    answers = [gate.call(provider, FACTS) for _ in range(LLM_PROVIDER_CALLS + 1)]

    assert {a.reason for a in answers} == {"provider_error"}


def test_the_app_holds_the_explainer_it_is_given_and_none_by_default(
    client: TestClient,
) -> None:
    state = cast(FastAPI, client.app).state
    provider = FakeProvider()
    app = build_app(
        settings_for("http://127.0.0.1:1"), FakeCounter(), explainer=provider
    )

    assert state.explainer is None
    assert app.state.explainer is provider


def test_the_answer_never_holds_more_than_the_four_fields(
    client: TestClient, token: str, session: MagicMock
) -> None:
    provide(client, FakeProvider(GOOD))
    script(session, *reads())

    data = ask(client, token).json()["data"]

    assert set(data) == {"half_move", "text", "source", "reason"}
    assert str(user_of(token)) not in str(data)
    assert str(GAME) not in str(data)


def game_detail(
    client: TestClient,
    token: str,
    session: MagicMock,
    *stored: tuple[int, str, str],
) -> dict[str, Any]:
    row = game_row(id=GAME)
    rows = [
        SimpleNamespace(half_move=half_move, facts_sha256=key, text=text)
        for half_move, key, text in stored
    ]
    first, second = result(one=row), result(one=None)
    session.execute.side_effect = itertools.chain([first, second, rows], [])
    response = client.get(f"/games/{GAME}", headers=auth(token))
    assert response.status_code == 200
    data: dict[str, Any] = response.json()["data"]
    return data


def test_with_no_provider_the_game_says_so_and_asks_for_no_stored_answers(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = game_detail(client, token, session, (3, KEY, GOOD))

    assert data["llm_available"] is False
    assert [m["llm_explanation"] for m in data["flagged"]] == [None]
    assert session.execute.call_count == 2


def test_with_a_provider_the_game_says_so_and_a_flagged_move_has_its_stored_answer(
    client: TestClient, token: str, session: MagicMock
) -> None:
    provide(client, FakeProvider())

    data = game_detail(client, token, session, (3, KEY, GOOD))

    assert data["llm_available"] is True
    assert [m["llm_explanation"] for m in data["flagged"]] == [GOOD]
    stored = session.execute.call_args_list[2].args[0]
    assert "explanations.user_id = " in sql(stored)
    assert params(stored) == {"game_id_1": GAME, "user_id_1": user_of(token)}


@pytest.mark.parametrize(
    "stored",
    [
        (3, "0" * 64, GOOD),
        (2, KEY, GOOD),
        (4, KEY, GOOD),
    ],
)
def test_a_stored_answer_for_other_facts_or_another_move_is_not_shown(
    client: TestClient,
    token: str,
    session: MagicMock,
    stored: tuple[int, str, str],
) -> None:
    provide(client, FakeProvider())

    data = game_detail(client, token, session, stored)

    assert [m["llm_explanation"] for m in data["flagged"]] == [None]


def test_a_stored_answer_of_another_provider_or_model_is_not_shown(
    client: TestClient, token: str, session: MagicMock
) -> None:
    other = FakeProvider()
    other.model = "fake-2"
    provide(client, other)

    data = game_detail(client, token, session, (3, KEY, GOOD))

    assert data["llm_available"] is True
    assert [m["llm_explanation"] for m in data["flagged"]] == [None]


@pytest.mark.parametrize(("code", "status"), [("23503", 404), ("40001", 500)])
def test_a_game_deleted_during_the_call_is_not_found_and_other_errors_show(
    client: TestClient, token: str, session: MagicMock, code: str, status: int
) -> None:
    provide(client, FakeProvider(GOOD))
    script(session, *reads())
    failure = DBAPIError("insert", None, Exception({"C": code}))
    session.execute.side_effect = itertools.chain(reads(), [MagicMock(), failure])

    response = ask(client, token)

    assert response.status_code == status
