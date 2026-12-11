from typing import Any

import chess
import numpy as np
from numpy.random import Generator
from numpy.typing import NDArray

from app.bot_rules import finished
from app.maia import Infer
from app.maia_encoding import Encoded, encode, top_moves

NUCLEUS = 0.95


def pick(encoded: Encoded, logits: NDArray[Any], rng: Generator) -> str:
    """One legal move, sampled at temperature 1 from the likeliest moves that together
    hold 95% of the chance, so games differ but never use a move the model finds
    unlikely.
    """
    ranked = top_moves(encoded, logits, encoded.legal.size)
    chances = np.array([chance for _, chance in ranked])
    keep = int(np.searchsorted(np.cumsum(chances), NUCLEUS)) + 1
    weights = chances[:keep] / chances[:keep].sum()
    return ranked[int(rng.choice(keep, p=weights))][0]


def play(infer: Infer, white_group: int, black_group: int, seed: int) -> list[str]:
    """The moves of one game between two groups of Maia-2, in UCI. Each side asks the
    model for its own group against the other's, and the same seed gives the same game
    on the same model.
    """
    rng = np.random.default_rng(seed)
    board = chess.Board()
    moves: list[str] = []
    while finished(board) is None:
        encoded = encode(board)
        own, other = (
            (white_group, black_group)
            if board.turn == chess.WHITE
            else (black_group, white_group)
        )
        logits = infer(
            encoded.planes[None],
            np.array([own], dtype=np.int64),
            np.array([other], dtype=np.int64),
        )
        moves.append(pick(encoded, logits[0], rng))
        board.push_uci(moves[-1])
    return moves
