import json
from pathlib import Path
from typing import Any

import chess
import numpy as np
import pytest
from numpy.typing import NDArray

from app import maia_check
from app.human_moves import TOP_MOVES
from app.maia import Infer, open_model
from app.maia_encoding import VOCABULARY_SIZE, encode, mirror_move, vocabulary
from app.maia_files import MODELS_DIR, NAMES, model_path

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "maia2_reference.json"
REFERENCE: dict[str, Any] = json.loads(FIXTURE_PATH.read_text())
INDEX = {move: n for n, move in enumerate(vocabulary())}


def answering(name: str) -> Infer:
    """A model that gives exactly the fixture's chances for each of its positions."""
    known = {}
    for position in REFERENCE["positions"]:
        encoded = encode(chess.Board(position["fen"]))
        logits = np.full(VOCABULARY_SIZE, -50.0, dtype=np.float32)
        top = position["top"][name]
        rest = 1 - sum(chance for _, chance in top)
        others = len(encoded.legal) - len(top)
        if others > 0:
            logits[encoded.legal] = np.log(max(rest, 1e-9) / others)
        for move, chance in top:
            seen = mirror_move(move) if encoded.mirrored else move
            logits[INDEX[seen]] = np.log(chance)
        key = (position["planes"], position["self_bucket"], position["oppo_bucket"])
        known[key] = logits

    def infer(
        boards: NDArray[np.float32],
        self_buckets: NDArray[np.int64],
        oppo_buckets: NDArray[np.int64],
    ) -> NDArray[np.float32]:
        packed = np.packbits(boards[0].reshape(-1).astype(np.uint8)).tobytes().hex()
        return known[(packed, int(self_buckets[0]), int(oppo_buckets[0]))][None]

    return infer


def opener_for(folder: Path) -> Any:
    def opener(path: Path) -> Infer:
        return answering(path.stem)

    return opener


def test_models_that_answer_as_the_fixture_do_pass(tmp_path: Path) -> None:
    assert maia_check.check(REFERENCE, tmp_path, opener_for(tmp_path)) == []


def test_a_model_that_ranks_a_different_move_first_is_reported(tmp_path: Path) -> None:
    good = answering("blitz")

    def opener(path: Path) -> Infer:
        if path.stem == "rapid":
            return answering("rapid")

        def wrong(*args: Any) -> NDArray[np.float32]:
            logits = good(*args).copy()
            order = np.argsort(-logits[0])
            logits[0, [order[0], order[1]]] = logits[0, [order[1], order[0]]]
            return logits

        return wrong

    problems = maia_check.check(REFERENCE, tmp_path, opener)

    assert problems
    assert {line.split()[0] for line in problems} == {"blitz"}
    with_a_choice = [p for p in REFERENCE["positions"] if len(p["legal"]) > 1]
    assert len(problems) == len(with_a_choice)


def test_a_chance_that_is_off_by_more_than_the_tolerance_is_reported(
    tmp_path: Path,
) -> None:
    good = answering("blitz")

    def off(*args: Any) -> NDArray[np.float32]:
        logits = good(*args).copy()
        logits[0, np.argmax(logits[0])] += 0.01
        return logits

    problems = maia_check.check(
        REFERENCE, tmp_path, lambda path: off if path.stem == "blitz" else good
    )

    assert any(line.startswith("blitz") for line in problems)


def test_the_check_asks_for_both_models_by_their_files(tmp_path: Path) -> None:
    asked: list[Path] = []

    def opener(path: Path) -> Infer:
        asked.append(path)
        return answering(path.stem)

    maia_check.check(REFERENCE, tmp_path, opener)

    assert asked == [model_path(name, tmp_path) for name in NAMES]


def test_the_command_passes_quietly_and_fails_with_the_number_of_bad_positions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    maia_check.main([str(FIXTURE_PATH)], tmp_path, opener_for(tmp_path))
    assert "all positions agree" in capsys.readouterr().out

    def uniform(*args: Any) -> NDArray[np.float32]:
        return np.zeros((1, VOCABULARY_SIZE), dtype=np.float32)

    with pytest.raises(SystemExit) as stopped:
        maia_check.main([str(FIXTURE_PATH)], tmp_path, lambda path: uniform)

    assert "do not agree" in str(stopped.value)


def test_the_command_needs_the_fixture_path() -> None:
    with pytest.raises(SystemExit, match="Usage"):
        maia_check.main([])


@pytest.mark.skipif(
    not all(model_path(name).is_file() for name in NAMES),
    reason="the exported models are not in this checkout",
)
def test_the_exported_onnx_models_agree_with_the_official_pytorch_ones() -> None:
    assert MODELS_DIR.is_dir()

    assert maia_check.check(REFERENCE, None, open_model) == []
    assert TOP_MOVES == 3
