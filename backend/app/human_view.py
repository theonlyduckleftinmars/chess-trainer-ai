import chess
from pydantic import BaseModel

from app import judging
from app.human_moves import HumanPly
from app.vocab import Site


class HumanMove(BaseModel):
    san: str
    uci: str
    pct: int


def group_for(site: Site, goal_rating: int) -> int:
    return judging.bucket(judging.lichess_rating(site, goal_rating))


def human_moves(
    board: chess.Board, ply: HumanPly | None, group: int | None
) -> list[HumanMove] | None:
    """The moves of one rating group as the page shows them, or None when there is
    nothing to show. A move that is not legal on the board is left out.
    """
    if ply is None or group is None:
        return None
    shown = []
    for uci, pct in ply.buckets[group]:
        try:
            move = board.parse_uci(uci)
        except ValueError:
            continue
        shown.append(HumanMove(san=board.san(move), uci=move.uci(), pct=pct))
    return shown or None
