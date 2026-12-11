import copy
import json
from pathlib import Path
from typing import Any

import chess
import pytest
from safetensors.torch import save_file

from app.maia_encoding import encode, top_moves
from shadow import parity, weights
from shadow.maia2 import load_model, move_logits
from shadow.maia2_model import MAIA2Model
from shadow.weights import Pin, sha256_of
from tests.shadow_support import REFERENCE, TINY, tiny_model


def answers(model: MAIA2Model, position: dict[str, Any]) -> list[list[Any]]:
    encoded = encode(chess.Board(position["fen"]))
    logits = move_logits(
        model, encoded.planes, position["self_bucket"], position["oppo_bucket"]
    )
    return [[move, chance] for move, chance in top_moves(encoded, logits, parity.TOP)]


def reference_of(model: MAIA2Model) -> dict[str, Any]:
    made = copy.deepcopy(REFERENCE)
    for position in made["positions"]:
        position["top"] = {
            name: answers(model, position) for name in ("blitz", "rapid")
        }
    return made


def test_a_model_that_gives_the_saved_answers_agrees() -> None:
    model = tiny_model()

    assert parity.check(model, reference_of(model), "blitz") == []


def test_a_model_other_than_the_one_that_made_the_answers_is_reported() -> None:
    reference = reference_of(tiny_model(0))
    problems = parity.check(tiny_model(1), reference, "rapid")

    assert problems
    assert all(p.startswith("rapid position ") for p in problems)
    assert len(problems) <= len(reference["positions"])


def test_chances_are_compared_within_one_in_ten_thousand() -> None:
    model = tiny_model()
    reference = reference_of(model)
    first, second = reference["positions"][:2]
    first["top"]["blitz"][0][1] += parity.TOLERANCE * 0.9
    second["top"]["blitz"][0][1] += parity.TOLERANCE * 1.1

    assert parity.check(model, reference, "blitz") == ["blitz position 1"]


def test_a_different_move_order_is_reported() -> None:
    model = tiny_model()
    reference = reference_of(model)
    top = reference["positions"][5]["top"]["blitz"]
    top[0][0], top[1][0] = top[1][0], top[0][0]

    assert parity.check(model, reference, "blitz") == ["blitz position 5"]


def test_fewer_moves_than_the_fixture_has_are_reported() -> None:
    model = tiny_model()
    reference = reference_of(model)
    del reference["positions"][0]["top"]["blitz"][2]

    assert parity.check(model, reference, "blitz") == ["blitz position 0"]


def write_files(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pins = []
    for seed, name in enumerate(("blitz", "rapid")):
        path = folder / f"{name}.safetensors"
        save_file(tiny_model(seed).state_dict(), path)
        pins.append(Pin(name, "x/y", "0" * 40, sha256_of(path)))
    monkeypatch.setattr(weights, "PINS", tuple(pins))
    monkeypatch.setattr(parity, "load_model", lambda path: load_model(path, TINY))


def test_verify_loads_each_pinned_file_and_checks_it_against_its_own_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_files(tmp_path, monkeypatch)
    reference = copy.deepcopy(REFERENCE)
    for position in reference["positions"]:
        position["top"] = {
            "blitz": answers(tiny_model(0), position),
            "rapid": answers(tiny_model(1), position),
        }

    assert parity.verify(tmp_path, reference) == []

    swapped = copy.deepcopy(reference)
    for position in swapped["positions"]:
        position["top"]["blitz"], position["top"]["rapid"] = (
            position["top"]["rapid"],
            position["top"]["blitz"],
        )
    problems = parity.verify(tmp_path, swapped)
    assert problems
    assert {p.split()[0] for p in problems} <= {"blitz", "rapid"}


def test_verify_refuses_a_file_that_is_not_the_pinned_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_files(tmp_path, monkeypatch)
    (tmp_path / "rapid.safetensors").write_bytes(b"planted")

    with pytest.raises(SystemExit, match="not the pinned rapid file"):
        parity.verify(tmp_path, REFERENCE)


def test_the_command_prints_when_all_agree_and_refuses_when_one_does_not(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "weights"
    folder.mkdir()
    write_files(folder, monkeypatch)
    made = copy.deepcopy(REFERENCE)
    for position in made["positions"]:
        position["top"] = {
            "blitz": answers(tiny_model(0), position),
            "rapid": answers(tiny_model(1), position),
        }
    fixture = tmp_path / "fixture.json"
    fixture.write_text(json.dumps(made))
    monkeypatch.setattr(parity, "FIXTURE", fixture)

    parity.main([str(folder)])
    assert capsys.readouterr().out == (
        f"Both models: all positions agree ({len(made['positions'])} each)\n"
    )

    made["positions"][3]["top"]["rapid"][0][0] = "a1a1"
    fixture.write_text(json.dumps(made))
    with pytest.raises(SystemExit, match=r"does not agree.*rapid position 3"):
        parity.main([str(folder)])
    with pytest.raises(SystemExit, match="Usage"):
        parity.main([])


def test_the_real_fixture_has_the_positions_for_both_models() -> None:
    assert len(REFERENCE["positions"]) == 61
    assert all(set(p["top"]) == {"blitz", "rapid"} for p in REFERENCE["positions"])
