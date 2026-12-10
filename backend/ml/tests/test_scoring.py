import math
from typing import Any

import chess
import numpy as np
import pytest
from numpy.typing import NDArray

from app.maia_encoding import VOCABULARY_SIZE, encode, mirror_move, vocabulary
from ml.scoring import (
    FLOOR,
    Groups,
    Metrics,
    Progress,
    Scores,
    ScoringError,
    banded,
    groups_of,
    report,
    score_rows,
    summarize,
)
from ml.settings import CLOCK_BANDS, HALF_MOVE_BANDS
from tests.eval_support import REFERENCE

INDEX = {move: n for n, move in enumerate(vocabulary())}
FENS = [p["fen"] for p in REFERENCE["positions"][:8]]


def legal_moves(fen: str) -> list[str]:
    return [m.uci() for m in chess.Board(fen).legal_moves]


def rows_of(played: list[str], fens: list[str] = FENS) -> dict[str, list[Any]]:
    count = len(played)
    return {
        "fen": fens[:count],
        "move": played,
        "mover_rating": [1050, 1250, 1650, 2300] * 2,
        "opponent_rating": [1050, 1050, 1450, 1000] * 2,
    }


def logits_at_rank(fen: str, played: str, rank: int) -> NDArray[np.float32]:
    """Logits that put the played move exactly `rank` places down: the first `rank`
    other legal moves above it, the rest below.
    """
    encoded = encode(chess.Board(fen))
    seen = mirror_move(played) if encoded.mirrored else played
    others = [n for n in encoded.legal.tolist() if n != INDEX[seen]]
    logits = np.full(VOCABULARY_SIZE, -100.0, np.float32)
    logits[others] = -5.0
    logits[others[:rank]] = 10.0
    logits[INDEX[seen]] = 0.0
    return logits


def softmax_loss(fen: str, logits: NDArray[np.float32], played: str) -> float:
    encoded = encode(chess.Board(fen))
    seen = mirror_move(played) if encoded.mirrored else played
    scores = logits[encoded.legal].astype(np.float64)
    chances = np.exp(scores - scores.max())
    chances /= chances.sum()
    return -math.log(chances[encoded.legal.tolist().index(INDEX[seen])])


class Scripted:
    """A model that answers each position with the next prepared row of logits."""

    def __init__(self, logits: list[NDArray[np.float32]]) -> None:
        self.logits = logits
        self.calls: list[tuple[int, list[int], list[int]]] = []
        self.done = 0

    def __call__(
        self,
        boards: NDArray[np.float32],
        mine: NDArray[np.int64],
        theirs: NDArray[np.int64],
    ) -> NDArray[np.float32]:
        self.calls.append((len(boards), mine.tolist(), theirs.tolist()))
        found = np.stack(self.logits[self.done : self.done + len(boards)])
        self.done += len(boards)
        return found


def test_the_rank_of_the_played_move_sets_top_one_top_three_and_the_loss() -> None:
    played = [legal_moves(f)[0] for f in FENS[:5]]
    ranks = [0, 1, 2, 3, 6]
    logits = [
        logits_at_rank(f, m, r) for f, m, r in zip(FENS, played, ranks, strict=False)
    ]

    scores = score_rows(Scripted(logits), rows_of(played, FENS[:5]))

    assert scores.top1.tolist() == [True, False, False, False, False]
    assert scores.top3.tolist() == [True, True, True, False, False]
    expected = [
        softmax_loss(f, lg, m) for f, lg, m in zip(FENS, logits, played, strict=False)
    ]
    assert scores.loss == pytest.approx(expected)


def test_positions_with_black_to_move_are_scored_on_the_real_board() -> None:
    black = [p["fen"] for p in REFERENCE["positions"] if " b " in p["fen"]][:3]
    played = [legal_moves(f)[-1] for f in black]
    logits = [logits_at_rank(f, m, 0) for f, m in zip(black, played, strict=True)]

    scores = score_rows(Scripted(logits), rows_of(played, black))

    assert scores.top1.tolist() == [True] * 3


def test_the_model_is_asked_with_the_rating_groups_of_the_mover_and_the_opponent() -> (
    None
):
    played = [legal_moves(f)[0] for f in FENS[:4]]
    model = Scripted(
        [logits_at_rank(f, m, 0) for f, m in zip(FENS, played, strict=False)]
    )

    score_rows(model, rows_of(played, FENS[:4]))

    assert model.calls == [(4, [0, 2, 6, 10], [0, 0, 4, 0])]


def test_the_batch_size_does_not_change_the_scores() -> None:
    played = [legal_moves(f)[0] for f in FENS[:5]]
    logits = [
        logits_at_rank(f, m, n % 3)
        for n, (f, m) in enumerate(zip(FENS, played, strict=False))
    ]
    rows = rows_of(played, FENS[:5])

    whole = score_rows(Scripted(logits), rows)
    model = Scripted(logits)
    split = score_rows(model, rows, batch=2)

    assert [c[0] for c in model.calls] == [2, 2, 1]
    for first, second in zip(whole, split, strict=True):
        assert first.tolist() == second.tolist()


def test_a_move_that_is_not_legal_stops_the_run_and_the_message_names_no_position() -> (
    None
):
    played = [legal_moves(FENS[0])[0], "a1a1"]
    logits = [logits_at_rank(FENS[0], played[0], 0)] * 2

    with pytest.raises(ScoringError, match=r"Row 1: the move is not legal") as stopped:
        score_rows(Scripted(logits), rows_of(played, FENS[:2]))

    assert FENS[0] not in str(stopped.value) and "a1a1" not in str(stopped.value)


def test_a_position_with_no_legal_move_stops_the_run() -> None:
    mate = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"
    rows = rows_of(["h8h7"], [mate])

    with pytest.raises(ScoringError, match="Row 0: the position has no move"):
        score_rows(Scripted([np.zeros(VOCABULARY_SIZE, np.float32)]), rows)


def test_a_move_the_model_gives_no_chance_costs_a_finite_loss() -> None:
    played = legal_moves(FENS[0])[0]
    logits = logits_at_rank(FENS[0], played, 1)
    logits[encode(chess.Board(FENS[0])).legal] += 0
    logits[
        INDEX[mirror_move(played) if encode(chess.Board(FENS[0])).mirrored else played]
    ] = -5000.0

    scores = score_rows(Scripted([logits]), rows_of([played], FENS[:1]))

    assert scores.loss[0] == pytest.approx(-math.log(FLOOR))


def test_groups_are_the_mover_bucket_and_whether_the_opponent_is_two_or_more_away() -> (
    None
):
    groups = groups_of(
        {
            "mover_rating": [1050, 1050, 1650, 2600, 800],
            "opponent_rating": [1250, 1190, 1450, 1000, 1000],
        }
    )

    assert groups.bucket.tolist() == [0, 0, 6, 10, 0]
    assert groups.far.tolist() == [True, False, True, True, False]


def test_the_macro_averages_the_groups_and_does_not_pool_the_positions() -> None:
    scores = Scores(
        np.array([True, True, False, False]),
        np.array([True, True, True, False]),
        np.array([1.0, 2.0, 3.0, 4.0]),
    )
    groups = Groups(np.array([0, 1, 1, 1]), np.array([False, True, False, False]))

    found = summarize(scores, groups)

    one, three = found.cells[0], found.cells[1]
    assert one == Metrics(1, 1.0, 1.0, 1.0)
    assert (three.n, three.loss) == (3, 3.0)
    assert three.top1 == pytest.approx(1 / 3) and three.top3 == pytest.approx(2 / 3)
    assert found.macro is not None and found.macro.n == 4
    assert found.macro.top1 == pytest.approx((1 + 1 / 3) / 2)
    assert found.macro.top3 == pytest.approx((1 + 2 / 3) / 2)
    assert found.macro.loss == 2.0
    assert found.far == {1: Metrics(1, 1.0, 1.0, 2.0)}
    assert found.far_macro == Metrics(1, 1.0, 1.0, 2.0)


def test_no_positions_give_no_macro() -> None:
    nothing = summarize(
        Scores(np.zeros(0, np.bool_), np.zeros(0, np.bool_), np.zeros(0)),
        Groups(np.zeros(0, np.int64), np.zeros(0, np.bool_)),
    )

    assert nothing.macro is None and nothing.far_macro is None and nothing.cells == {}


def test_selecting_positions_keeps_the_scores_and_groups_in_step() -> None:
    scores = Scores(
        np.array([True, False, True]), np.array([True] * 3), np.array([1.0, 2.0, 3.0])
    )
    groups = Groups(np.array([4, 5, 6]), np.array([False, True, False]))
    mask = np.array([True, False, True])

    assert scores.select(mask).loss.tolist() == [1.0, 3.0]
    assert groups.select(mask).bucket.tolist() == [4, 6]


def test_a_position_that_cannot_be_read_names_its_row_and_never_the_position() -> None:
    fen = "this is not a position"
    rows = rows_of(["e2e4", "e2e4"], [FENS[0], fen])
    played = legal_moves(FENS[0])[0]
    rows["move"][0] = played

    with pytest.raises(
        ScoringError, match=r"Row 1: the position cannot be read"
    ) as stopped:
        score_rows(Scripted([logits_at_rank(FENS[0], played, 0)] * 2), rows)

    assert fen not in str(stopped.value)
    assert stopped.value.__cause__ is None and stopped.value.__suppress_context__


def test_progress_lines_give_the_count_the_rate_and_the_time_left() -> None:
    played = [legal_moves(f)[0] for f in FENS]
    logits = [logits_at_rank(f, m, 0) for f, m in zip(FENS, played, strict=True)]
    times = iter([0.0, 1.0, 2.0, 3.0, 4.0])
    lines: list[str] = []
    progress = Progress(lines.append, "ours blitz", lambda: next(times), every=2.0)

    score_rows(Scripted(logits), rows_of(played), batch=2, progress=progress)

    assert lines == [
        "ours blitz: 4 of 8 positions, 2.0 per second, about 1 min left",
        "ours blitz: all 8 positions in 4 seconds",
    ]


def test_progress_after_a_resume_leaves_the_earlier_positions_out_of_the_rate() -> None:
    lines: list[str] = []
    progress = Progress(lines.append, "x", lambda: 2.0, every=1.0, before=6)

    report(progress, 8, 10, 0.0, 0.0)
    report(progress, 10, 10, 0.0, 0.0)

    assert lines == [
        "x: 8 of 10 positions, 1.0 per second, about 1 min left",
        "x: all 10 positions, the last 4 in 2 seconds",
    ]


def test_nothing_is_logged_without_progress_and_the_scores_do_not_change() -> None:
    played = [legal_moves(f)[0] for f in FENS[:3]]
    logits = [logits_at_rank(f, m, 1) for f, m in zip(FENS, played, strict=False)]
    lines: list[str] = []
    rows = rows_of(played, FENS[:3])

    plain = score_rows(Scripted(logits), rows)
    logged = score_rows(
        Scripted(logits), rows, progress=Progress(lines.append, "x", every=0.0)
    )

    assert plain.top3.tolist() == logged.top3.tolist() and lines


def test_positions_are_pooled_by_half_move_band_and_clock_band_in_band_order() -> None:
    scores = Scores(
        np.array([True, False, True, True, False, True]),
        np.array([True, True, True, False, False, True]),
        np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]),
    )

    by_half_move = banded(scores, [11, 20, 21, 35, 61, 100], HALF_MOVE_BANDS)
    by_clock = banded(scores, [30, 59.9, 60, 600, 5000, 120], CLOCK_BANDS)

    assert list(by_half_move) == ["11-20", "21-30", "31-40", "61+"]
    assert by_half_move["11-20"] == Metrics(2, 0.5, 1.0, 1.5)
    assert by_half_move["21-30"] == Metrics(1, 1.0, 1.0, 3.0)
    assert by_half_move["61+"] == Metrics(2, 0.5, 0.5, 5.5)
    assert list(by_clock) == ["30-59 s", "60-119 s", "120-299 s", "600+ s"]
    assert by_clock["600+ s"].n == 2 and by_clock["30-59 s"].n == 2


def test_no_positions_give_no_bands() -> None:
    empty = Scores(np.zeros(0, np.bool_), np.zeros(0, np.bool_), np.zeros(0))

    assert banded(empty, [], HALF_MOVE_BANDS) == {}
