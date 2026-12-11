import copy
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import chess
import pytest
import torch
from safetensors.torch import save_file

from app.maia_encoding import encode, top_moves
from shadow import BACKEND, experiment, parity, weights
from shadow.maia2 import Maia2Config, build_model, load_model, move_logits
from shadow.maia2_model import EloAwareAttention, MAIA2Model
from shadow.weights import Pin, sha256_of

FIXTURES = Path(__file__).parent / "fixtures"
NAMES = ("blitz", "rapid")
TOP = 3
REFERENCE: dict[str, Any] = json.loads(
    (BACKEND / "tests" / "fixtures" / "maia2_reference.json").read_text()
)
TINY = Maia2Config(
    dim_cnn=8, dim_vit=16, num_blocks_cnn=1, num_blocks_vit=1, vit_length=8, elo_dim=4
)


def tiny_model(seed: int = 0) -> MAIA2Model:
    torch.manual_seed(seed)
    return build_model(TINY).eval()


def playout(seed: int, plies: int) -> list[str]:
    rng = random.Random(seed)  # noqa: S311
    board = chess.Board()
    moves: list[str] = []
    while len(moves) < plies and not board.is_game_over():
        move = rng.choice(list(board.legal_moves))
        moves.append(move.uci())
        board.push(move)
    return moves


def game_row(
    number: int,
    *,
    time_class: str = "blitz",
    color: str = "white",
    plies: int = 40,
    moves: object = None,
    **overrides: Any,
) -> dict[str, Any]:
    day = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=number)
    row = {
        "id": f"row-{number}",
        "site": "lichess",
        "external_id": f"game-{number}",
        "played_at": day.isoformat(),
        "time_class": time_class,
        "user_color": color,
        "result": "win",
        "user_rating": 1500 + number % 7 * 40,
        "opponent_rating": 1400 + number % 5 * 60,
        "moves": moves if moves is not None else " ".join(playout(number, plies)),
    }
    return {**row, **overrides}


def rows_for(blitz: int, rapid: int, plies: int = 40) -> list[dict[str, Any]]:
    return [
        game_row(
            number,
            time_class="blitz" if number < blitz else "rapid",
            color="white" if number % 2 else "black",
            plies=plies,
        )
        for number in range(blitz + rapid)
    ]


def write_export(path: Path, rows: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps({"chess_accounts": [], "games": rows}))
    return path


def sensitive_model(seed: int = 0) -> MAIA2Model:
    model = tiny_model(seed)
    with torch.no_grad():
        for module in model.modules():
            if isinstance(module, EloAwareAttention):
                module.elo_query.weight.mul_(30)
    model.requires_grad_(False)
    return model


def top_of(model: MAIA2Model, position: dict[str, Any]) -> list[list[Any]]:
    encoded = encode(chess.Board(position["fen"]))
    logits = move_logits(
        model, encoded.planes, position["self_bucket"], position["oppo_bucket"]
    )
    return [[move, chance] for move, chance in top_moves(encoded, logits, TOP)]


def install_tiny_weights(
    folder: Path, fixture: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two tiny models saved and pinned as the blitz and rapid files, and a parity
    fixture that they agree with.
    """
    models = {name: sensitive_model(seed) for seed, name in enumerate(NAMES)}
    pins = []
    for name, model in models.items():
        path = folder / f"{name}.safetensors"
        save_file(model.state_dict(), path)
        pins.append(Pin(name, "x/y", "0" * 40, sha256_of(path)))
    reference = copy.deepcopy(REFERENCE)
    for position in reference["positions"]:
        position["top"] = {name: top_of(m, position) for name, m in models.items()}
    fixture.write_text(json.dumps(reference))
    loader = lambda path: load_model(path, TINY)  # noqa: E731
    monkeypatch.setattr(weights, "PINS", tuple(pins))
    monkeypatch.setattr(parity, "FIXTURE", fixture)
    monkeypatch.setattr(parity, "load_model", loader)
    monkeypatch.setattr(experiment, "load_model", loader)
