from typing import Annotated, Literal, Self

import chess
from pydantic import (
    BaseModel,
    ConfigDict,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

UCI_MOVE = r"^[a-h][1-8][a-h][1-8][qrbn]?$"


class Position(BaseModel):
    """What the engine said about one position, from White's side: a score in
    centipawns or moves to mate (positive when White mates), and its best move. A
    position with no legal moves, or a drawn one, has no score and says how it ended.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    cp: int | None = None
    mate: int | None = None
    best: Annotated[str, StringConstraints(pattern=UCI_MOVE)] | None = None
    end: Literal["checkmate", "draw"] | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        scored = (
            self.end is None
            and (self.cp is None) != (self.mate is None)
            and self.mate != 0
            and self.best is not None
        )
        finished = self.end is not None and (self.cp, self.mate, self.best) == (
            None,
            None,
            None,
        )
        if not (scored or finished):
            raise ValueError("must be a score with a best move, or an ending")
        return self

    def best_move(self, board: chess.Board) -> chess.Move | None:
        """The best move as a legal move on `board`, with castling in its usual form,
        or None when there is none or it does not fit the position.
        """
        if self.best is None:
            return None
        try:
            return board.parse_uci(self.best) or None
        except ValueError:
            return None


EVALS = TypeAdapter(list[Position])
