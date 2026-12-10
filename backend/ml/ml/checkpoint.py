import pickle
from collections.abc import Callable
from pathlib import Path
from typing import Any

import torch

from ml.manifest import publish

KEEP = 2
PATTERN = "checkpoint-*.pt"
LOAD_ERRORS = (RuntimeError, pickle.UnpicklingError, EOFError, OSError)


class CheckpointError(Exception):
    pass


def load_file(path: Path) -> dict[str, Any]:
    """Reads tensors, numbers, text and plain containers only. Anything else in the
    file is refused before it can run.
    """
    try:
        loaded: dict[str, Any] = torch.load(path, map_location="cpu", weights_only=True)
    except LOAD_ERRORS as error:
        raise CheckpointError(f"{path.name} cannot be read") from error
    return loaded


def save_file(
    payload: dict[str, Any], name: str, work_dir: Path, out_dir: Path
) -> None:
    """Written on the VM disk, copied to the output folder under a temporary name, then
    renamed, so a reader never finds half a file.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    local = work_dir / name
    torch.save(payload, local)
    publish(local, out_dir / name)
    if not local.samefile(out_dir / name):
        local.unlink()


def save_checkpoint(
    payload: dict[str, Any], step: int, work_dir: Path, out_dir: Path
) -> None:
    save_file(payload, f"checkpoint-{step:09d}.pt", work_dir, out_dir)
    for old in sorted(out_dir.glob(PATTERN))[:-KEEP]:
        old.unlink()


def load_latest(out_dir: Path, log: Callable[[str], None]) -> dict[str, Any] | None:
    found = sorted(out_dir.glob(PATTERN), reverse=True)
    for path in found:
        try:
            return load_file(path)
        except CheckpointError as error:
            log(f"Skipping {error}")
    if found:
        raise CheckpointError("No checkpoint in the folder can be read")
    return None
