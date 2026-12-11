import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from app.game_check import standard_game, uci_moves
from app.limits import MAX_RATING, MIN_RATING
from app.vocab import TimeClass
from scripts.reference_config import (
    EXCLUDED_TITLES,
    GROUP_EDGES,
    MIN_HALF_MOVES,
    SEED,
    TERMINATIONS,
    TIME_CLASSES,
)

HEADER = re.compile(r'^\[(\w+) "(.{0,200})"\]$')
TIME_CONTROL = re.compile(r"^(\d{1,5})\+(\d{1,3})$")
ULTRABULLET_SECONDS = 30
BULLET_SECONDS = 180
BLITZ_SECONDS = 480
RAPID_SECONDS = 1500
HEADER_LINES = 40

Cell = tuple[int, TimeClass]


@dataclass(frozen=True)
class Sampled:
    key: str
    group: int
    time_class: TimeClass
    moves: tuple[str, ...]
    drawn: bool


def headers(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in text.split("\n", HEADER_LINES)[:HEADER_LINES]:
        match = HEADER.match(line)
        if match is not None:
            found[match.group(1)] = match.group(2)
        elif found:
            break
    return found


def group_of(rating: int) -> int | None:
    if not GROUP_EDGES[0] <= rating < GROUP_EDGES[-1]:
        return None
    return max(edge for edge in GROUP_EDGES if edge <= rating)


def _rating(value: str | None) -> int | None:
    if value is None or not value.isascii() or not value.isdigit():
        return None
    number = int(value)
    return number if MIN_RATING <= number <= MAX_RATING else None


def time_class_of(control: str | None) -> TimeClass | None:
    """Lichess's own classes, from the clock: the base time plus 40 increments. The
    file's event names are not used, because older files name them differently.
    """
    match = TIME_CONTROL.match(control or "")
    if match is None:
        return None
    estimated = int(match.group(1)) + 40 * int(match.group(2))
    if estimated < ULTRABULLET_SECONDS:
        return None
    if estimated < BULLET_SECONDS:
        return "bullet"
    if estimated < BLITZ_SECONDS:
        return "blitz"
    return "rapid" if estimated < RAPID_SECONDS else "classical"


def cell_of(found: Mapping[str, str]) -> Cell | None:
    """The group and time class of a game that both players' ratings and the event
    place in one cell, or None for a game the reference does not use.
    """
    white, black = _rating(found.get("WhiteElo")), _rating(found.get("BlackElo"))
    time_class = time_class_of(found.get("TimeControl"))
    if (
        white is None
        or black is None
        or time_class is None
        or found.get("Termination") not in TERMINATIONS
        or found.get("WhiteTitle") in EXCLUDED_TITLES
        or found.get("BlackTitle") in EXCLUDED_TITLES
    ):
        return None
    group = group_of(white)
    if group is None or group != group_of(black):
        return None
    return (group, time_class)


def game_key(found: Mapping[str, str], seed: int = SEED) -> str | None:
    site = found.get("Site", "")
    return hashlib.sha256(f"{seed}:{site}".encode()).hexdigest() if site else None


def sample(
    games: Iterable[str],
    per_cell: int,
    groups: frozenset[int],
    time_classes: frozenset[TimeClass],
    seed: int = SEED,
) -> list[Sampled]:
    """For every wanted cell, the `per_cell` games with the smallest keys, where a
    game's key is a hash of the seed and its own id. The pick does not depend on the
    order of the file or on which other cells are wanted, and a smaller sample is the
    start of a larger one. A game is checked with `standard_game` only when it would
    be kept, and one that fails is as if it was never in the file.
    """
    kept: dict[Cell, list[Sampled]] = defaultdict(list)
    for text in games:
        found = headers(text)
        cell = cell_of(found)
        key = game_key(found, seed)
        if cell is None or key is None:
            continue
        if cell[0] not in groups or cell[1] not in time_classes:
            continue
        mine = kept[cell]
        if len(mine) >= per_cell and key > mine[-1].key:
            continue
        game = standard_game(text)
        if game is None:
            continue
        moves = tuple(uci_moves(game).split(" "))
        if len(moves) < MIN_HALF_MOVES:
            continue
        drawn = found.get("Result") == "1/2-1/2"
        mine.append(Sampled(key, cell[0], cell[1], moves, drawn))
        mine.sort(key=lambda item: item.key)
        del mine[per_cell:]
    return sorted(
        (item for cell in kept.values() for item in cell),
        key=lambda item: (item.group, TIME_CLASSES.index(item.time_class), item.key),
    )
