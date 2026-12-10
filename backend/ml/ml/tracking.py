import json
import platform
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any

import torch

from ml.config import Settings
from ml.manifest import publish

RUN_FILE = "run.json"
BEST_FILE = "best.pt"
PACKAGES = ("numpy", "pyarrow", "chess")


@dataclass(frozen=True)
class EpochRecord:
    epoch: int
    train_loss: float
    train_top1: float
    validation_loss: float
    validation_top1: float


@dataclass(frozen=True)
class Progress:
    """Where a run stands. `epoch` counts finished epochs and `epoch_step` the batches
    done in the one under way, with their loss and hits so far.
    """

    epoch: int = 0
    epoch_step: int = 0
    step: int = 0
    loss_sum: float = 0.0
    correct: int = 0
    seen: int = 0
    history: tuple[EpochRecord, ...] = ()
    best: EpochRecord | None = None

    def to_state(self) -> dict[str, Any]:
        return {
            "epoch": self.epoch,
            "epoch_step": self.epoch_step,
            "step": self.step,
            "running": [self.loss_sum, self.correct, self.seen],
            "history": [asdict(r) for r in self.history],
            "best_validation": None if self.best is None else asdict(self.best),
        }

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> "Progress":
        loss_sum, correct, seen = state["running"]
        best = state["best_validation"]
        return cls(
            state["epoch"],
            state["epoch_step"],
            state["step"],
            loss_sum,
            correct,
            seen,
            tuple(EpochRecord(**r) for r in state["history"]),
            None if best is None else EpochRecord(**best),
        )


def run_document(
    settings: Settings,
    zip_sha256: str,
    commit: str,
    data_card_sha256: str,
    parameters: int,
    gpu: str | None,
    progress: Progress,
    complete: bool,
) -> dict[str, Any]:
    best = (
        None if progress.best is None else {**asdict(progress.best), "file": BEST_FILE}
    )
    return {
        "zip_sha256": zip_sha256,
        "commit": commit,
        "data_card_sha256": data_card_sha256,
        "settings": asdict(settings),
        "seed": settings.seed,
        "parameters": parameters,
        "gpu": gpu,
        "packages": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            **{name: version(name) for name in PACKAGES},
        },
        "steps": progress.step,
        "complete": complete,
        "epochs": [asdict(r) for r in progress.history],
        "best": best,
    }


def write_run_file(document: dict[str, Any], work_dir: Path, out_dir: Path) -> None:
    work_dir.mkdir(parents=True, exist_ok=True)
    local = work_dir / RUN_FILE
    local.write_text(json.dumps(document, indent=1, sort_keys=True) + "\n")
    publish(local, out_dir / RUN_FILE)
    local.unlink()
