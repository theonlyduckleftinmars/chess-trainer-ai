import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chess
import numpy as np
from numpy.typing import NDArray

from app.maia_encoding import Encoded, encode, top_moves
from ml.onnx_runtime import Infer

TOLERANCE = 1e-4
TOP = 3

Top = list[tuple[str, float]]


class FixtureError(Exception):
    pass


def load(path: Path) -> list[dict[str, Any]]:
    """The positions of the Maia-2 fixture: a FEN, both rating groups and, for each
    time class, the three likeliest moves with their chances from the official model.
    """
    try:
        positions: list[dict[str, Any]] = json.loads(path.read_text())["positions"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise FixtureError("The Maia-2 fixture cannot be read") from error
    if not positions:
        raise FixtureError("The Maia-2 fixture has no positions")
    return positions


class Inputs:
    def __init__(self, positions: Sequence[dict[str, Any]]) -> None:
        self.encoded: list[Encoded] = [encode(chess.Board(p["fen"])) for p in positions]
        self.boards: NDArray[np.float32] = np.stack([e.planes for e in self.encoded])
        self.elo_self = np.array([p["self_bucket"] for p in positions], np.int64)
        self.elo_oppo = np.array([p["oppo_bucket"] for p in positions], np.int64)

    def tops(self, logits: NDArray[np.float32]) -> list[Top]:
        return [
            top_moves(found, row, TOP)
            for found, row in zip(self.encoded, logits, strict=True)
        ]


def agree(found: Top, wanted: Top) -> bool:
    return len(found) == len(wanted) and all(
        move == known and abs(chance - known_chance) <= TOLERANCE
        for (move, chance), (known, known_chance) in zip(found, wanted, strict=True)
    )


def disagreements(found: Sequence[Top], wanted: Sequence[Top]) -> list[int]:
    return [
        n for n, (a, b) in enumerate(zip(found, wanted, strict=True)) if not agree(a, b)
    ]


def mismatches(
    models: Mapping[str, Infer], positions: Sequence[dict[str, Any]]
) -> list[str]:
    """Where each model's top three moves and chances differ from the fixture's."""
    inputs = Inputs(positions)
    problems = []
    for name, infer in models.items():
        found = inputs.tops(infer(inputs.boards, inputs.elo_self, inputs.elo_oppo))
        wanted = [p["top"][name] for p in positions]
        problems += [f"{name} position {n}" for n in disagreements(found, wanted)]
    return problems
