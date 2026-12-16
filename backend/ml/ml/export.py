import argparse
import json
import platform
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any

import onnx
import torch

from app.maia_encoding import PLANES, VOCABULARY_SIZE
from ml.arguments import hex_digits
from ml.checkpoint import load_file
from ml.config import Settings
from ml.data import Code
from ml.evaluate import overlap
from ml.export_record import (
    FILE_NAMES,
    RECORD,
    SCORED,
    RecordError,
    read_record,
    sha256_of,
)
from ml.fixture import TOLERANCE, TOP, Inputs, load
from ml.lock import locked
from ml.manifest import publish
from ml.model import ARCHITECTURES, MoveNet, parameter_count
from ml.onnx_runtime import open_model
from ml.settings import TIME_CLASSES

OPSET = 17
INPUTS = ("boards", "elo_self", "elo_oppo")
OUTPUT = "logits"
SIGNATURE = {
    "boards": (onnx.TensorProto.FLOAT, ("batch", PLANES, 8, 8)),
    "elo_self": (onnx.TensorProto.INT64, ("batch",)),
    "elo_oppo": (onnx.TensorProto.INT64, ("batch",)),
    "logits": (onnx.TensorProto.FLOAT, ("batch", VOCABULARY_SIZE)),
}


class ExportError(Exception):
    pass


class BakedClass(torch.nn.Module):
    """Our model for one time class, with the same three inputs as Maia-2's."""

    def __init__(self, model: MoveNet, time_class: int) -> None:
        super().__init__()
        self.model = model
        self.time_class = time_class

    def forward(
        self, boards: torch.Tensor, elo_self: torch.Tensor, elo_oppo: torch.Tensor
    ) -> torch.Tensor:
        baked = torch.full_like(elo_self, self.time_class)
        logits: torch.Tensor = self.model(boards, elo_self, elo_oppo, baked)
        return logits


@dataclass(frozen=True)
class Parity:
    positions: int
    max_logit_difference: float
    max_chance_difference: float
    same_top_three: bool
    passed: bool


def build_model(payload: dict[str, Any]) -> MoveNet:
    try:
        settings = Settings(**payload["settings"])
        model = MoveNet(ARCHITECTURES[settings.plan], settings.embedding_size)
        model.load_state_dict(payload["model"])
    except (KeyError, TypeError, ValueError, RuntimeError) as error:
        raise ExportError("The checkpoint does not hold a model of ours") from error
    return model.eval()


def write_onnx(model: MoveNet, time_class: int, target: Path) -> None:
    example = (
        torch.zeros(1, PLANES, 8, 8),
        torch.zeros(1, dtype=torch.long),
        torch.zeros(1, dtype=torch.long),
    )
    torch.onnx.export(
        BakedClass(model, time_class).eval(),
        example,
        str(target),
        input_names=list(INPUTS),
        output_names=[OUTPUT],
        dynamic_axes={name: {0: "batch"} for name in (*INPUTS, OUTPUT)},
        opset_version=OPSET,
        dynamo=False,
    )


def check_signature(path: Path) -> None:
    """The file takes `boards`, `elo_self` and `elo_oppo` and gives `logits`, with the
    batch left open, in opset 17: the signature of Maia-2's files. No time class input.
    """
    onnx.checker.check_model(str(path))
    graph = onnx.load(str(path))
    opsets = {entry.domain: entry.version for entry in graph.opset_import}
    found = {
        value.name: (
            value.type.tensor_type.elem_type,
            tuple(d.dim_param or d.dim_value for d in value.type.tensor_type.shape.dim),
        )
        for value in [*graph.graph.input, *graph.graph.output]
    }
    if found != SIGNATURE or opsets.get("") != OPSET:
        raise ExportError(f"{path.name} does not have Maia-2's signature")


def check_parity(model: MoveNet, time_class: int, path: Path, inputs: Inputs) -> Parity:
    """PyTorch and ONNX Runtime on the same positions: the same three moves in the same
    order, with chances within `TOLERANCE`. The raw logit gap is reported only.
    """
    baked = BakedClass(model, time_class).eval()
    with torch.no_grad():
        expected = baked(
            torch.from_numpy(inputs.boards),
            torch.from_numpy(inputs.elo_self),
            torch.from_numpy(inputs.elo_oppo),
        ).numpy()
    got = open_model(path)(inputs.boards, inputs.elo_self, inputs.elo_oppo)
    pairs = list(zip(inputs.tops(got), inputs.tops(expected), strict=True))
    same = all([m for m, _ in a] == [m for m, _ in b] for a, b in pairs)
    gap = max(abs(x - y) for a, b in pairs for (_, x), (_, y) in zip(a, b, strict=True))
    return Parity(
        len(pairs),
        float(abs(expected - got).max()),
        gap,
        same,
        same and gap <= TOLERANCE,
    )


def _record(
    payload: dict[str, Any],
    model: MoveNet,
    checkpoint: Path,
    code: Code,
    files: dict[str, Path],
    parity: dict[str, Parity],
) -> dict[str, Any]:
    return {
        "zip_sha256": code.zip_sha256,
        "commit": code.commit,
        "checkpoint": {
            "sha256": sha256_of(checkpoint),
            "epoch": payload.get("epoch"),
            "validation_loss": payload.get("validation_loss"),
            "validation_top1": payload.get("validation_top1"),
            "settings": payload["settings"],
            "parameters": parameter_count(model),
        },
        "opset": OPSET,
        "tolerance": TOLERANCE,
        "top": TOP,
        "files": {
            path.name: {"sha256": sha256_of(path), "bytes": path.stat().st_size}
            for path in files.values()
        },
        "parity": {name: asdict(result) for name, result in parity.items()},
        "packages": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "onnx": version("onnx"),
            "onnxruntime": version("onnxruntime"),
        },
    }


def holds_export_of(checkpoint: Path, out_dir: Path) -> bool:
    """True when the folder's export was made from these checkpoint bytes and both of
    its files are the ones its record lists and passed parity. A new session then has
    no reason to export again, and a re-export is not byte for byte the same.
    """
    try:
        record = read_record(out_dir)
        return bool(record["checkpoint"]["sha256"] == sha256_of(checkpoint))
    except (RecordError, OSError, KeyError, TypeError):
        return False


def export(
    checkpoint: Path,
    fixture: Path,
    out_dir: Path,
    work_dir: Path,
    code: Code,
    break_lock: bool = False,
    log: Callable[[str], None] = print,
) -> None:
    """Our best checkpoint as `blitz.onnx` and `rapid.onnx`. Nothing reaches the output
    folder unless both files have the signature and match PyTorch. A folder that
    already holds an export of the same checkpoint is left as it is.
    """
    if overlap(out_dir, work_dir):
        raise ExportError(
            "The output folder and the work folder must not be the same folder or "
            "hold one another"
        )
    with locked(out_dir, break_lock):
        if (out_dir / SCORED).exists():
            raise ExportError(
                "The export in this folder was already scored (see its scored.json). "
                "Export into a new folder"
            )
        if holds_export_of(checkpoint, out_dir):
            log(f"{out_dir.name} already holds an export of this checkpoint. Not again")
            return
        payload = load_file(checkpoint)
        model = build_model(payload)
        inputs = Inputs(load(fixture))
        work_dir.mkdir(parents=True, exist_ok=True)
        files: dict[str, Path] = {}
        parity: dict[str, Parity] = {}
        for number, (name, _, _) in enumerate(TIME_CLASSES):
            files[name] = work_dir / FILE_NAMES[name]
            write_onnx(model, number, files[name])
            check_signature(files[name])
            parity[name] = check_parity(model, number, files[name], inputs)
            log(f"{name}: {parity[name]}")
            if not parity[name].passed:
                raise ExportError(f"{name}.onnx does not match PyTorch")
        record = work_dir / RECORD
        record.write_text(
            json.dumps(
                _record(payload, model, checkpoint, code, files, parity),
                indent=1,
                sort_keys=True,
            )
            + "\n"
        )
        for path in [*files.values(), record]:
            publish(path, out_dir / path.name)
            path.unlink()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.export")
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--zip-sha256", type=hex_digits(64), required=True)
    parser.add_argument("--commit", type=hex_digits(40), required=True)
    parser.add_argument("--break-lock", action="store_true")
    args = parser.parse_args(argv)
    export(
        args.checkpoint,
        args.fixture,
        args.out_dir,
        args.work_dir,
        Code(args.zip_sha256, args.commit),
        args.break_lock,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
