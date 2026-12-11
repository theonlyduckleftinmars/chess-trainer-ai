from typing import Annotated, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.limits import MAX_RATING, MIN_RATING
from app.site_http import BadResponse
from app.vocab import TimeClass

Rating = Annotated[int, Field(strict=True, ge=MIN_RATING, le=MAX_RATING)]
LICHESS_PERFS: tuple[TimeClass, ...] = (
    "bullet",
    "blitz",
    "rapid",
    "classical",
    "correspondence",
)
CHESSCOM_MODES: dict[str, TimeClass] = {
    "chess_bullet": "bullet",
    "chess_blitz": "blitz",
    "chess_rapid": "rapid",
    "chess_daily": "correspondence",
}


class SiteRating(NamedTuple):
    time_class: TimeClass
    rating: int
    provisional: bool


class _LichessPerf(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    games: int = Field(ge=1)
    rating: Rating
    prov: bool = False


class _ChessComLast(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    rating: Rating


class _ChessComMode(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    last: _ChessComLast


def _mapping(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise BadResponse
    return value


def lichess_ratings(payload: object) -> list[SiteRating]:
    perfs = _mapping(_mapping(payload).get("perfs"))
    found: list[SiteRating] = []
    for time_class in LICHESS_PERFS:
        try:
            perf = _LichessPerf.model_validate(perfs.get(time_class))
        except ValidationError:
            continue
        found.append(SiteRating(time_class, perf.rating, perf.prov))
    return found


def chesscom_ratings(payload: object) -> list[SiteRating]:
    modes = _mapping(payload)
    found: list[SiteRating] = []
    for name, time_class in CHESSCOM_MODES.items():
        try:
            mode = _ChessComMode.model_validate(modes.get(name))
        except ValidationError:
            continue
        found.append(SiteRating(time_class, mode.last.rating, False))
    return found
