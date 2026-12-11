import hashlib
import sys
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from shadow.paths import require_outside_repo

HOST = "https://huggingface.co"
MAX_BYTES = 200_000_000
CHUNK = 1 << 20
TIMEOUT_SECONDS = 60

Opener = Callable[[str], BinaryIO]


@dataclass(frozen=True)
class Pin:
    name: str
    repo: str
    commit: str
    sha256: str

    @property
    def url(self) -> str:
        return f"{HOST}/{self.repo}/resolve/{self.commit}/model.safetensors"

    @property
    def filename(self) -> str:
        return f"{self.name}.safetensors"


PINS = (
    Pin(
        "blitz",
        "shermansiu/maia2-blitz",
        "a23cec36f08807dbd022d08c55a4dda0019f260a",
        "9c9d885ea7e5f035a5127faa948282127ef2bd233fd30082e2c3bb179495e96c",
    ),
    Pin(
        "rapid",
        "shermansiu/maia2-rapid",
        "76c5d88b6d3606b06a69a5b0896e9a45caca6b97",
        "88ef1bc05b27b6a2197d4d17b01c6f03a351fb103c49bb8b2376245b1f76c43f",
    ),
)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def require_pinned(path: Path, pin: Pin) -> Path:
    if sha256_of(path) != pin.sha256:
        raise SystemExit(f"{path} is not the pinned {pin.name} file: do not use it")
    return path


def verified(folder: Path) -> dict[str, Path]:
    found = {}
    for pin in PINS:
        path = folder / pin.filename
        if not path.is_file():
            raise SystemExit(f"{path} is missing: run python -m shadow.weights")
        found[pin.name] = require_pinned(path, pin)
    return found


def _open(url: str) -> BinaryIO:
    response: BinaryIO = urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS)  # noqa: S310
    return response


def _download(pin: Pin, part: Path, opener: Opener) -> None:
    digest = hashlib.sha256()
    size = 0
    with opener(pin.url) as response, part.open("wb") as out:
        while chunk := response.read(CHUNK):
            size += len(chunk)
            if size > MAX_BYTES:
                raise SystemExit(f"{pin.url} is over {MAX_BYTES} bytes: stopped")
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != pin.sha256:
        raise SystemExit(f"{pin.url} does not have the pinned SHA-256: not kept")


def fetch(pin: Pin, folder: Path, opener: Opener = _open) -> Path:
    target = folder / pin.filename
    if target.exists():
        return require_pinned(target, pin)
    part = target.with_suffix(".part")
    try:
        _download(pin, part, opener)
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    return target


def main(argv: Sequence[str], opener: Opener = _open) -> None:
    if len(argv) != 1:
        raise SystemExit("Usage: python -m shadow.weights FOLDER_OUTSIDE_THE_REPO")
    folder = require_outside_repo(Path(argv[0]))
    folder.mkdir(parents=True, exist_ok=True)
    for pin in PINS:
        print(f"{fetch(pin, folder, opener)}  {pin.sha256}")


if __name__ == "__main__":
    main(sys.argv[1:])
