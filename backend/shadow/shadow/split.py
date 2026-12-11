from dataclasses import dataclass

from shadow.export import Game

HELD_OUT_PERCENT = 20
INNER_PERCENT = 10


@dataclass(frozen=True)
class Split:
    train: tuple[Game, ...]
    inner: tuple[Game, ...]
    held_out: tuple[Game, ...]


def split_games(games: tuple[Game, ...]) -> Split:
    """By date: the newest 20% are held out, the newest 10% of the rest are inner
    validation, and the rest train.
    """
    ordered = sorted(games, key=lambda game: (game.played_at, game.key))
    cut = len(ordered) - len(ordered) * HELD_OUT_PERCENT // 100
    rest, held_out = ordered[:cut], ordered[cut:]
    inner_from = len(rest) - len(rest) * INNER_PERCENT // 100
    return Split(tuple(rest[:inner_from]), tuple(rest[inner_from:]), tuple(held_out))
