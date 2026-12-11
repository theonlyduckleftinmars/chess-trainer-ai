import json
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from app.engine import NODE_LIMIT
from app.evals import Position
from scripts import player_card_reference as script
from scripts import reference_dump, reference_review
from scripts.reference_config import DUMP_NAME
from tests.reference_games import pgn

pytestmark = pytest.mark.skipif(
    shutil.which("zstd") is None, reason="needs the zstd binary"
)


def evaluations(moves: Sequence[str], drawn: bool) -> list[Position]:
    return [Position(cp=0, best="a2a3") for _ in range(len(moves) + 1)]


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    games = [pgn(f"a{n}") for n in range(4)] + [pgn("r", 1650, 1610, "600+0")]
    plain = tmp_path / "games.pgn"
    plain.write_text("".join(games))
    subprocess.run(["zstd", "-q", str(plain)], check=True)  # noqa: S603, S607
    plain.unlink()

    def place(url: str, target: Path, sha256: str) -> None:
        shutil.copy(tmp_path / "games.pgn.zst", target)

    monkeypatch.setattr(reference_dump, "fetch", place)
    monkeypatch.setattr(reference_review, "evaluate_game", evaluations)
    return tmp_path


def run(folder: Path, *extra: str) -> int:
    return script.main(["--data-dir", str(folder), *extra])


def results(folder: Path) -> list[dict[str, object]]:
    [path] = folder.glob("results-*.jsonl")
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_a_run_reviews_the_sample_and_writes_the_reference(folder: Path) -> None:
    assert run(folder, "--groups", "1400", "--games", "3") == 0
    assert len(results(folder)) == 3
    output = json.loads((folder / "reference.json").read_text())
    [cell] = output["cells"]
    assert (cell["group"], cell["time_class"], cell["games"]) == (1400, "blitz", 3)
    assert (folder / DUMP_NAME).exists()


def test_a_run_can_be_stopped_and_resumed(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(folder, "--groups", "1400", "--games", "4", "--limit", "1") == 0
    assert len(results(folder)) == 1
    calls = []

    def counting(moves: Sequence[str], drawn: bool) -> list[Position]:
        calls.append(1)
        return evaluations(moves, drawn)

    monkeypatch.setattr(reference_review, "evaluate_game", counting)
    assert run(folder, "--groups", "1400", "--games", "4") == 0
    assert len(calls) == 3
    keys = [r["key"] for r in results(folder)]
    assert len(keys) == len(set(keys)) == 4


def test_only_the_chosen_groups_and_time_classes_are_reviewed(folder: Path) -> None:
    assert run(folder, "--groups", "1600", "--time-classes", "rapid") == 0
    assert [(r["group"], r["time_class"]) for r in results(folder)] == [(1600, "rapid")]


def test_the_report_can_be_made_again_without_the_dump(folder: Path) -> None:
    assert run(folder, "--groups", "1400", "--games", "2") == 0
    (folder / DUMP_NAME).unlink()
    (folder / "reference.json").unlink()
    assert run(folder, "--no-review") == 0
    assert json.loads((folder / "reference.json").read_text())["cells"]


@pytest.mark.parametrize(
    "args",
    [["--groups", "1500"], ["--games", "0"], ["--limit", "0"]],
)
def test_options_out_of_range_are_refused(
    folder: Path, args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(folder, *args) == 1
    assert capsys.readouterr().err.startswith("error:")
    assert not (folder / "reference.json").exists()


@pytest.mark.parametrize("args", [["--groups", "x"], ["--time-classes", "blitz,chess"]])
def test_options_that_do_not_parse_are_refused(folder: Path, args: list[str]) -> None:
    with pytest.raises(SystemExit):
        run(folder, *args)


def test_a_download_problem_is_an_error_not_a_crash(
    folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(url: str, target: Path, sha256: str) -> None:
        raise reference_dump.DumpError("the download failed")

    monkeypatch.setattr(reference_dump, "fetch", refuse)
    assert run(folder) == 1
    assert "the download failed" in capsys.readouterr().err


def test_results_are_kept_apart_when_the_settings_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = script.fingerprint()
    monkeypatch.setattr("scripts.player_card_reference.NODE_LIMIT", NODE_LIMIT + 1)
    assert script.fingerprint() != before
