from collections.abc import Sequence
from typing import Any

import chess
import numpy as np
from numpy.random import Generator
from numpy.typing import NDArray

from app import openings
from app.bot_rules import finished
from app.maia import UNTRAINED_HALF_MOVES, Infer
from app.maia_encoding import Encoded, encode, top_moves
from app.openings import Book

NUCLEUS = 0.95
BOOK_HALF_MOVES = UNTRAINED_HALF_MOVES


def choose(ranked: Sequence[tuple[str, float]], rng: Generator) -> str:
    """One move from those given with their weight, the heaviest first: sampled at
    temperature 1 from the heaviest that together hold 95% of the weight, so games
    differ but never use a move that is unlikely.
    """
    chances = np.array([chance for _, chance in ranked], dtype=np.float64)
    chances = chances / chances.sum()
    keep = int(np.searchsorted(np.cumsum(chances), NUCLEUS)) + 1
    weights = chances[:keep] / chances[:keep].sum()
    return ranked[int(rng.choice(keep, p=weights))][0]


def pick(encoded: Encoded, logits: NDArray[Any], rng: Generator) -> str:
    """One legal move, chosen from the model's chances for each."""
    return choose(top_moves(encoded, logits, encoded.legal.size), rng)


def model_move(
    infer: Infer, board: chess.Board, white_group: int, black_group: int, rng: Generator
) -> str:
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
    return pick(encoded, logits[0], rng)


def play(
    infer: Infer,
    white_group: int,
    black_group: int,
    seed: int,
    book: Book | None = None,
) -> list[str]:
    """The moves of one game between two groups of Maia-2, in UCI. The first 10
    half-moves, which Maia-2 never saw in training, walk the openings book, each move
    chosen by how many named lines of 10 or more half-moves pass through the position
    it makes, and a walk that finds none is over for good. Then each side asks the
    model for its own group against the other's. The same seed gives the same game on
    the same model.
    """
    rng = np.random.default_rng(seed)
    book = openings.book() if book is None else book
    board = chess.Board()
    walking = True
    while finished(board) is None:
        ranked = (
            book.book_moves(board)
            if walking and len(board.move_stack) < BOOK_HALF_MOVES
            else []
        )
        walking = bool(ranked)
        board.push_uci(
            choose(ranked, rng)
            if ranked
            else model_move(infer, board, white_group, black_group, rng)
        )
    return [played.uci() for played in board.move_stack]
