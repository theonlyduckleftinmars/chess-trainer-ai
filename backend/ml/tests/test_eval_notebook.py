import ast
import hashlib
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.eval_support import BACKEND
from tests.test_notebook import NOTEBOOKS, cell_with, source

DOCKERFILE = (BACKEND / "Dockerfile").read_text()


def cells() -> list[str]:
    notebook = json.loads((NOTEBOOKS / "eval.ipynb").read_text())
    return [source(c) for c in notebook["cells"]]


def position(marker: str) -> int:
    found = [n for n, text in enumerate(cells()) if marker in text]
    assert len(found) == 1
    return found[0]


@pytest.mark.parametrize(
    "marker",
    ["UV_VERSION", 'drive.mount("/content/drive")', "shutil.copyfile(", "def run("],
)
def test_the_eval_notebook_shares_its_setup_cells_with_the_data_notebook(
    marker: str,
) -> None:
    assert cell_with(marker, "eval") == cell_with(marker)


def test_the_settings_cell_names_the_folders_the_subsample_and_the_once_rule() -> None:
    settings = cell_with("PER_CELL = ", "eval")

    for line in (
        'RUN_NAME = "train-a"',
        'EXPORT_NAME = "export-a"',
        'REPORT_NAME = "eval-a"',
        "PER_CELL = None",
        "BREAK_LOCK = False",
    ):
        assert line in settings
    assert "scored once" in settings and "at least 10,000" in settings
    assert "DRY_RUN" not in settings
    assert "BENCHMARK_NAME" not in settings and "Drive folder" not in settings.lower()


def test_a_dead_run_may_reuse_its_folder_and_new_names_are_for_new_exports() -> None:
    settings = re.sub(r"\s*#\s*", " ", cell_with("PER_CELL = ", "eval"))

    assert "A run that died wrote no report and can use its folder again" in settings
    assert "only for a new export" in settings
    assert "every new try" not in settings and "second try" not in settings


def flat(marker: str) -> str:
    return re.sub(r"\s*#\s*", " ", cell_with(marker, "eval"))


def test_the_notebook_says_a_rerun_after_a_dropped_session_continues() -> None:
    settings, job = flat("PER_CELL = "), flat('"ml.evaluate"')

    assert "continues from what it saved in that folder" in settings
    assert "once, at the end" in job and "run this cell again" in job
    assert "it continues where it stopped" in job
    assert "BREAK_LOCK = True once" in job
    assert "a second scoring" not in job


def test_the_notebook_says_stockfish_runs_first_and_its_rate_shows_early() -> None:
    job = flat('"ml.evaluate"')

    assert "Stockfish plays first" in job
    assert "the rate and the minutes left every 30 seconds" in job
    assert "within a few minutes" in job
    assert "cannot resume" not in job and "not resumable" not in job


def test_per_cell_is_set_before_the_first_run_and_leaves_stockfish_alone() -> None:
    settings = flat("PER_CELL = ")

    assert "Set it before the first run" in settings
    assert "delete the scores-*.json files" in settings
    assert "Stockfish's saved results are kept" in settings
    assert "the first lines of the scoring cell" not in settings


def test_one_cell_installs_the_train_and_eval_groups_and_nothing_else() -> None:
    install = cell_with('run(UV, "sync", "--locked", "--group", "train"', "eval")

    assert '"--group", "eval")' in install
    assert install.count("run(") == 1


def test_the_jobs_run_in_order_export_then_maia_then_scoring() -> None:
    order = [
        position('"ml.export"'),
        position("MAIA_WEIGHTS = {"),
        position('"-I"'),
        position("STOCKFISH_SHA256 = "),
        position('"ml.evaluate"'),
        position("report.txt"),
    ]

    assert order == sorted(order)
    for marker in ('"ml.export"', '"ml.evaluate"'):
        flat = re.sub(r"\s+", "", cell_with(marker, "eval"))
        assert (
            f'run(UV,"run","--locked","--group","train","--group","eval","python","-m",{marker}'
            in flat
        )


def dockerfile_adds() -> dict[str, tuple[str, str]]:
    found = re.findall(
        r"^ADD --checksum=sha256:([0-9a-f]{64}) (\S+) (\S+)$", DOCKERFILE, re.M
    )
    return {destination: (url, sha) for sha, url, destination in found}


def test_maia_weights_are_the_dockerfiles_files_checked_before_they_are_written() -> (
    None
):
    weights = cell_with("MAIA_WEIGHTS = {", "eval")
    tree = ast.parse(weights)
    wanted = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign) and node.targets[0].id == "MAIA_WEIGHTS"  # type: ignore[attr-defined]
    )
    adds = dockerfile_adds()

    assert set(wanted) == {"blitz", "rapid"}
    for name, (url, sha) in wanted.items():
        assert adds[f"/weights/{name}.safetensors"] == (url, sha)
    assert weights.index("hashlib.sha256(weights)") < weights.index("write_bytes")


def test_stockfish_is_the_dockerfiles_download_checked_before_it_is_written() -> None:
    stockfish = cell_with("STOCKFISH_SHA256 = ", "eval")
    url, sha = dockerfile_adds()["/stockfish.tar.gz"]
    namespace: dict[str, Any] = {}
    constants = "\n".join(
        line for line in stockfish.splitlines() if line.startswith("STOCKFISH_VERSION")
    )
    exec(constants, namespace)  # noqa: S102

    assert f"STOCKFISH_SHA256 = {json.dumps(sha)}" in stockfish
    assert url == (
        "https://github.com/official-stockfish/Stockfish/releases/download/"
        f"{namespace['STOCKFISH_VERSION']}/stockfish-linux-x86-64-universal.tar.gz"
    )
    assert (
        'STOCKFISH_MEMBER = "stockfish/stockfish-linux-x86-64-universal"' in stockfish
    )
    assert stockfish.index("hashlib.sha256(archive)") < stockfish.index("write_bytes")
    assert "chmod(0o755)" in stockfish


class Recorder:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def __call__(self, *command: object) -> None:
        self.commands.append([str(part) for part in command])


def names(tmp_path: Path, **changes: Any) -> dict[str, Any]:
    base = tmp_path / "drive"
    (base / "export-a").mkdir(parents=True)
    (base / "export-a" / "export.json").write_text("{}")
    return {
        "BASE": base,
        "WORK": tmp_path / "work",
        "CODE": tmp_path / "code",
        "UV": "uv",
        "zip_sha256": "a" * 64,
        "commit": "b" * 40,
        "RUN_NAME": "train-a",
        "EXPORT_NAME": "export-a",
        "BREAK_LOCK": False,
        "run": Recorder(),
        "print": lambda *_: None,
        **changes,
    }


def test_the_export_job_gets_the_best_checkpoint_the_fixture_and_a_new_folder(
    tmp_path: Path,
) -> None:
    namespace = names(tmp_path, BREAK_LOCK=True)
    exec(cell_with('"ml.export"', "eval"), namespace)  # noqa: S102

    (command,) = namespace["run"].commands
    assert command[:8] == [
        "uv",
        "run",
        "--locked",
        "--group",
        "train",
        "--group",
        "eval",
        "python",
    ]
    assert command[8:10] == ["-m", "ml.export"]
    flags = dict(zip(command[10::2], command[11::2], strict=False))
    assert flags["--checkpoint"] == str(tmp_path / "drive" / "train-a" / "best.pt")
    assert flags["--fixture"].endswith("backend/tests/fixtures/maia2_reference.json")
    assert flags["--out-dir"] == str(tmp_path / "drive" / "export-a")
    assert flags["--zip-sha256"] == "a" * 64 and flags["--commit"] == "b" * 40
    assert command[-1] == "--break-lock"


@pytest.mark.parametrize("per_cell", [10_000, None])
def test_the_scoring_job_scores_the_whole_split_unless_a_subsample_is_set(
    tmp_path: Path, per_cell: int | None
) -> None:
    namespace = names(
        tmp_path,
        PER_CELL=per_cell,
        REPORT_NAME="eval-a",
        DATA_FOLDER="data",
        MAIA_MODELS=tmp_path / "drive" / "maia2",
        STOCKFISH=tmp_path / "stockfish",
        os=__import__("os"),
    )
    exec(cell_with('"ml.export"', "eval"), namespace)  # noqa: S102
    exec(cell_with('"ml.evaluate"', "eval"), namespace)  # noqa: S102

    command = namespace["run"].commands[-1]
    arguments = command[command.index("ml.evaluate") + 1 :]
    flags = dict(zip(arguments, arguments[1:], strict=False))
    assert flags["--maia-dir"] == str(tmp_path / "drive" / "maia2")
    assert flags["--ours-dir"] == str(tmp_path / "drive" / "export-a")
    assert flags["--out-dir"] == str(tmp_path / "drive" / "eval-a")
    assert flags["--stockfish"] == str(tmp_path / "stockfish")
    assert "--whole-split" not in arguments
    assert flags.get("--per-cell") == (None if per_cell is None else "10000")
    assert flags["--benchmark"] == str(
        tmp_path / "code" / "backend" / "tests" / "fixtures" / "benchmark_games.json"
    )
    assert "--break-lock" not in arguments


def test_the_maia_export_runs_the_locked_project_in_isolated_mode() -> None:
    maia = cell_with('"-I"', "eval")

    assert 'run(UV, "sync", "--locked", "--project", MAIA_PROJECT)' in maia
    assert '"--locked"' in maia and 'MAIA_PROJECT / "export.py"' in maia


def test_the_last_cell_prints_the_report() -> None:
    assert '(REPORT_FOLDER / "report.txt").read_text()' in cells()[-1]


MAIA_FILES = ("blitz.onnx", "rapid.onnx", "LICENSE-maia2")


def no_download(*arguments: Any, **keywords: Any) -> Any:
    raise RuntimeError("a download was attempted")


def maia_cells(tmp_path: Path, kept: bool) -> dict[str, Any]:
    """The namespace after the cell that names Maia-2's folder, with the files on Drive
    or not. Nothing can be downloaded.
    """
    folder = tmp_path / "drive" / "maia2"
    if kept:
        folder.mkdir(parents=True)
        for name in MAIA_FILES:
            (folder / name).write_text(f"kept {name}")
    namespace = {
        "BASE": tmp_path / "drive",
        "WORK": tmp_path / "work",
        "Path": Path,
        "hashlib": hashlib,
        "urllib": SimpleNamespace(request=SimpleNamespace(urlopen=no_download)),
        "print": lambda *_: None,
    }
    if kept:
        exec(cell_with("MAIA_WEIGHTS = {", "eval"), namespace)  # noqa: S102
    return namespace


def test_maia_2_that_is_kept_on_drive_is_neither_downloaded_nor_exported(
    tmp_path: Path,
) -> None:
    namespace = maia_cells(tmp_path, kept=True)
    namespace.update(
        {"CODE": tmp_path / "code", "UV": "uv", "run": Recorder(), "os": os}
    )

    exec(cell_with('"-I"', "eval"), namespace)  # noqa: S102

    assert namespace["MAIA_KEPT"] is True
    assert list((tmp_path / "work" / "maia" / "weights").iterdir()) == []
    assert namespace["run"].commands == []
    kept = tmp_path / "drive" / "maia2"
    assert [(kept / n).read_text() for n in MAIA_FILES] == [
        f"kept {n}" for n in MAIA_FILES
    ]


def test_maia_2_that_is_not_on_drive_is_downloaded_exported_and_then_kept(
    tmp_path: Path,
) -> None:
    namespace = maia_cells(tmp_path, kept=False)
    with pytest.raises(RuntimeError, match="a download was attempted"):
        exec(cell_with("MAIA_WEIGHTS = {", "eval"), namespace)  # noqa: S102

    kept_state = maia_cells(tmp_path, kept=True)
    for name in MAIA_FILES:
        (tmp_path / "drive" / "maia2" / name).unlink()
    renamed: list[str] = []

    def replace(source: Path, target: Path) -> None:
        renamed.append(Path(target).name)
        os.replace(source, target)

    class Exporter(Recorder):
        def __call__(self, *command: object) -> None:
            super().__call__(*command)
            if "export.py" in str(command[-3]):
                models = Path(str(command[-1]))
                models.mkdir(parents=True)
                for name in MAIA_FILES:
                    (models / name).write_text(f"exported {name}")

    kept_state.update(
        {
            "MAIA_KEPT": False,
            "CODE": tmp_path / "code",
            "UV": "uv",
            "run": Exporter(),
            "os": SimpleNamespace(replace=replace),
        }
    )
    exec(cell_with('"-I"', "eval"), kept_state)  # noqa: S102

    folder = tmp_path / "drive" / "maia2"
    assert sorted(p.name for p in folder.iterdir()) == sorted(MAIA_FILES)
    assert [(folder / n).read_text() for n in MAIA_FILES] == [
        f"exported {n}" for n in MAIA_FILES
    ]
    assert renamed == list(MAIA_FILES) and renamed[-1] == "LICENSE-maia2"
    assert len(kept_state["run"].commands) == 2


def test_the_guidance_says_what_a_new_session_finds_and_why_files_are_kept() -> None:
    settings = flat("PER_CELL = ")
    export = flat('"ml.export"')
    maia = flat("MAIA_WEIGHTS = {")

    assert "found where they were left" in settings
    assert "already holds an export of this same checkpoint" in export
    assert "left as it is" in export
    assert "not byte for byte the same" in maia and "kept on Drive" in maia
