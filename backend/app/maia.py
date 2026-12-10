import os
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import chess
import numpy as np
from numpy.typing import NDArray
from rq.timeouts import JobTimeoutException

from app import judging
from app.evals import Position
from app.human_moves import TOP_MOVES, HumanPly, model_name
from app.logs import PROBLEMS, describe_error
from app.maia_encoding import encode, top_moves
from app.maia_files import model_path
from app.vocab import Color, Site, TimeClass

MAIA_SECONDS = 30
UNTRAINED_HALF_MOVES = 10
PERCENT = 100

Infer = Callable[
    [NDArray[np.float32], NDArray[np.int64], NDArray[np.int64]], NDArray[np.float32]
]


def open_model(path: Path) -> Infer:
    """The one place that touches ONNX Runtime. One thread, no spinning, because the
    worker forks for every job and spinning threads would fight over the CPU. ONNX
    Runtime 1.32 sends usage events to Microsoft on Linux unless told not to before it
    is imported.
    """
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    import onnxruntime as ort

    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.add_session_config_entry("session.inter_op.allow_spinning", "0")
    session = ort.InferenceSession(
        str(path), options, providers=["CPUExecutionProvider"]
    )

    def infer(
        boards: NDArray[np.float32],
        self_buckets: NDArray[np.int64],
        oppo_buckets: NDArray[np.int64],
    ) -> NDArray[np.float32]:
        (logits,) = session.run(
            ["logits"],
            {"boards": boards, "elo_self": self_buckets, "elo_oppo": oppo_buckets},
        )
        return np.asarray(logits, dtype=np.float32)

    return infer


def _groups(
    board: chess.Board, opponent_bucket: int, infer: Infer
) -> list[list[tuple[str, int]]]:
    encoded = encode(board)
    groups = judging.MAIA_BUCKETS
    logits = infer(
        np.repeat(encoded.planes[None], groups, axis=0),
        np.arange(groups, dtype=np.int64),
        np.full(groups, opponent_bucket, dtype=np.int64),
    )
    return [
        [
            (move, round(chance * PERCENT))
            for move, chance in top_moves(encoded, row, TOP_MOVES)
        ]
        for row in logits
    ]


def human_plies(
    moves: Sequence[str],
    plies: Sequence[int],
    opponent_bucket: int,
    infer: Infer,
    deadline: float,
    clock: Callable[[], float] = time.monotonic,
) -> list[HumanPly]:
    """The line for each wanted move of the game, in order. A failure or the time limit
    ends the work and keeps what is done, because the review is worth more than this.
    """
    wanted = set(plies)
    found: list[HumanPly] = []
    board = chess.Board()
    try:
        for half_move, uci in enumerate(moves, start=1):
            if half_move in wanted:
                if clock() >= deadline:
                    PROBLEMS.warning("maia stopped at its time limit")
                    break
                groups = _groups(board, opponent_bucket, infer)
                found.append(HumanPly(ply=half_move, buckets=groups))
            board.push_uci(uci)
    except JobTimeoutException:
        raise
    except Exception as error:
        PROBLEMS.error("maia failed %s", describe_error(error))
    return found


def human_moves(
    moves: Sequence[str],
    positions: Sequence[Position],
    color: Color,
    site: Site,
    time_class: TimeClass,
    opponent_rating: int,
    *,
    folder: Path | None = None,
    opener: Callable[[Path], Infer] = open_model,
) -> list[HumanPly]:
    """What players of every rating group would play instead of each of the user's
    moves that cost enough at the most sensitive cutoffs, a superset of every other.
    Maia-2 never saw the first 10 half-moves of a game in training and its answers
    there are unreliable, so they get no line.
    """
    deadline = time.monotonic() + MAIA_SECONDS
    flagged = [
        flag
        for flag in judging.judge(positions, moves, color, judging.HIGH)
        if flag.half_move > UNTRAINED_HALF_MOVES
    ]
    if not flagged:
        return []
    path = model_path(model_name(time_class), folder)
    if not path.is_file():
        PROBLEMS.warning("maia model file is missing")
        return []
    opponent_bucket = judging.bucket(judging.lichess_rating(site, opponent_rating))
    return human_plies(
        moves,
        [flag.half_move for flag in flagged],
        opponent_bucket,
        opener(path),
        deadline,
    )
