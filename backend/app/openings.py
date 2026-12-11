import re
from collections import Counter
from collections.abc import Iterable, Iterator
from functools import cache
from pathlib import Path
from typing import NamedTuple

import chess

from app.limits import MAX_OPENING_NAME
from app.vocab import Color, ExitBy

DATA = Path(__file__).parent / "openings_data"
FILES = ("a.tsv", "b.tsv", "c.tsv", "d.tsv", "e.tsv")
HEADER = "eco\tname\tpgn"
COLUMNS = 3
ECO = re.compile(r"[A-E][0-9]{2}")
MOVE_NUMBER = re.compile(r"[0-9]+\.")
OPENING_PLIES = 40
LONG_LINE_HALF_MOVES = 10


class BookError(Exception):
    pass


class Tag(NamedTuple):
    opening_eco: str | None
    opening_name: str | None
    book_exit_ply: int | None
    book_exit_by: ExitBy | None


class Line(NamedTuple):
    eco: str
    name: str
    keys: tuple[str, ...]


def position_key(board: chess.Board) -> str:
    return board.epd()


def family(name: str) -> str:
    return name.split(":", 1)[0]


def parse_line(eco: str, name: str, pgn: str) -> Line:
    if not ECO.fullmatch(eco):
        raise BookError("the ECO code is not a letter from A to E and two digits")
    if not 1 <= len(name) <= MAX_OPENING_NAME or not name.isprintable():
        raise BookError("the name is not 1 to 120 printable characters")
    if not pgn.isascii() or not pgn.isprintable():
        raise BookError("the moves are not plain printable text")
    board = chess.Board()
    keys = [position_key(board)]
    for token in pgn.split(" "):
        if MOVE_NUMBER.fullmatch(token):
            continue
        try:
            move = board.parse_san(token)
        except ValueError:
            raise BookError("a move is not legal") from None
        if not move:
            raise BookError("a move is not legal")
        board.push(move)
        keys.append(position_key(board))
    if len(keys) == 1:
        raise BookError("the line has no moves")
    return Line(eco, name, tuple(keys))


class Book:
    def __init__(self, lines: Iterable[Line]) -> None:
        positions: set[str] = {position_key(chess.Board())}
        continuing: set[str] = set()
        named: dict[str, tuple[str, str]] = {}
        through: Counter[str] = Counter()
        for line in lines:
            if line.keys[-1] in named:
                raise BookError(
                    f"two lines end on one position: {line.eco} {line.name}"
                )
            named[line.keys[-1]] = (line.eco, line.name)
            positions.update(line.keys)
            continuing.update(line.keys[:-1])
            if len(line.keys) > LONG_LINE_HALF_MOVES:
                through.update(set(line.keys))
        self._positions = frozenset(positions)
        self._continuing = frozenset(continuing)
        self._named = named
        self._through = through

    def book_moves(self, board: chess.Board) -> list[tuple[str, int]]:
        probe = board.copy(stack=False)
        found: list[tuple[str, int]] = []
        for move in board.legal_moves:
            probe.push(move)
            if weight := self._through[position_key(probe)]:
                found.append((move.uci(), weight))
            probe.pop()
        return sorted(found, key=lambda item: (-item[1], item[0]))

    def tag(self, moves: str, user_color: Color) -> Tag:
        board = chess.Board()
        plies = moves.split(" ")
        last, last_key = 0, position_key(board)
        opening: tuple[str, str] | None = None
        for ply, uci in enumerate(plies, start=1):
            move = board.parse_uci(uci)
            if not move:
                raise ValueError("a null move")
            board.push(move)
            key = position_key(board)
            if key in self._positions:
                last, last_key = ply, key
                if ply <= OPENING_PLIES and key in self._named:
                    opening = self._named[key]
        eco, name = opening or (None, None)
        if last == len(plies):
            return Tag(eco, name, None, None)
        exit_ply = last + 1
        if last_key not in self._continuing:
            return Tag(eco, name, exit_ply, None)
        mover = "white" if exit_ply % 2 == 1 else "black"
        return Tag(eco, name, exit_ply, "user" if mover == user_color else "opponent")


def _rows(directory: Path, file: str) -> Iterator[tuple[int, list[str]]]:
    try:
        text = (directory / file).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise BookError(f"{file} cannot be read: {type(error).__name__}") from None
    lines = text.split("\n")
    if lines.pop() != "" or lines[:1] != [HEADER]:
        raise BookError(f"{file} does not have the header {HEADER!r}")
    for number, line in enumerate(lines[1:], start=2):
        columns = line.split("\t")
        if len(columns) != COLUMNS:
            raise BookError(f"{file}, line {number}: not {COLUMNS} columns")
        yield number, columns


def load(directory: Path = DATA) -> Book:
    lines: list[Line] = []
    for file in FILES:
        for number, (eco, name, pgn) in _rows(directory, file):
            try:
                lines.append(parse_line(eco, name, pgn))
            except BookError as error:
                raise BookError(f"{file}, line {number}: {error}") from None
    return Book(lines)


@cache
def book() -> Book:
    return load()


def tag_game(moves: str, user_color: Color) -> Tag:
    return book().tag(moves, user_color)
