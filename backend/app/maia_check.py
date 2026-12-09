import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import chess
import numpy as np

from app.human_moves import TOP_MOVES
from app.maia import Infer, open_model
from app.maia_encoding import encode, top_moves, vocabulary
from app.maia_files import NAMES, model_path

TOLERANCE = 1e-4


def _agrees(infer: Infer, position: dict[str, Any], name: str) -> bool:
    encoded = encode(chess.Board(position["fen"]))
    logits = infer(
        encoded.planes[None],
        np.array([position["self_bucket"]], dtype=np.int64),
        np.array([position["oppo_bucket"]], dtype=np.int64),
    )
    found = top_moves(encoded, logits[0], TOP_MOVES)
    wanted = position["top"][name]
    return len(found) == len(wanted) and all(
        move == known and abs(chance - known_chance) <= TOLERANCE
        for (move, chance), (known, known_chance) in zip(found, wanted, strict=True)
    )


def check(
    reference: dict[str, Any],
    folder: Path | None,
    opener: Callable[[Path], Infer] = open_model,
) -> list[str]:
    """What differs between the exported models, run through our own encoder, and the
    official PyTorch answers saved in the fixture: the same three moves in the same
    order, and chances within 1e-4.
    """
    vocabulary()
    problems = []
    for name in NAMES:
        infer = opener(model_path(name, folder))
        for number, position in enumerate(reference["positions"]):
            if not _agrees(infer, position, name):
                problems.append(f"{name} position {number}")
    return problems


def main(
    argv: Sequence[str],
    folder: Path | None = None,
    opener: Callable[[Path], Infer] = open_model,
) -> None:
    if len(argv) != 1:
        raise SystemExit("Usage: python -m app.maia_check FIXTURE.json")
    reference = json.loads(Path(argv[0]).read_text())
    problems = check(reference, folder, opener)
    if problems:
        raise SystemExit(f"The models do not agree with the fixture: {problems}")
    print(f"Both models: all positions agree ({len(reference['positions'])} each)")


if __name__ == "__main__":
    main(sys.argv[1:])
