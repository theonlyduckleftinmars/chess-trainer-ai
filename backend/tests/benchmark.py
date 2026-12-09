import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.evals import EVALS, Position

FIXTURE = Path(__file__).parent / "fixtures" / "benchmark_games.json"


@dataclass(frozen=True)
class BenchmarkGame:
    moves: list[str]
    white_rating: int
    black_rating: int
    time_class: str
    result: str
    evals: list[Position]


def raw() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE.read_text())
    return data


def games() -> list[BenchmarkGame]:
    return [
        BenchmarkGame(
            moves=game["moves"].split(" "),
            white_rating=game["white_rating"],
            black_rating=game["black_rating"],
            time_class=game["time_class"],
            result=game["result"],
            evals=EVALS.validate_python(game["evals"]),
        )
        for game in raw()["games"]
    ]
