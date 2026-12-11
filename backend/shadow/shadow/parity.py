import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import chess
import torch

from app.maia_encoding import encode, top_moves
from shadow import BACKEND, weights
from shadow.maia2 import load_model, move_logits
from shadow.maia2_model import MAIA2Model

FIXTURE = BACKEND / "tests" / "fixtures" / "maia2_reference.json"
TOP = 3
TOLERANCE = 1e-4
THREADS = 2


def _agrees(model: MAIA2Model, position: dict[str, Any], name: str) -> bool:
    encoded = encode(chess.Board(position["fen"]))
    logits = move_logits(
        model, encoded.planes, position["self_bucket"], position["oppo_bucket"]
    )
    found = top_moves(encoded, logits, TOP)
    wanted = position["top"][name]
    return len(found) == len(wanted) and all(
        move == known and abs(chance - known_chance) <= TOLERANCE
        for (move, chance), (known, known_chance) in zip(found, wanted, strict=True)
    )


def check(model: MAIA2Model, reference: dict[str, Any], name: str) -> list[str]:
    """What differs between the model and the official PyTorch answers saved in the
    fixture: the same three moves in the same order, and chances within 1e-4.
    """
    return [
        f"{name} position {number}"
        for number, position in enumerate(reference["positions"])
        if not _agrees(model, position, name)
    ]


def verify(folder: Path, reference: dict[str, Any]) -> list[str]:
    problems = []
    for name, path in weights.verified(folder).items():
        problems += check(load_model(path), reference, name)
    return problems


def require_agreement(folder: Path) -> int:
    reference = json.loads(FIXTURE.read_text())
    problems = verify(folder, reference)
    if problems:
        raise SystemExit(
            f"The vendored model does not agree with the fixture: {problems}"
        )
    return len(reference["positions"])


def main(argv: Sequence[str]) -> None:
    if len(argv) != 1:
        raise SystemExit("Usage: python -m shadow.parity WEIGHTS_FOLDER")
    torch.set_num_threads(THREADS)
    count = require_agreement(Path(argv[0]))
    print(f"Both models: all positions agree ({count} each)")


if __name__ == "__main__":
    main(sys.argv[1:])
