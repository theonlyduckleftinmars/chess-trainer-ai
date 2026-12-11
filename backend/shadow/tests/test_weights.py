import hashlib
import io
import re
from pathlib import Path
from typing import BinaryIO

import pytest

from shadow import BACKEND, weights
from shadow.paths import REPO
from shadow.weights import PINS, Pin

PAYLOAD = b"not real weights"
PIN = Pin("tiny", "someone/tiny", "c" * 40, hashlib.sha256(PAYLOAD).hexdigest())


class Calls:
    def __init__(self, body: bytes = PAYLOAD) -> None:
        self.urls: list[str] = []
        self.body = body

    def __call__(self, url: str) -> BinaryIO:
        self.urls.append(url)
        return io.BytesIO(self.body)


def test_the_pins_are_the_files_the_image_build_checks() -> None:
    dockerfile = (BACKEND / "Dockerfile").read_text()
    built = re.findall(
        r"^ADD --checksum=sha256:(\w{64}) (\S+) /weights/(\w+)\.safetensors$",
        dockerfile,
        re.M,
    )

    assert sorted((n, u, s) for s, u, n in built) == sorted(
        (pin.name, pin.url, pin.sha256) for pin in PINS
    )
    assert [pin.name for pin in PINS] == ["blitz", "rapid"]
    assert all(re.fullmatch(r"[0-9a-f]{40}", pin.commit) for pin in PINS)
    assert all(pin.url.startswith("https://huggingface.co/") for pin in PINS)


def test_a_download_with_the_pinned_hash_is_kept(tmp_path: Path) -> None:
    opener = Calls()

    path = weights.fetch(PIN, tmp_path, opener)

    assert path == tmp_path / "tiny.safetensors"
    assert path.read_bytes() == PAYLOAD
    assert opener.urls == [PIN.url]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["tiny.safetensors"]


def test_a_download_with_another_hash_is_not_kept(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="pinned SHA-256"):
        weights.fetch(PIN, tmp_path, Calls(b"something else"))

    assert list(tmp_path.iterdir()) == []


def test_a_download_over_the_size_cap_is_stopped_and_not_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weights, "MAX_BYTES", 4)

    with pytest.raises(SystemExit, match="stopped"):
        weights.fetch(PIN, tmp_path, Calls())

    assert list(tmp_path.iterdir()) == []


def test_a_file_already_there_is_checked_and_not_downloaded_again(
    tmp_path: Path,
) -> None:
    (tmp_path / "tiny.safetensors").write_bytes(PAYLOAD)
    opener = Calls()

    assert weights.fetch(PIN, tmp_path, opener).read_bytes() == PAYLOAD
    assert opener.urls == []


def test_a_file_already_there_with_another_hash_is_refused_and_left_alone(
    tmp_path: Path,
) -> None:
    (tmp_path / "tiny.safetensors").write_bytes(b"planted")
    opener = Calls()

    with pytest.raises(SystemExit, match="not the pinned tiny file"):
        weights.fetch(PIN, tmp_path, opener)

    assert (tmp_path / "tiny.safetensors").read_bytes() == b"planted"
    assert opener.urls == []


def test_verified_gives_the_paths_only_when_every_file_has_its_pinned_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weights, "PINS", (PIN,))
    with pytest.raises(SystemExit, match="is missing"):
        weights.verified(tmp_path)
    (tmp_path / "tiny.safetensors").write_bytes(b"planted")
    with pytest.raises(SystemExit, match="not the pinned"):
        weights.verified(tmp_path)
    (tmp_path / "tiny.safetensors").write_bytes(PAYLOAD)

    assert weights.verified(tmp_path) == {"tiny": tmp_path / "tiny.safetensors"}


def test_the_command_downloads_into_a_new_folder_and_prints_each_hash(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(weights, "PINS", (PIN,))
    folder = tmp_path / "new" / "weights"

    weights.main([str(folder)], Calls())

    assert (
        capsys.readouterr().out
        == f"{folder.resolve()}/tiny.safetensors  {PIN.sha256}\n"
    )


def test_the_command_refuses_a_folder_inside_the_repo_and_a_wrong_usage() -> None:
    with pytest.raises(SystemExit, match="inside the repo"):
        weights.main([str(REPO / "data" / "maia2")], Calls())
    with pytest.raises(SystemExit, match="Usage"):
        weights.main([], Calls())
    assert not (REPO / "data" / "maia2" / "tiny.safetensors").exists()
