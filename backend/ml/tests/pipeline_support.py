import hashlib
import io
import json
import re
from collections.abc import Callable
from pathlib import Path

import chess
import zstandard

from app.game_check import standard_game
from ml.lichess import ByteSource, Source
from ml.pgn import clock_seconds

FIXTURES = Path(__file__).parent / "fixtures"


def sample_games() -> list[str]:
    games: list[str] = json.loads((FIXTURES / "sample_games.json").read_text())["games"]
    return games


def header(game: str, tag: str) -> str:
    found = re.search(rf'^\[{tag} "([^"]*)"\]$', game, re.M)
    assert found is not None
    return found.group(1)


def with_tag(game: str, tag: str, value: str | None) -> str:
    kept = re.sub(rf'^\[{tag} "[^"]*"\]\n', "", game, flags=re.M)
    if value is None:
        return kept
    return kept.replace("\n\n", f'\n[{tag} "{value}"]\n\n', 1)


def with_id(game: str, number: int) -> str:
    return re.sub(r"(?<=/game/)\w{8}", f"g{number:07d}", game, count=1)


def zstd_frames(text: str | bytes, frames: int = 1) -> bytes:
    data = text.encode() if isinstance(text, str) else text
    cut = len(data) // frames
    pieces = [data[i * cut : (i + 1) * cut] for i in range(frames - 1)]
    pieces.append(data[(frames - 1) * cut :])
    compressor = zstandard.ZstdCompressor()
    return b"".join(compressor.compress(piece) for piece in pieces)


def moves_of(game: str) -> list[str]:
    parsed = standard_game(game)
    assert parsed is not None
    return [move.uci() for move in parsed.mainline_moves()]


FEATURE_SAN = (
    "g4 h5 gxh5 Nf6 h6 Ne4 hxg7 Nc6 gxh8=Q e5 d4 d5 Nc3 Bg4 f3 Bd7 dxe5 f5 exf6 Nxf6 "
    "Nh3 Qe7 Bg2 O-O-O O-O Nxe5 Qxf6 Qxf6"
)


def feature_moves() -> list[str]:
    """A game with a capturing promotion, en passant, and castling on both wings."""
    board = chess.Board()
    played = []
    for san in FEATURE_SAN.split():
        move = board.parse_san(san)
        played.append(move.uci())
        board.push(move)
    return played


def history_of(moves: list[str], half_move: int) -> tuple[str, int]:
    """The 8 moves before a position and their capture bits, by counting pieces, a
    check that does not use the code under test.
    """
    board = chess.Board()
    captured = []
    for uci in moves[: half_move - 1]:
        before = len(board.piece_map())
        board.push_uci(uci)
        captured.append(len(board.piece_map()) < before)
    first = half_move - 9
    return (
        " ".join(moves[first : half_move - 1]),
        sum(c << bit for bit, c in enumerate(captured[first:])),
    )


def replayed_fen(moves: list[str], half_move: int, history: str) -> str:
    """The position reached by playing the history on the board 8 half-moves earlier."""
    board = chess.Board()
    for uci in moves[: half_move - 9]:
        board.push_uci(uci)
    for uci in history.split():
        board.push_uci(uci)
    return board.fen()


def clocks_of(game: str) -> list[float]:
    return clock_seconds(game.split("\n\n", 1)[1].encode())


def rebuilt(game: str, moves: list[str], clocks: list[float]) -> str:
    """The game's header lines with these moves and clocks as its movetext."""
    board = chess.Board()
    parts = []
    for ply, (uci, seconds) in enumerate(zip(moves, clocks, strict=True)):
        move = chess.Move.from_uci(uci)
        number = f"{ply // 2 + 1}." if ply % 2 == 0 else f"{ply // 2 + 1}..."
        parts.append(f"{number} {board.san(move)} {{ [%clk {clock_text(seconds)}] }}")
        board.push(move)
    head = game.split("\n\n", 1)[0]
    return f"{head}\n\n{' '.join(parts)} {header(game, 'Result')}\n\n"


def clock_text(seconds: float) -> str:
    minutes, whole = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{whole:02d}"


def many_games(count: int) -> str:
    base = sample_games()
    return "".join(with_id(base[n % len(base)], n) for n in range(count))


def served(text: str, frames: int = 2) -> tuple[Callable[[], ByteSource], Source]:
    return served_blob(zstd_frames(text, frames))


def served_blob(blob: bytes) -> tuple[Callable[[], ByteSource], Source]:
    source = Source(
        "2026-11",
        "https://example.invalid/games.pgn.zst",
        len(blob),
        hashlib.sha256(blob).hexdigest(),
    )
    return (lambda: io.BytesIO(blob)), source


def cut(opener: Callable[[], ByteSource], fraction: float) -> Callable[[], ByteSource]:
    """The same stream, closed early by the server."""
    blob = opener().read()
    return lambda: io.BytesIO(blob[: int(len(blob) * fraction)])


class LineSpy(io.StringIO):
    """A stdout that counts finished lines not flushed before the next write."""

    def __init__(self) -> None:
        super().__init__()
        self.after_line = False
        self.late = 0

    def write(self, text: str) -> int:
        self.late += self.after_line
        self.after_line = text.endswith("\n")
        return super().write(text)

    def flush(self) -> None:
        self.after_line = False
        super().flush()

    @property
    def unflushed_lines(self) -> int:
        return self.late + self.after_line
