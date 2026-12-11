import hashlib
import http.client
import shutil
import subprocess  # noqa: S404 - the system zstd is the only program run
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

from app.outbound import opener
from scripts.reference_config import (
    CHUNK_BYTES,
    HOST_PREFIX,
    MAX_DUMP_BYTES,
    READ_SECONDS,
    USER_AGENT,
)

_OPENER = opener()


class DumpError(Exception):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(url: str, target: Path, sha256: str, prefix: str = HOST_PREFIX) -> None:
    """Streams one file to `target`, only from `prefix` and with no redirect followed.
    The file is checked against the published SHA-256 before it gets its name, and a
    file that is already there is checked again instead of downloaded.
    """
    if not url.startswith(prefix):
        raise DumpError(f"refusing to request {url[:80]!r}: only {prefix} is allowed")
    if target.exists():
        if _sha256(target) != sha256:
            raise DumpError(f"{target.name} is there but its SHA-256 is wrong")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    request = urllib.request.Request(  # noqa: S310 - the prefix was checked above
        url, headers={"User-Agent": USER_AGENT}
    )
    digest = hashlib.sha256()
    size = 0
    try:
        with (
            _OPENER.open(request, timeout=READ_SECONDS) as response,
            partial.open("wb") as handle,
        ):
            while chunk := response.read(CHUNK_BYTES):
                size += len(chunk)
                if size > MAX_DUMP_BYTES:
                    raise DumpError("the download is larger than expected")
                digest.update(chunk)
                handle.write(chunk)
    except urllib.error.HTTPError as error:
        error.close()
        partial.unlink(missing_ok=True)
        raise DumpError(f"the host answered HTTP {error.code}") from None
    except (OSError, http.client.HTTPException) as error:
        partial.unlink(missing_ok=True)
        raise DumpError(f"the download failed: {error}") from error
    except DumpError:
        partial.unlink(missing_ok=True)
        raise
    if digest.hexdigest() != sha256:
        partial.unlink(missing_ok=True)
        raise DumpError("the download's SHA-256 does not match the published one")
    partial.replace(target)


def stream_lines(path: Path) -> Iterator[str]:
    """The decompressed text of a `.zst` file, one line at a time, through the system
    `zstd` binary.
    """
    zstd = shutil.which("zstd")
    if zstd is None:
        raise DumpError("zstd is not installed")
    process = subprocess.Popen(  # noqa: S603 - fixed program, the path is an argument
        [zstd, "-dcq", "--", str(path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={},
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert process.stdout is not None  # noqa: S101
    try:
        yield from process.stdout
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.terminate()
        process.wait()
        stderr = process.stderr.read() if process.stderr else ""
        if process.stderr:
            process.stderr.close()
    if process.returncode not in (0, -15):
        raise DumpError(f"zstd failed: {stderr.strip()[:200]}")


def split_games(lines: Iterator[str]) -> Iterator[str]:
    """Whole games from PGN text: a game starts at an `[Event` line."""
    game: list[str] = []
    for line in lines:
        if line.startswith("[Event ") and game:
            yield "".join(game)
            game = []
        game.append(line)
    if game:
        yield "".join(game)
