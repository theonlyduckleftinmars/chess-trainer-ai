import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from numpy.typing import NDArray

from app.maia_encoding import VOCABULARY_SIZE, mirror_move, vocabulary
from ml.fixture import (
    TOLERANCE,
    FixtureError,
    Inputs,
    agree,
    disagreements,
    load,
    mismatches,
)
from ml.onnx_runtime import open_model
from tests.eval_support import BACKEND, FIXTURE_PATH, REFERENCE

POSITIONS = REFERENCE["positions"]
MODELS = BACKEND / "models"


def test_the_fixture_has_61_positions_with_both_models_top_three() -> None:
    positions = load(FIXTURE_PATH)

    assert len(positions) == 61
    assert all(
        1 <= len(p["top"][name]) <= 3 for p in positions for name in ("blitz", "rapid")
    )


def test_a_fixture_that_cannot_be_read_or_is_empty_is_refused(tmp_path: Path) -> None:
    for text in ("nope", "{}", '{"positions": []}'):
        (tmp_path / "f.json").write_text(text)
        with pytest.raises(FixtureError):
            load(tmp_path / "f.json")
    with pytest.raises(FixtureError):
        load(tmp_path / "missing.json")


def test_chances_match_within_the_tolerance_and_not_beyond() -> None:
    wanted = [("e2e4", 0.30), ("d2d4", 0.20), ("g1f3", 0.10)]

    assert agree(wanted, wanted)
    assert agree([("e2e4", 0.30 + TOLERANCE / 2), *wanted[1:]], wanted)
    assert not agree([("e2e4", 0.30 + 2 * TOLERANCE), *wanted[1:]], wanted)
    assert not agree([wanted[1], wanted[0], wanted[2]], wanted)
    assert not agree(wanted[:2], wanted)


def test_disagreements_name_the_positions_that_differ() -> None:
    same = [("e2e4", 0.5)]

    assert disagreements([same, [("d2d4", 0.5)], same], [same, same, same]) == [1]


def answering_as_the_fixture(name: str) -> Any:
    """A model that gives each fixture position exactly the official top three."""
    inputs = Inputs(POSITIONS)
    where = {m: n for n, m in enumerate(vocabulary())}
    keys = {
        (inputs.boards[n].tobytes(), p["self_bucket"], p["oppo_bucket"]): n
        for n, p in enumerate(POSITIONS)
    }

    def infer(
        boards: NDArray[np.float32],
        mine: NDArray[np.int64],
        theirs: NDArray[np.int64],
    ) -> NDArray[np.float32]:
        out = np.full((len(boards), VOCABULARY_SIZE), -50.0, np.float32)
        for row, board in enumerate(boards):
            number = keys[(board.tobytes(), int(mine[row]), int(theirs[row]))]
            encoded = inputs.encoded[number]
            top = POSITIONS[number]["top"][name]
            rest = max(1 - sum(c for _, c in top), 1e-9)
            others = max(len(encoded.legal) - len(top), 1)
            out[row, encoded.legal] = np.log(rest / others)
            for move, chance in top:
                seen = mirror_move(move) if encoded.mirrored else move
                out[row, where[seen]] = np.log(chance)
        return out

    return infer


def test_models_that_answer_as_the_fixture_have_no_mismatches() -> None:
    models = {n: answering_as_the_fixture(n) for n in ("blitz", "rapid")}

    assert mismatches(models, POSITIONS) == []


def test_a_model_that_answers_otherwise_is_listed_by_name_and_position() -> None:
    def uniform(boards: Any, *_: Any) -> NDArray[np.float32]:
        return np.zeros((len(boards), VOCABULARY_SIZE), np.float32)

    found = mismatches({"blitz": uniform}, POSITIONS)

    assert found and all(line.startswith("blitz position ") for line in found)


def test_the_fixture_file_can_be_written_back_and_read(tmp_path: Path) -> None:
    path = tmp_path / "f.json"
    path.write_text(json.dumps({"positions": POSITIONS[:2]}))

    assert len(load(path)) == 2


@pytest.mark.skipif(
    not all((MODELS / f"{n}.onnx").is_file() for n in ("blitz", "rapid")),
    reason="the exported Maia-2 models are not in this checkout",
)
def test_the_official_maia2_files_pass_this_gate_too() -> None:
    models = {n: open_model(MODELS / f"{n}.onnx") for n in ("blitz", "rapid")}

    assert mismatches(dict(models), POSITIONS) == []
