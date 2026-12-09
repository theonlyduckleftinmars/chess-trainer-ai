import logging
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray
from rq.timeouts import JobTimeoutException

from app import judging, maia
from app.evals import Position
from app.human_moves import HUMAN_MOVES
from app.maia_encoding import VOCABULARY_SIZE, vocabulary
from app.vocab import Color, Site, TimeClass
from tests.benchmark import games

CANARY = "canary-6b1d4"
INDEX = {move: n for n, move in enumerate(vocabulary())}
FAR_BELOW = -1e4


class Infer:
    """A stand-in for the model that favors the same three moves, in the view of the
    side to move, with chances of four, two and one sevenths."""

    def __init__(
        self,
        favored: tuple[str, ...] = ("e2e4", "d2d4", "g1f3"),
        fail_on_call: int | None = None,
        error: BaseException | None = None,
        ticks: list[float] | None = None,
    ) -> None:
        self.favored = favored
        self.fail_on_call = fail_on_call
        self.error = error or RuntimeError(f"failed for {CANARY}")
        self.calls: list[tuple[tuple[int, ...], list[int], list[int]]] = []
        self.ticks = ticks

    def __call__(
        self,
        boards: NDArray[np.float32],
        self_buckets: NDArray[np.int64],
        oppo_buckets: NDArray[np.int64],
    ) -> NDArray[np.float32]:
        self.calls.append((boards.shape, self_buckets.tolist(), oppo_buckets.tolist()))
        if self.fail_on_call == len(self.calls):
            raise self.error
        row = np.full(VOCABULARY_SIZE, FAR_BELOW, dtype=np.float32)
        for move, logit in zip(self.favored, (np.log(4), np.log(2), 0.0), strict=False):
            row[INDEX[move]] = logit
        return np.tile(row, (boards.shape[0], 1))


def never() -> float:
    return 0.0


def plies(
    moves: list[str], wanted: list[int], infer: Infer, bucket: int = 4, **options: Any
) -> list[Any]:
    return maia.human_plies(moves, wanted, bucket, infer, 1000.0, never, **options)


def test_every_flagged_move_gets_the_top_three_for_each_of_the_eleven_groups() -> None:
    infer = Infer()

    [first] = plies(["e2e4", "e7e5"], [1], infer, bucket=6)

    assert first.ply == 1
    assert len(first.buckets) == 11
    for line in first.buckets:
        assert line == [("e2e4", 57), ("d2d4", 29), ("g1f3", 14)]
    assert infer.calls == [((11, 18, 8, 8), list(range(11)), [6] * 11)]


def test_for_black_the_line_is_given_in_the_moves_black_would_write() -> None:
    [only] = plies(["e2e4", "e7e5"], [2], Infer())

    assert only.ply == 2
    assert only.buckets[0] == [("e7e5", 57), ("d7d5", 29), ("g8f6", 14)]


def test_the_lines_come_in_the_order_of_the_game_and_only_for_the_flagged_moves() -> (
    None
):
    infer = Infer()

    found = plies("e2e4 e7e5 g1f3 b8c6".split(), [3, 1], infer)

    assert [line.ply for line in found] == [1, 3]
    assert len(infer.calls) == 2


def test_a_game_with_nothing_flagged_never_calls_the_model() -> None:
    infer = Infer()

    assert plies(["e2e4"], [], infer) == []
    assert infer.calls == []


def test_the_lines_are_valid_to_store() -> None:
    found = plies("e2e4 e7e5".split(), [1, 2], Infer())

    assert HUMAN_MOVES.validate_python(HUMAN_MOVES.dump_python(found, mode="json"))


def test_the_time_limit_keeps_what_was_computed_and_says_so_in_one_line(
    caplog: pytest.LogCaptureFixture,
) -> None:
    infer = Infer()
    clock = iter([0.0, 31.0]).__next__

    with caplog.at_level(logging.INFO):
        found = maia.human_plies(
            "e2e4 e7e5 g1f3 b8c6".split(), [1, 3], 4, infer, 30.0, clock
        )

    assert [line.ply for line in found] == [1]
    assert len(infer.calls) == 1
    assert [r.getMessage() for r in caplog.records] == [
        "maia stopped at its time limit"
    ]


def test_a_failure_keeps_the_lines_before_it_and_logs_no_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    infer = Infer(fail_on_call=2)

    with caplog.at_level(logging.DEBUG):
        found = plies("e2e4 e7e5 g1f3 b8c6".split(), [1, 3], infer)

    assert [line.ply for line in found] == [1]
    assert caplog.text.count("maia failed RuntimeError") == 1
    assert CANARY not in caplog.text


def test_a_job_timeout_is_not_swallowed() -> None:
    infer = Infer(fail_on_call=1, error=JobTimeoutException("slow"))

    with pytest.raises(JobTimeoutException):
        plies(["e2e4"], [1], infer)


def test_the_model_runs_in_the_time_a_review_can_spare() -> None:
    from app.engine import GAME_SECONDS
    from app.jobs import ANALYSIS_TIMEOUT_SECONDS

    assert maia.MAIA_SECONDS == 30
    assert GAME_SECONDS + maia.MAIA_SECONDS < ANALYSIS_TIMEOUT_SECONDS


def worst_game() -> tuple[list[str], list[Position], Color]:
    best: tuple[int, int, Color] = (0, 0, "white")
    for number, game in enumerate(games()):
        for color in ("white", "black"):
            flagged = judging.judge(game.evals, game.moves, color, judging.HIGH)
            best = max(best, (len(flagged), number, color))
    game = games()[best[1]]
    return game.moves, game.evals, best[2]


class Opened:
    def __init__(self, infer: Infer | Exception | None = None) -> None:
        self.infer = infer or Infer()
        self.paths: list[Path] = []

    def __call__(self, path: Path) -> Infer:
        self.paths.append(path)
        if isinstance(self.infer, Exception):
            raise self.infer
        return self.infer


def run_game(
    tmp_path: Path,
    opened: Opened,
    *,
    time_class: TimeClass = "blitz",
    site: Site = "lichess",
    opponent_rating: int = 1500,
    names: tuple[str, ...] = ("blitz", "rapid"),
) -> list[Any]:
    moves, evals, color = worst_game()
    for name in names:
        (tmp_path / f"{name}.onnx").write_bytes(b"model")
    return maia.human_moves(
        moves,
        evals,
        color,
        site,
        time_class,
        opponent_rating,
        folder=tmp_path,
        opener=opened,
    )


def test_only_the_moves_flagged_at_the_most_sensitive_cutoffs_are_asked(
    tmp_path: Path,
) -> None:
    moves, evals, color = worst_game()
    flagged = [f.half_move for f in judging.judge(evals, moves, color, judging.HIGH)]
    expected = [ply for ply in flagged if ply > maia.UNTRAINED_HALF_MOVES]
    opened = Opened()

    found = run_game(tmp_path, opened)

    assert [line.ply for line in found] == expected
    assert len(expected) >= 10
    assert len(expected) < len(flagged)
    assert len(opened.infer.calls) == len(expected)  # type: ignore[union-attr]


def test_maia_two_never_trained_on_the_first_ten_half_moves_so_none_is_asked() -> None:
    assert maia.UNTRAINED_HALF_MOVES == 10
    moves = "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7".split()
    blunders = [Position(cp=0 if n % 2 == 0 else -500, best="a2a3") for n in range(11)]
    assert len(judging.judge(blunders, moves, "white", judging.HIGH)) == 5
    opened = Opened()

    found = maia.human_moves(
        moves, blunders, "white", "lichess", "blitz", 1500, opener=opened
    )

    assert opened.paths == []
    assert found == []


@pytest.mark.parametrize(
    ("time_class", "name"),
    [
        ("bullet", "blitz"),
        ("blitz", "blitz"),
        ("rapid", "rapid"),
        ("classical", "rapid"),
        ("correspondence", "rapid"),
    ],
)
def test_only_the_model_for_the_time_control_is_loaded(
    tmp_path: Path, time_class: TimeClass, name: str
) -> None:
    opened = Opened()

    run_game(tmp_path, opened, time_class=time_class)

    assert opened.paths == [tmp_path / f"{name}.onnx"]


@pytest.mark.parametrize(
    ("site", "opponent", "bucket"),
    [
        ("lichess", 1099, 0),
        ("lichess", 1100, 1),
        ("lichess", 2000, 10),
        ("chesscom", 1000, 4),
        ("chesscom", 400, 0),
        ("chesscom", 700, 2),
        ("chesscom", 1200, 5),
        ("chesscom", 1800, 9),
        ("chesscom", 2500, 10),
    ],
)
def test_the_opponents_group_comes_from_their_rating_on_the_lichess_scale(
    tmp_path: Path, site: Site, opponent: int, bucket: int
) -> None:
    opened = Opened()

    run_game(tmp_path, opened, site=site, opponent_rating=opponent)

    assert {call[2][0] for call in opened.infer.calls} == {bucket}  # type: ignore[union-attr]


def test_a_game_with_nothing_flagged_does_not_even_open_a_model(
    tmp_path: Path,
) -> None:
    opened = Opened()

    found = maia.human_moves(
        ["e2e4"], [Position(cp=20, best="e2e4"), Position(cp=20, best="e7e5")],
        "white", "lichess", "blitz", 1500, folder=tmp_path, opener=opened,
    )  # fmt: skip

    assert found == []
    assert opened.paths == []


def test_a_missing_model_file_gives_no_lines_and_one_log_line(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    opened = Opened()

    with caplog.at_level(logging.INFO):
        found = run_game(tmp_path, opened, names=("rapid",))

    assert found == []
    assert opened.paths == []
    assert [r.getMessage() for r in caplog.records] == ["maia model file is missing"]
    assert str(tmp_path) not in caplog.text


def test_a_model_that_will_not_open_is_left_to_the_caller(tmp_path: Path) -> None:
    with pytest.raises(OSError, match="broken"):
        run_game(tmp_path, Opened(OSError("broken")))


def test_the_worst_benchmark_game_stays_within_the_design_numbers() -> None:
    moves, evals, color = worst_game()
    flagged = judging.judge(evals, moves, color, judging.HIGH)

    assert len(flagged) <= 20
    assert len(flagged) * judging.MAIA_BUCKETS < 250
