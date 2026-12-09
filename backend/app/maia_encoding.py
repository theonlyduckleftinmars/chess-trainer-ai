import functools
import hashlib
from dataclasses import dataclass
from typing import Any

import chess
import numpy as np
from numpy.typing import NDArray

VOCABULARY_SIZE = 1880
VOCABULARY_SHA256 = "35df6667cd1fed1747a4b52b3f76a4662e7241c827d01980e14a88cd60cd4e40"
PLANES = 18
TURN, CASTLING, EN_PASSANT = 12, 13, 17
PROMOTIONS = "qrbn"


class VocabularyMismatch(Exception):
    pass


@dataclass(frozen=True)
class Encoded:
    """A position as Maia-2 reads it: always from the side to move, as White. `legal`
    holds the move list indexes of the legal moves, in the same mirrored view.
    """

    planes: NDArray[np.float32]
    legal: NDArray[np.intp]
    mirrored: bool


def _slides_and_jumps() -> list[str]:
    moves: list[str] = []
    for square in chess.SQUARES:
        for piece in (chess.QUEEN, chess.KNIGHT):
            board = chess.Board(None)
            board.set_piece_at(square, chess.Piece(piece, chess.WHITE))
            moves.extend(move.uci() for move in board.legal_moves)
    return moves


def _promotions() -> list[str]:
    moves: list[str] = []
    for index, file in enumerate("abcdefgh"):
        for target in (index, index - 1, index + 1):
            if 0 <= target < 8:
                moves.extend(f"{file}7{'abcdefgh'[target]}8{p}" for p in PROMOTIONS)
    return moves


@functools.cache
def vocabulary() -> list[str]:
    """Every move Maia-2 can name, in the order of its output. A different order would
    silently shuffle the model's answers, so the list is checked against its hash.
    """
    moves = _slides_and_jumps() + _promotions()
    digest = hashlib.sha256("\n".join(moves).encode()).hexdigest()
    if len(moves) != VOCABULARY_SIZE or digest != VOCABULARY_SHA256:
        raise VocabularyMismatch(f"{len(moves)} moves with sha256 {digest}")
    return moves


@functools.cache
def _index() -> dict[str, int]:
    return {move: n for n, move in enumerate(vocabulary())}


def mirror_move(uci: str) -> str:
    return f"{uci[0]}{9 - int(uci[1])}{uci[2]}{9 - int(uci[3])}{uci[4:]}"


def encode(board: chess.Board) -> Encoded:
    mirrored = board.turn == chess.BLACK
    seen = board.mirror() if mirrored else board
    planes = np.zeros((PLANES, 8, 8), dtype=np.float32)
    for color in (chess.WHITE, chess.BLACK):
        for piece in chess.PIECE_TYPES:
            for square in seen.pieces(piece, color):
                plane = piece - 1 + (0 if color == chess.WHITE else 6)
                planes[plane, square // 8, square % 8] = 1
    planes[TURN] = 1
    for offset, has in enumerate(
        (
            seen.has_kingside_castling_rights(chess.WHITE),
            seen.has_queenside_castling_rights(chess.WHITE),
            seen.has_kingside_castling_rights(chess.BLACK),
            seen.has_queenside_castling_rights(chess.BLACK),
        )
    ):
        planes[CASTLING + offset] = has
    if seen.ep_square is not None and seen.has_legal_en_passant():
        planes[EN_PASSANT, seen.ep_square // 8, seen.ep_square % 8] = 1
    index = _index()
    legal = np.array(sorted(index[move.uci()] for move in seen.legal_moves), np.intp)
    return Encoded(planes, legal, mirrored)


def top_moves(
    encoded: Encoded, logits: NDArray[Any], count: int
) -> list[tuple[str, float]]:
    """The `count` likeliest legal moves with their chance, from the model's output for
    every move in the list, written as moves on the real board.
    """
    if encoded.legal.size == 0:
        raise ValueError("The position has no legal moves")
    scores = logits[encoded.legal].astype(np.float64)
    weights = np.exp(scores - scores.max())
    chances = weights / weights.sum()
    best = np.argsort(-chances, kind="stable")[:count]
    moves = vocabulary()
    found = [(moves[encoded.legal[n]], float(chances[n])) for n in best]
    return [(mirror_move(m) if encoded.mirrored else m, p) for m, p in found]
