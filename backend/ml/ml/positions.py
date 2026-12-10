import functools
from typing import NamedTuple

from app.game_check import standard_game
from app.history_encoding import read_move
from app.maia_encoding import mirror_move, vocabulary
from ml.pgn import RawGame, clock_seconds
from ml.rows import history_fields
from ml.settings import FIRST_HALF_MOVE, MIN_CLOCK_SECONDS


class Position(NamedTuple):
    fen: str
    move: str
    half_move: int
    clock: float
    history: str
    history_captures: int


@functools.cache
def known_labels() -> frozenset[str]:
    return frozenset(vocabulary())


def label_known(uci: str, white_to_move: bool) -> bool:
    return (uci if white_to_move else mirror_move(uci)) in known_labels()


def extract(raw: RawGame) -> tuple[list[Position], list[Position]] | None:
    """The positions of White's side and of Black's side, or None when the game is
    refused. Nothing from the game's text is kept or reported on refusal.
    """
    try:
        text = b"".join(raw.headers + raw.movetext).decode()
    except UnicodeDecodeError:
        return None
    game = standard_game(text)
    if game is None:
        return None
    clocks = clock_seconds(b"".join(raw.movetext))
    moves = list(game.mainline_moves())
    if len(clocks) != len(moves):
        return None
    board = game.board()
    sides: tuple[list[Position], list[Position]] = ([], [])
    played: list[tuple[str, bool]] = []
    for ply, move in enumerate(moves):
        uci, captured = read_move(board, move)
        if (
            ply >= FIRST_HALF_MOVE - 1
            and clocks[ply - 2] >= MIN_CLOCK_SECONDS
            and clocks[ply - 1] >= MIN_CLOCK_SECONDS
        ):
            if not label_known(uci, board.turn):
                return None
            sides[ply % 2].append(
                Position(
                    board.fen(), uci, ply + 1, clocks[ply - 2], *history_fields(played)
                )
            )
        played.append((uci, captured))
        board.push(move)
    return sides
