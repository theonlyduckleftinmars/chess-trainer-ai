import argparse
import math
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import torch
import torch.nn.functional as functional
from torch import nn
from torch.optim.lr_scheduler import LambdaLR
from torch.optim.swa_utils import AveragedModel
from torch.utils.data import DataLoader

from ml.arguments import hex_digits, positive
from ml.average import averaged_copy
from ml.batches import (
    Batch,
    BatchSource,
    epoch_order,
    loader_of,
    read_shards,
)
from ml.checkpoint import load_latest, save_checkpoint, save_file
from ml.config import CHECKPOINT_SECONDS, PLANS, Settings
from ml.data import Code, say
from ml.folder import check_folder
from ml.lock import locked
from ml.model import ARCHITECTURES, MoveNet, parameter_count
from ml.tracking import (
    AVERAGED,
    BEST_FILE,
    RAW,
    Best,
    EpochRecord,
    Progress,
    choose,
    run_document,
    write_run_file,
)

DEVICES = ("auto", "cpu", "cuda")


class TrainingError(Exception):
    pass


class ResumeError(TrainingError):
    pass


class Metrics(NamedTuple):
    loss: float
    top1: float


@dataclass(frozen=True)
class Options:
    device: str = "auto"
    workers: int = 2
    max_steps: int | None = None
    stop_after_epoch: int | None = None
    break_lock: bool = False
    clock: Callable[[], float] = time.monotonic


def pick_device(name: str) -> torch.device:
    available = torch.cuda.is_available()
    if name == "cuda" and not available:
        raise TrainingError("There is no GPU in this runtime. Pick a T4 runtime")
    return torch.device(
        "cuda" if name == "cuda" or (name == "auto" and available) else "cpu"
    )


def lr_factor(step: int, warmup: int, total: int) -> float:
    if step < warmup:
        return (step + 1) / warmup
    progress = min(1.0, (step - warmup) / max(1, total - warmup))
    return 0.5 * (1 + math.cos(math.pi * progress))


def masked_logits(logits: torch.Tensor, legal: torch.Tensor) -> torch.Tensor:
    return logits.float().masked_fill(~legal, float("-inf"))


def masked_cross_entropy(
    logits: torch.Tensor, legal: torch.Tensor, labels: torch.Tensor
) -> torch.Tensor:
    return functional.cross_entropy(masked_logits(logits, legal), labels)


def _hits(logits: torch.Tensor, legal: torch.Tensor, labels: torch.Tensor) -> int:
    return int((masked_logits(logits, legal).argmax(dim=1) == labels).sum())


@dataclass
class Trainer:
    settings: Settings
    device: torch.device
    model: MoveNet
    average: AveragedModel
    optimizer: torch.optim.AdamW
    schedule: LambdaLR
    scaler: torch.amp.GradScaler

    @classmethod
    def create(cls, settings: Settings, device: torch.device, total: int) -> "Trainer":
        torch.manual_seed(settings.seed)
        model = MoveNet(ARCHITECTURES[settings.plan], settings.embedding_size)
        model.to(device)
        average = averaged_copy(model, settings.ema_decay)
        optimizer = torch.optim.AdamW(
            model.parameters(),
            lr=settings.learning_rate,
            weight_decay=settings.weight_decay,
        )
        schedule = LambdaLR(
            optimizer, lambda n: lr_factor(n, settings.warmup_steps, total)
        )
        scaler = torch.amp.GradScaler("cuda", enabled=device.type == "cuda")
        return cls(settings, device, model, average, optimizer, schedule, scaler)

    def load(self, batch: Batch) -> Batch:
        return Batch(*(t.to(self.device, non_blocking=True) for t in batch))

    def forward(self, model: nn.Module, batch: Batch) -> torch.Tensor:
        with torch.autocast(self.device.type, torch.float16, self.scaler.is_enabled()):
            logits: torch.Tensor = model(
                batch.boards, batch.elo_self, batch.elo_oppo, batch.time_class
            )
        return logits

    def step(self, batch: Batch) -> tuple[float, int]:
        batch = self.load(batch)
        self.model.train()
        self.optimizer.zero_grad(set_to_none=True)
        logits = self.forward(self.model, batch)
        loss = masked_cross_entropy(logits, batch.legal, batch.labels)
        torch.autograd.backward(self.scaler.scale(loss))
        self.scaler.step(self.optimizer)
        self.scaler.update()
        self.schedule.step()
        self.average.update_parameters(self.model)
        return loss.item(), _hits(logits, batch.legal, batch.labels)

    def state(self) -> dict[str, Any]:
        return {
            "model": self.model.state_dict(),
            "average": self.average.state_dict(),
            "optimizer": self.optimizer.state_dict(),
            "schedule": self.schedule.state_dict(),
            "scaler": self.scaler.state_dict(),
        }

    def restore(self, found: dict[str, Any]) -> None:
        self.model.load_state_dict(found["model"])
        self.average.load_state_dict(found["average"])
        self.optimizer.load_state_dict(found["optimizer"])
        self.schedule.load_state_dict(found["schedule"])
        self.scaler.load_state_dict(found["scaler"])


def evaluate(trainer: Trainer, model: nn.Module, loader: DataLoader[Batch]) -> Metrics:
    model.eval()
    loss_sum, correct, seen = 0.0, 0, 0
    with torch.no_grad():
        for loaded in loader:
            batch = trainer.load(loaded)
            masked = masked_logits(trainer.forward(model, batch), batch.legal)
            loss_sum += functional.cross_entropy(
                masked, batch.labels, reduction="sum"
            ).item()
            correct += int((masked.argmax(dim=1) == batch.labels).sum())
            seen += len(batch.labels)
    return Metrics(loss_sum / seen, correct / seen)


def _signature(
    settings: Settings,
    code: Code,
    card: str,
    device: torch.device,
    rows: tuple[int, int],
) -> dict[str, Any]:
    return {
        "settings": asdict(settings),
        "device": device.type,
        "zip_sha256": code.zip_sha256,
        "commit": code.commit,
        "data_card_sha256": card,
        "rows": list(rows),
    }


@dataclass
class Saver:
    """Writes a checkpoint every `CHECKPOINT_SECONDS` and when asked."""

    trainer: Trainer
    signature: dict[str, Any]
    work_dir: Path
    out_dir: Path
    clock: Callable[[], float]
    last: float = 0.0

    def __post_init__(self) -> None:
        self.last = self.clock()

    def due(self) -> bool:
        return self.clock() - self.last >= CHECKPOINT_SECONDS

    def save(self, progress: Progress) -> None:
        payload = {
            **self.trainer.state(),
            **progress.to_state(),
            "seed": self.trainer.settings.seed,
            "signature": self.signature,
        }
        save_checkpoint(payload, progress.step, self.work_dir, self.out_dir)
        self.last = self.clock()


def _resume(
    trainer: Trainer,
    signature: dict[str, Any],
    out_dir: Path,
    log: Callable[[str], None],
) -> Progress:
    found = load_latest(out_dir, log)
    if found is None:
        return Progress()
    if found["signature"] != signature:
        raise ResumeError(
            "This folder holds a run with other settings, data, code or device. "
            "Use a new folder"
        )
    trainer.restore(found)
    log(f"Resuming from step {found['step']}")
    return Progress.from_state(found)


def _train_epoch(
    trainer: Trainer,
    source: BatchSource,
    progress: Progress,
    options: Options,
    saver: Saver,
) -> tuple[Progress, bool]:
    size = trainer.settings.batch_size
    pin = trainer.device.type == "cuda"
    for batch in loader_of(source, progress.epoch_step, options.workers, pin):
        loss, hits = trainer.step(batch)
        progress = replace(
            progress,
            epoch_step=progress.epoch_step + 1,
            step=progress.step + 1,
            loss_sum=progress.loss_sum + loss * size,
            correct=progress.correct + hits,
            seen=progress.seen + size,
        )
        stop = options.max_steps is not None and progress.step >= options.max_steps
        if stop or saver.due():
            saver.save(progress)
        if stop:
            return progress, True
    return progress, False


def _close_epoch(
    trainer: Trainer,
    progress: Progress,
    validation: BatchSource,
    options: Options,
    saver: Saver,
) -> Progress:
    pin = trainer.device.type == "cuda"
    epoch = progress.epoch + 1
    raw, averaged = (
        evaluate(trainer, model, loader_of(validation, 0, options.workers, pin))
        for model in (trainer.model, trainer.average.module)
    )
    for weights, metrics in ((RAW, raw), (AVERAGED, averaged)):
        if not math.isfinite(metrics.loss):
            raise TrainingError(
                f"The validation loss of the {weights} weights after epoch {epoch} "
                f"is {metrics.loss}, so training has diverged. The epoch was not "
                "recorded. Use a new folder for a new run"
            )
    record = EpochRecord(
        epoch,
        progress.loss_sum / progress.seen,
        progress.correct / progress.seen,
        raw.loss,
        raw.top1,
        averaged.loss,
        averaged.top1,
    )
    best = choose(
        progress.best,
        (Best(epoch, RAW, *raw), Best(epoch, AVERAGED, *averaged)),
    )
    done = replace(
        progress,
        epoch=epoch,
        epoch_step=0,
        loss_sum=0.0,
        correct=0,
        seen=0,
        history=(*progress.history, record),
        best=best,
    )
    saver.save(done)
    return done


def _write_best(trainer: Trainer, progress: Progress, saver: Saver) -> None:
    """Written after the checkpoint and the run file, so a crash never leaves a best
    model newer than both. A run that stopped right after its best epoch writes it
    again when it resumes.
    """
    best = progress.best
    if best is not None and best.epoch == progress.epoch and not progress.epoch_step:
        save_file(_best(trainer, best), BEST_FILE, saver.work_dir, saver.out_dir)


def _best(trainer: Trainer, best: Best) -> dict[str, Any]:
    model = trainer.average.module if best.weights == AVERAGED else trainer.model
    return {
        "model": model.state_dict(),
        "weights": best.weights,
        "settings": asdict(trainer.settings),
        "epoch": best.epoch,
        "validation_loss": best.validation_loss,
        "validation_top1": best.validation_top1,
    }


def train(
    settings: Settings,
    data_dir: Path,
    out_dir: Path,
    work_dir: Path,
    code: Code,
    options: Options = Options(),
    log: Callable[[str], None] = say,
) -> Progress:
    with locked(out_dir, options.break_lock):
        return _train_locked(settings, data_dir, out_dir, work_dir, code, options, log)


def _check_sizes(train_rows: int, validation_rows: int, batch_size: int) -> int:
    steps_per_epoch = train_rows // batch_size
    if steps_per_epoch < 1:
        raise TrainingError("The train split is smaller than one batch")
    if validation_rows < 1:
        raise TrainingError("The validation split has no rows")
    return steps_per_epoch


def _last_epoch(settings: Settings, options: Options) -> int:
    stop = options.stop_after_epoch
    if stop is None:
        return settings.epochs
    if stop > settings.epochs:
        raise TrainingError(
            f"Stop after epoch {stop} is past the {settings.epochs} epochs scheduled"
        )
    return stop


def _already_there(epoch: int, epochs: int) -> str:
    if epoch >= epochs:
        return "Training is already complete"
    return f"The run already holds {epoch} epochs, so it stops here as asked"


def _reporter(
    trainer: Trainer, saver: Saver, code: Code, card: str
) -> Callable[[Progress, bool], None]:
    device = trainer.device
    gpu = torch.cuda.get_device_name(device) if device.type == "cuda" else None

    def report(now: Progress, complete: bool) -> None:
        document = run_document(
            trainer.settings,
            code.zip_sha256,
            code.commit,
            card,
            parameter_count(trainer.model),
            gpu,
            now,
            complete,
        )
        write_run_file(document, saver.work_dir, saver.out_dir)

    return report


def _epoch_line(record: EpochRecord, epochs: int) -> str:
    return (
        f"Epoch {record.epoch} of {epochs}: "
        f"train loss {record.train_loss:.3f}, top-1 {record.train_top1:.3f}; "
        f"validation loss {record.validation_loss:.3f}, "
        f"top-1 {record.validation_top1:.3f}; "
        f"averaged weights: loss {record.averaged_loss:.3f}, "
        f"top-1 {record.averaged_top1:.3f}"
    )


def _train_locked(
    settings: Settings,
    data_dir: Path,
    out_dir: Path,
    work_dir: Path,
    code: Code,
    options: Options,
    log: Callable[[str], None],
) -> Progress:
    last = _last_epoch(settings, options)
    device = pick_device(options.device)
    folder = check_folder(data_dir)
    train_table = read_shards(folder.train)
    validation_table = read_shards(folder.validation)
    rows = (train_table.num_rows, validation_table.num_rows)
    size = settings.batch_size
    steps_per_epoch = _check_sizes(*rows, size)
    signature = _signature(settings, code, folder.card_sha256, device, rows)
    trainer = Trainer.create(settings, device, steps_per_epoch * settings.epochs)
    progress = _resume(trainer, signature, out_dir, log)
    saver = Saver(trainer, signature, work_dir, out_dir, options.clock)
    report = _reporter(trainer, saver, code, folder.card_sha256)
    validation = BatchSource(
        validation_table, np.arange(rows[1]), size, drop_last=False
    )
    _write_best(trainer, progress, saver)
    if progress.epoch >= last:
        log(_already_there(progress.epoch, settings.epochs))
    while progress.epoch < last:
        order = epoch_order(rows[0], settings.seed, progress.epoch)
        source = BatchSource(train_table, order, size, drop_last=True)
        progress, stopped = _train_epoch(trainer, source, progress, options, saver)
        if stopped:
            report(progress, False)
            return progress
        progress = _close_epoch(trainer, progress, validation, options, saver)
        report(progress, False)
        _write_best(trainer, progress, saver)
        log(_epoch_line(progress.history[-1], settings.epochs))
    report(progress, progress.epoch >= settings.epochs)
    return progress


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.train")
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--zip-sha256", type=hex_digits(64), required=True)
    parser.add_argument("--commit", type=hex_digits(40), required=True)
    parser.add_argument("--plan", choices=PLANS, default=Settings().plan)
    parser.add_argument("--epochs", type=positive, default=Settings().epochs)
    parser.add_argument("--batch-size", type=positive, default=Settings().batch_size)
    parser.add_argument("--device", choices=DEVICES, default=Options().device)
    parser.add_argument("--workers", type=int, default=Options().workers)
    parser.add_argument("--max-steps", type=positive)
    parser.add_argument("--stop-after-epoch", type=positive)
    parser.add_argument("--break-lock", action="store_true")
    args = parser.parse_args(argv)
    if args.workers < 0:
        parser.error("--workers must be 0 or more")
    settings = Settings(plan=args.plan, epochs=args.epochs, batch_size=args.batch_size)
    options = Options(
        args.device,
        args.workers,
        args.max_steps,
        args.stop_after_epoch,
        args.break_lock,
    )
    train(
        settings,
        args.data_dir,
        args.out_dir,
        args.work_dir,
        Code(args.zip_sha256, args.commit),
        options,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
