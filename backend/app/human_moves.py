from typing import Annotated, Literal

from annotated_types import Len
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from app.evals import UCI_MOVE
from app.judging import MAIA_BUCKETS
from app.limits import MAX_HALF_MOVES
from app.vocab import TimeClass

MAX_PLIES = MAX_HALF_MOVES // 2
TOP_MOVES = 3
ModelName = Literal["blitz", "rapid"]

Uci = Annotated[str, StringConstraints(pattern=UCI_MOVE)]
Percent = Annotated[int, Field(ge=0, le=100)]
Pick = Annotated[tuple[Uci, Percent], Field(strict=False)]
Picks = Annotated[list[Pick], Len(max_length=TOP_MOVES)]


class HumanPly(BaseModel):
    """What players of each of Maia-2's rating groups most often play in the position
    before the user's move `ply` (counted from 1): up to three moves with their chance
    in whole percent, for each of the 11 groups, lowest first.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    ply: Annotated[int, Field(ge=1, le=MAX_HALF_MOVES)]
    buckets: Annotated[
        list[Picks], Len(min_length=MAIA_BUCKETS, max_length=MAIA_BUCKETS)
    ]


HUMAN_MOVES = TypeAdapter(Annotated[list[HumanPly], Len(max_length=MAX_PLIES)])


def model_name(time_class: TimeClass) -> ModelName:
    return "blitz" if time_class in ("bullet", "blitz") else "rapid"
