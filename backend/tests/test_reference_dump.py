import hashlib
import shutil
import subprocess
from collections.abc import Generator
from pathlib import Path
from typing import cast

import pytest

from scripts import reference_dump as dump
from tests.reference_games import pgn
from tests.site_server import reply, site_server

BODY = b"a file of bytes\n" * 100
SHA = hashlib.sha256(BODY).hexdigest()


def test_download_is_checked_and_kept(tmp_path: Path) -> None:
    with site_server() as server:
        server.routes["/standard/file.zst"] = reply(200, BODY)
        base = server.url + "/standard/"
        target = tmp_path / "file.zst"
        dump.fetch(base + "file.zst", target, SHA, base)
    assert target.read_bytes() == BODY
    assert not target.with_name("file.zst.part").exists()


def test_a_wrong_checksum_is_refused_and_leaves_nothing(tmp_path: Path) -> None:
    with site_server() as server:
        server.routes["/standard/file.zst"] = reply(200, BODY)
        base = server.url + "/standard/"
        with pytest.raises(dump.DumpError, match="does not match"):
            dump.fetch(base + "file.zst", tmp_path / "file.zst", "0" * 64, base)
    assert list(tmp_path.iterdir()) == []


def test_a_file_already_there_is_checked_not_downloaded(tmp_path: Path) -> None:
    target = tmp_path / "file.zst"
    target.write_bytes(BODY)
    dump.fetch(
        "https://host.example/x/file.zst", target, SHA, "https://host.example/x/"
    )
    with pytest.raises(dump.DumpError, match="wrong"):
        dump.fetch(
            "https://host.example/x/file.zst",
            target,
            "1" * 64,
            "https://host.example/x/",
        )


def test_a_redirect_is_not_followed(tmp_path: Path) -> None:
    with site_server() as server:
        server.routes["/standard/file.zst"] = reply(
            302, b"", {"Location": server.url + "/elsewhere"}
        )
        server.routes["/elsewhere"] = reply(200, BODY)
        base = server.url + "/standard/"
        with pytest.raises(dump.DumpError, match="HTTP 302"):
            dump.fetch(base + "file.zst", tmp_path / "file.zst", SHA, base)
        assert [r["path"] for r in server.requests] == ["/standard/file.zst"]
    assert list(tmp_path.iterdir()) == []


def test_a_missing_file_is_a_clear_error(tmp_path: Path) -> None:
    with site_server() as server:
        base = server.url + "/standard/"
        with pytest.raises(dump.DumpError, match="HTTP 404"):
            dump.fetch(base + "nope.zst", tmp_path / "nope.zst", SHA, base)


def test_a_download_over_the_cap_is_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dump, "MAX_DUMP_BYTES", 10)
    with site_server() as server:
        server.routes["/standard/file.zst"] = reply(200, BODY)
        base = server.url + "/standard/"
        with pytest.raises(dump.DumpError, match="larger"):
            dump.fetch(base + "file.zst", tmp_path / "file.zst", SHA, base)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "url",
    [
        "http://database.lichess.org/standard/x.zst",
        "https://database.lichess.org.evil.example/standard/x.zst",
        "https://database.lichess.org@evil.example/standard/x.zst",
        "https://database.lichess.org/broadcast/x.zst",
        "file:///etc/passwd",
    ],
)
def test_only_the_pinned_host_and_folder_are_allowed(url: str, tmp_path: Path) -> None:
    with pytest.raises(dump.DumpError, match="refusing"):
        dump.fetch(url, tmp_path / "x.zst", SHA)
    assert list(tmp_path.iterdir()) == []


def test_games_are_split_at_each_event() -> None:
    text = pgn("one") + pgn("two") + pgn("three")
    games = list(dump.split_games(iter(text.splitlines(keepends=True))))
    assert len(games) == 3
    assert all(game.startswith("[Event ") for game in games)
    assert "lichess.org/two" in games[1]


@pytest.mark.skipif(shutil.which("zstd") is None, reason="needs the zstd binary")
def test_zstd_text_is_streamed_and_a_bad_file_is_an_error(tmp_path: Path) -> None:
    plain = tmp_path / "games.pgn"
    plain.write_text(pgn("one") + pgn("two"))
    subprocess.run(["zstd", "-q", str(plain)], check=True)  # noqa: S603, S607
    text = "".join(dump.stream_lines(tmp_path / "games.pgn.zst"))
    assert text == plain.read_text()
    bad = tmp_path / "bad.zst"
    bad.write_bytes(b"not zstd at all")
    with pytest.raises(dump.DumpError, match="zstd failed"):
        list(dump.stream_lines(bad))


@pytest.mark.skipif(shutil.which("zstd") is None, reason="needs the zstd binary")
def test_stopping_early_ends_zstd(tmp_path: Path) -> None:
    plain = tmp_path / "games.pgn"
    plain.write_text("line\n" * 100_000)
    subprocess.run(["zstd", "-q", str(plain)], check=True)  # noqa: S603, S607
    lines = cast(Generator[str], dump.stream_lines(tmp_path / "games.pgn.zst"))
    assert next(lines) == "line\n"
    lines.close()


def test_missing_zstd_is_a_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    with pytest.raises(dump.DumpError, match="not installed"):
        list(dump.stream_lines(tmp_path / "x.zst"))
