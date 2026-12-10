import json
import platform
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any

import torch

from ml.config import Settings
from ml.partial import write

RUN_FILE = "run.json"
BEST_FILE = "best.pt"
RAW = "raw"
AVERAGED = "averaged"
PACKAGES = ("numpy", "pyarrow", "chess")


@dataclass(frozen=True)
class EpochRecord:
    """The `validation_*` numbers are the raw weights', the `averaged_*` ones the
    averaged weights'.
    """

    epoch: int
    train_loss: float
    train_top1: float
    validation_loss: float
    validation_top1: float
    averaged_loss: float
    averaged_top1: float


@dataclass(frozen=True)
class Best:
    """The weights `best.pt` holds, and their own validation numbers."""

    epoch: int
    weights: str
    validation_loss: float
    validation_top1: float


def choose(held: Best | None, candidates: tuple[Best, ...]) -> Best:
    """The lowest validation loss over every epoch and weight set. A tie goes to the
    raw weights, then to the earlier epoch.
    """
    pool = candidates if held is None else (held, *candidates)
    return min(pool, key=lambda b: (b.validation_loss, b.weights != RAW, b.epoch))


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
    best: Best | None = None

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
            None if best is None else Best(**best),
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
    text = json.dumps(document, indent=1, sort_keys=True) + "\n"
    write(RUN_FILE, text, work_dir, out_dir / RUN_FILE)
