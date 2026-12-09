import hashlib
import sys
from importlib.metadata import distribution
from importlib.resources import as_file, files
from pathlib import Path

import onnx
import torch
from maia2.main import MAIA2Model
from maia2.utils import create_elo_dict, get_all_possible_moves, parse_args
from safetensors.torch import load_file

VOCABULARY_SHA256 = "35df6667cd1fed1747a4b52b3f76a4662e7241c827d01980e14a88cd60cd4e40"
VOCABULARY_SIZE = 1880
OPSET = 17
NAMES = ("blitz", "rapid")
INPUTS = ("boards", "elo_self", "elo_oppo")
OUTPUT = "logits"


class MoveLogits(torch.nn.Module):
    def __init__(self, model: MAIA2Model) -> None:
        super().__init__()
        self.model = model

    def forward(
        self, boards: torch.Tensor, elo_self: torch.Tensor, elo_oppo: torch.Tensor
    ) -> torch.Tensor:
        logits: torch.Tensor = self.model(boards, elo_self, elo_oppo)[0]
        return logits


def check_vocabulary(moves: list[str]) -> None:
    digest = hashlib.sha256("\n".join(moves).encode()).hexdigest()
    if len(moves) != VOCABULARY_SIZE or digest != VOCABULARY_SHA256:
        raise SystemExit(f"The move list changed: {len(moves)} moves, sha256 {digest}")


def load_model(weights: Path, moves: list[str]) -> MAIA2Model:
    with as_file(files("maia2.configs").joinpath("maia2-training.yaml")) as path:
        config = parse_args(path)
    model = MAIA2Model(len(moves), create_elo_dict(), config)
    state = load_file(weights)
    model.load_state_dict({k.removeprefix("module."): v for k, v in state.items()})
    return model.eval()


def export(weights: Path, target: Path, moves: list[str]) -> None:
    wrapper = MoveLogits(load_model(weights, moves))
    example = (
        torch.zeros(1, 18, 8, 8),
        torch.zeros(1, dtype=torch.long),
        torch.zeros(1, dtype=torch.long),
    )
    torch.onnx.export(
        wrapper,
        example,
        str(target),
        input_names=list(INPUTS),
        output_names=[OUTPUT],
        dynamic_axes={name: {0: "batch"} for name in (*INPUTS, OUTPUT)},
        opset_version=OPSET,
        dynamo=False,
    )
    onnx.checker.check_model(str(target))


def main(weights_dir: Path, models_dir: Path) -> None:
    moves = get_all_possible_moves()
    check_vocabulary(moves)
    models_dir.mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        export(weights_dir / f"{name}.safetensors", models_dir / f"{name}.onnx", moves)
    license_text = distribution("maia2").read_text("licenses/LICENSE")
    if not license_text:
        raise SystemExit("The maia2 wheel has no LICENSE file")
    (models_dir / "LICENSE-maia2").write_text(license_text)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
