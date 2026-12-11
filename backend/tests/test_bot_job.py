import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from rq.timeouts import JobTimeoutException

from app import bot_job, bot_play, maia, maia_files
from app.bot_job import play_game_moves, run
from app.bot_rules import BotResult, Ending
from app.bot_store import BotGameGone, Claimed
from app.human_moves import ModelName
from app.vocab import Color

USER = uuid4()
GAME = uuid4()
CANARY = "canary-3e8a1"
FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]
CLAIMED = Claimed("blitz", "lichess", "white", 1500, 1900, 41)


class FakeStore:
    def __init__(self, claimed: Claimed | None = CLAIMED, gone: bool = False) -> None:
        self.claimed = claimed
        self.gone = gone
        self.calls: list[tuple[Any, ...]] = []

    def claim(self, user_id: UUID, game_id: UUID) -> Claimed | None:
        self.calls.append(("claim", user_id, game_id))
        return self.claimed

    def save(
        self,
        user_id: UUID,
        game_id: UUID,
        moves: str,
        result: BotResult,
        ending: Ending,
    ) -> None:
        self.calls.append(("save", user_id, game_id, moves, result, ending))
        if self.gone:
            raise BotGameGone

    def fail(self, user_id: UUID, game_id: UUID, code: str) -> None:
        self.calls.append(("fail", user_id, game_id, code))


def moves_of(*moves: str) -> Any:
    def play(claimed: Claimed) -> Sequence[str]:
        return list(moves)

    return play


def raising(error: BaseException) -> Any:
    def play(claimed: Claimed) -> Sequence[str]:
        raise error

    return play


def test_a_claimed_game_is_played_replayed_and_saved_with_its_ending() -> None:
    store = FakeStore()

    run(GAME, USER, store, moves_of(*FOOLS_MATE))

    assert store.calls == [
        ("claim", USER, GAME),
        ("save", USER, GAME, "f2f3 e7e5 g2g4 d8h4", "black", "checkmate"),
    ]


def test_a_game_that_is_not_queued_any_more_is_not_played() -> None:
    store = FakeStore(claimed=None)

    run(GAME, USER, store, raising(AssertionError("played")))

    assert store.calls == [("claim", USER, GAME)]


def test_moves_that_do_not_replay_are_never_stored() -> None:
    store = FakeStore()

    run(GAME, USER, store, moves_of("e2e4", "e2e4"))

    assert [call[0] for call in store.calls] == ["claim", "fail"]
    assert store.calls[-1] == ("fail", USER, GAME, "internal_error")


def test_a_game_deleted_while_it_was_played_stops_quietly() -> None:
    store = FakeStore(gone=True)

    run(GAME, USER, store, moves_of(*FOOLS_MATE))

    assert [call[0] for call in store.calls] == ["claim", "save"]


def test_a_job_timeout_fails_the_game_with_its_own_code() -> None:
    store = FakeStore()

    run(GAME, USER, store, raising(JobTimeoutException("slow")))

    assert store.calls[-1] == ("fail", USER, GAME, "bot_game_timed_out")


def test_an_unexpected_error_is_a_general_code_and_the_log_has_no_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = FakeStore()

    with caplog.at_level(logging.DEBUG):
        run(GAME, USER, store, raising(RuntimeError(f"failed for {CANARY}")))

    assert store.calls[-1] == ("fail", USER, GAME, "internal_error")
    assert CANARY not in caplog.text
    assert "bot game failed RuntimeError" in caplog.text


class Model:
    def __init__(self) -> None:
        self.paths: list[Path] = []
        self.args: list[tuple[int, int, int]] = []

    def opener(self, path: Path) -> Any:
        self.paths.append(path)
        return "infer"

    def play(self, infer: Any, white: int, black: int, seed: int) -> list[str]:
        assert infer == "infer"
        self.args.append((white, black, seed))
        return ["e2e4"]


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Model:
    fake = Model()
    monkeypatch.setattr(maia, "open_model", fake.opener)
    monkeypatch.setattr(bot_play, "play", fake.play)
    return fake


@pytest.mark.parametrize(("color", "groups"), [("white", (5, 9)), ("black", (9, 5))])
def test_the_users_bot_has_the_users_color_and_each_group_comes_from_its_rating(
    model: Model, color: Color, groups: tuple[int, int]
) -> None:
    claimed = Claimed("blitz", "lichess", color, 1500, 1900, 41)

    assert play_game_moves(claimed) == ["e2e4"]

    assert model.args == [(*groups, 41)]


def test_chesscom_ratings_are_changed_to_the_lichess_scale_first(model: Model) -> None:
    claimed = Claimed("rapid", "chesscom", "white", 1000, 1600, 5)

    play_game_moves(claimed)

    assert model.args == [(4, 8, 5)]


@pytest.mark.parametrize("name", ["blitz", "rapid"])
def test_only_the_model_for_the_game_is_opened(model: Model, name: ModelName) -> None:
    claimed = Claimed(name, "lichess", "white", 1500, 1900, 41)

    play_game_moves(claimed)

    assert model.paths == [maia_files.model_path(claimed.model)]


class Closable:
    def __init__(self) -> None:
        self.closed = False

    def dispose(self) -> None:
        self.closed = True


def env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "ENVIRONMENT": "development",
        "DATABASE_URL": "postgresql+pg8000://app_api:pw@127.0.0.1:1/postgres",
        "SUPABASE_URL": "http://127.0.0.1:54321",
        "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
        "WEB_ORIGIN": "http://localhost:5173",
        "REDIS_URL": "redis://127.0.0.1:1/0",
    }.items():
        monkeypatch.setenv(name, value)


def test_the_queue_entry_builds_everything_from_the_environment_and_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env(monkeypatch)
    database = Closable()
    store = FakeStore()
    monkeypatch.setattr(bot_job, "Database", lambda url, ca: database)
    monkeypatch.setattr(bot_job, "BotStore", lambda db: store)
    monkeypatch.setattr(bot_job, "play_game_moves", moves_of(*FOOLS_MATE))

    bot_job.play_game(str(GAME), str(USER))

    assert [call[0] for call in store.calls] == ["claim", "save"]
    assert database.closed


def test_the_queue_entry_cleans_up_even_when_the_ids_are_bad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env(monkeypatch)
    database = Closable()
    monkeypatch.setattr(bot_job, "Database", lambda url, ca: database)

    with pytest.raises(ValueError, match="badly formed"):
        bot_job.play_game("not-a-uuid", str(USER))

    assert database.closed
