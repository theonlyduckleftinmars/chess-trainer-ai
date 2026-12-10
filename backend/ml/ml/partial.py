import json
from pathlib import Path
from typing import Any

from ml.manifest import publish


class PartialError(Exception):
    pass


def write(name: str, text: str, work_dir: Path, destination: Path) -> None:
    """Writes to the VM disk, copies to Drive under a temporary name, then renames."""
    work_dir.mkdir(parents=True, exist_ok=True)
    local = work_dir / name
    local.write_text(text)
    publish(local, destination)
    if not local.samefile(destination):
        local.unlink()


def save(
    name: str,
    identity: dict[str, Any],
    payload: dict[str, Any],
    work_dir: Path,
    out_dir: Path,
) -> None:
    """Results saved part-way. `identity` is everything they depend on."""
    text = json.dumps({"identity": identity, **payload}, separators=(",", ":"))
    write(name, text, work_dir, out_dir / name)


def load(name: str, identity: dict[str, Any], out_dir: Path) -> dict[str, Any] | None:
    """What `save` left in the folder, or None if it left nothing. A file made for a
    different run is refused, never used and never overwritten.
    """
    path = out_dir / name
    if not path.exists():
        return None
    try:
        found = json.loads(path.read_text())
        saved = found["identity"]
        differs = [key for key in identity if saved.get(key) != identity[key]]
        differs += [key for key in saved if key not in identity]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise PartialError(
            f"{name} cannot be read. Delete it to start this part again"
        ) from None
    if differs:
        raise PartialError(
            f"{name} was saved by a different run and is not used. It differs in: "
            f"{', '.join(differs)}. Delete it to start this part again"
        )
    return dict(found)
