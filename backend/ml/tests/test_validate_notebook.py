import json
import os
import re
from pathlib import Path

import pytest

from tests.test_eval_notebook import names
from tests.test_notebook import NOTEBOOKS, cell_with, source


def cells() -> list[str]:
    notebook = json.loads((NOTEBOOKS / "validate.ipynb").read_text())
    return [source(c) for c in notebook["cells"]]


def flat(marker: str) -> str:
    return re.sub(r"\s*#\s*", " ", cell_with(marker, "validate"))


@pytest.mark.parametrize(
    "marker",
    [
        "UV_VERSION",
        'drive.mount("/content/drive")',
        "shutil.copyfile(",
        "def run(",
        'run(UV, "sync", "--locked", "--group", "train"',
        "MAIA_WEIGHTS = {",
        '"-I"',
    ],
)
def test_the_validation_notebook_shares_its_setup_and_maia_cells_with_the_eval_one(
    marker: str,
) -> None:
    assert cell_with(marker, "validate") == cell_with(marker, "eval")


def test_it_never_calls_the_evaluation_or_stockfish_and_reads_no_test_shard() -> None:
    code = "\n".join(
        line
        for text in cells()
        for line in text.splitlines()
        if not line.lstrip().startswith("#")
    )

    assert "ml.evaluate" not in "\n".join(cells())
    assert "stockfish" not in code.lower()
    assert "test/" not in code and "scored.json" not in code
    assert "BENCHMARK" not in code and "--per-cell" not in code
    assert "PER_CELL" not in code


def test_the_jobs_run_in_order_export_then_maia_then_validation_then_the_report() -> (
    None
):
    markers = [
        '"ml.export"',
        "MAIA_WEIGHTS = {",
        '"-I"',
        '"ml.validate"',
        "validation-report.txt",
    ]
    found = [
        [n for n, text in enumerate(cells()) if marker in text] for marker in markers
    ]

    assert all(len(f) == 1 for f in found)
    assert [f[0] for f in found] == sorted(f[0] for f in found)
    assert found[-1][0] == len(cells()) - 1


def test_the_last_cell_prints_the_report_and_nothing_else_comes_back() -> None:
    assert (
        cells()[-1].splitlines()[-1]
        == 'print((VALIDATION_FOLDER / "validation-report.txt").read_text())'
    )
    assert "only text to bring back" in cells()[-1]
    assert cell_with('"ml.validate"', "validate").count("print(") == 0


def test_the_settings_say_validation_once_per_run_and_how_a_dead_run_goes_on() -> None:
    settings = flat("VALIDATION_NAME = ")

    for line in (
        'RUN_NAME = "train-a"',
        'EXPORT_NAME = "export-a"',
        'VALIDATION_NAME = "validation-a"',
        "BREAK_LOCK = False",
    ):
        assert line in settings
    assert "validation split, never the test split" in settings
    assert "once for each finished training run" in settings
    assert "continues from what it saved in that folder" in settings
    assert "A new VALIDATION_NAME is only for a new export" in settings
    assert "DRY_RUN" not in settings and "PER_CELL" not in settings


def test_the_job_installs_nothing_and_runs_the_locked_eval_group_without_torch() -> (
    None
):
    job = re.sub(r"\s+", "", cell_with('"ml.validate"', "validate"))

    assert 'run(UV,"run","--locked","--group","eval","python","-m","ml.validate"' in job
    assert '"train"' not in job and '"sync"' not in job


def test_the_export_job_is_evals_without_the_benchmark_file() -> None:
    mine, theirs = (
        cell_with('"ml.export"', "validate"),
        cell_with('"ml.export"', "eval"),
    )

    assert mine == theirs.replace('BENCHMARK = FIXTURES / "benchmark_games.json"\n', "")
    assert "BENCHMARK" not in mine


def test_the_export_job_gets_the_best_checkpoint_the_fixture_and_a_new_folder(
    tmp_path: Path,
) -> None:
    namespace = names(tmp_path, BREAK_LOCK=True)
    exec(cell_with('"ml.export"', "validate"), namespace)  # noqa: S102

    (command,) = namespace["run"].commands
    assert command[8:10] == ["-m", "ml.export"]
    flags = dict(zip(command[10::2], command[11::2], strict=False))
    assert flags["--checkpoint"] == str(tmp_path / "drive" / "train-a" / "best.pt")
    assert flags["--out-dir"] == str(tmp_path / "drive" / "export-a")
    assert command[-1] == "--break-lock"


@pytest.mark.parametrize("break_lock", [False, True])
def test_the_validation_job_names_the_folders_and_no_split_stockfish_or_subsample(
    tmp_path: Path, break_lock: bool
) -> None:
    namespace = names(
        tmp_path,
        BREAK_LOCK=break_lock,
        VALIDATION_NAME="validation-a",
        DATA_FOLDER="data",
        MAIA_MODELS=tmp_path / "drive" / "maia2",
        os=os,
    )
    exec(cell_with('"ml.export"', "validate"), namespace)  # noqa: S102
    exec(cell_with('"ml.validate"', "validate"), namespace)  # noqa: S102

    command = namespace["run"].commands[-1]
    arguments = command[command.index("ml.validate") + 1 :]
    flags = dict(zip(arguments, arguments[1:], strict=False))
    assert flags["--data-dir"] == str(tmp_path / "drive" / "data")
    assert flags["--ours-dir"] == str(tmp_path / "drive" / "export-a")
    assert flags["--maia-dir"] == str(tmp_path / "drive" / "maia2")
    assert flags["--out-dir"] == str(tmp_path / "drive" / "validation-a")
    assert flags["--fixture"].endswith("maia2_reference.json")
    assert flags["--zip-sha256"] == "a" * 64 and flags["--commit"] == "b" * 40
    assert not {"--split", "--per-cell", "--stockfish", "--benchmark"} & set(arguments)
    assert ("--break-lock" in arguments) is break_lock
    assert namespace["VALIDATION_FOLDER"] == tmp_path / "drive" / "validation-a"


def test_the_notebook_comments_say_what_stops_the_job_before_it_scores() -> None:
    job = flat('"ml.validate"')

    assert "stops before it scores anything unless" in job
    assert "validation shards hold exactly the rows the manifest counts" in job
    assert "needs no torch, no Stockfish and no test shard" in job
    assert "it continues where it stopped" in job
