from collections import Counter, defaultdict
from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.deps import UserId, UserSession
from app.envelope import Envelope, ok
from app.limits import REPERTOIRE_GAMES, REPERTOIRE_ROWS
from app.models import Game
from app.openings import family
from app.vocab import Color, Site, TimeClass

router = APIRouter(prefix="/repertoire")

COLORS: tuple[Color, ...] = ("white", "black")


class OpeningRow(BaseModel):
    opening: str
    games: int
    wins: int
    draws: int
    losses: int
    win_rate: float
    left_book_first: float | None
    average_exit_ply: float | None


class LeftOut(BaseModel):
    white: int
    black: int


class Repertoire(BaseModel):
    white: list[OpeningRow]
    black: list[OpeningRow]
    left_out: LeftOut
    untagged_games: int


def _row(opening: str, games: Sequence[Any]) -> OpeningRow:
    results = Counter(game.result for game in games)
    players = [game.book_exit_by for game in games if game.book_exit_by is not None]
    plies = [game.book_exit_ply for game in games if game.book_exit_ply is not None]
    return OpeningRow(
        opening=opening,
        games=len(games),
        wins=results["win"],
        draws=results["draw"],
        losses=results["loss"],
        win_rate=round(results["win"] / len(games), 3),
        left_book_first=round(players.count("user") / len(players), 3)
        if players
        else None,
        average_exit_ply=round(sum(plies) / len(plies), 1) if plies else None,
    )


def build(games: Sequence[Any]) -> Repertoire:
    grouped: dict[tuple[str, str], list[Any]] = defaultdict(list)
    untagged = 0
    for game in games:
        if game.opening_name is None:
            untagged += 1
        else:
            grouped[(game.user_color, family(game.opening_name))].append(game)
    ranked = {
        color: sorted(
            (_row(name, found) for (c, name), found in grouped.items() if c == color),
            key=lambda row: (-row.games, row.opening),
        )
        for color in COLORS
    }
    return Repertoire(
        white=ranked["white"][:REPERTOIRE_ROWS],
        black=ranked["black"][:REPERTOIRE_ROWS],
        left_out=LeftOut(
            white=max(0, len(ranked["white"]) - REPERTOIRE_ROWS),
            black=max(0, len(ranked["black"]) - REPERTOIRE_ROWS),
        ),
        untagged_games=untagged,
    )


@router.get("")
def get_repertoire(
    user_id: UserId,
    session: UserSession,
    site: Site | None = None,
    time_class: TimeClass | None = None,
) -> Envelope[Repertoire]:
    equal = [
        column == value
        for column, value in ((Game.site, site), (Game.time_class, time_class))
        if value is not None
    ]
    rows = session.execute(
        select(
            Game.user_color,
            Game.result,
            Game.opening_name,
            Game.book_exit_ply,
            Game.book_exit_by,
        )
        .where(Game.user_id == user_id, *equal)
        .order_by(Game.played_at.desc(), Game.id.desc())
        .limit(REPERTOIRE_GAMES)
    ).all()
    return ok(build(rows))
