import contextlib
import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

LOCK = "run.lock"


class LockHeld(Exception):
    pass


def _started(path: Path) -> str:
    try:
        return path.read_text().strip()
    except (OSError, UnicodeDecodeError):
        return "started at an unknown time"


@contextlib.contextmanager
def locked(out_dir: Path, break_lock: bool = False, name: str = LOCK) -> Iterator[None]:
    """One run at a time per folder. A session that dies leaves its lock behind, and
    only `break_lock` removes a lock somebody else made.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / name
    if break_lock:
        path.unlink(missing_ok=True)
    try:
        handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as error:
        raise LockHeld(
            f"Another run holds {name} ({_started(path)}). If none is going, "
            "start again with --break-lock"
        ) from error
    with os.fdopen(handle, "w") as file:
        file.write(f"started {datetime.now(UTC).isoformat(timespec='seconds')}\n")
    try:
        yield
    finally:
        path.unlink(missing_ok=True)
