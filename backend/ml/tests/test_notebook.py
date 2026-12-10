import _thread
import ast
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import pytest

NOTEBOOKS = Path(__file__).resolve().parents[1] / "notebooks"
ALLOWED_METADATA = {"kernelspec", "language_info"}


def notebooks() -> list[Path]:
    return sorted(NOTEBOOKS.glob("*.ipynb"))


def source(cell: dict[str, Any]) -> str:
    return "".join(cell["source"])


def test_every_notebook_is_committed_clean_with_code_cells_only() -> None:
    assert [p.name for p in notebooks()] == [
        "data.ipynb",
        "eval.ipynb",
        "train.ipynb",
        "validate.ipynb",
    ]
    for path in notebooks():
        text = path.read_text()
        notebook = json.loads(text)

        assert notebook["nbformat"] == 4
        assert set(notebook["metadata"]) <= ALLOWED_METADATA
        assert "colab" not in text.lower().replace("google.colab", "")
        assert notebook["cells"]
        for cell in notebook["cells"]:
            assert cell["cell_type"] == "code"
            assert cell["outputs"] == []
            assert cell["execution_count"] is None
            assert cell["metadata"] == {}
            assert set(cell) == {
                "cell_type",
                "execution_count",
                "metadata",
                "outputs",
                "source",
            }


def test_the_code_cells_are_plain_python_without_shell_or_magic_lines() -> None:
    for path in notebooks():
        for cell in json.loads(path.read_text())["cells"]:
            text = source(cell)
            ast.parse(text)

            assert not re.search(r"^\s*[!%]", text, re.M)
            assert "pip install" not in text
            assert "pip3" not in text


def test_the_data_notebook_installs_uv_by_hash_and_runs_the_locked_job() -> None:
    notebook = json.loads((NOTEBOOKS / "data.ipynb").read_text())
    code = "\n".join(source(cell) for cell in notebook["cells"])

    assert 'UV_VERSION = "0.13.13"' in code
    assert re.search(r'UV_SHA256 = "[0-9a-f]{64}"', code)
    assert code.index("hashlib.sha256(archive)") < code.index("UV.write_bytes")
    assert 'drive.mount("/content/drive")' in code
    assert code.count("MyDrive") == 1
    assert "shutil.copyfile(BASE / ZIP_NAME" in code
    assert 'print("Zip SHA-256:"' in code and 'print("Commit:"' in code
    assert 'run(UV, "sync", "--locked")' in code
    assert '"run", "--locked", "python", "-m", "ml.data"' in code
    assert '"--shards", "1"' in code
    assert "DRY_RUN = True" in code


def cell_with(marker: str, name: str = "data") -> str:
    notebook = json.loads((NOTEBOOKS / f"{name}.ipynb").read_text())
    found = [source(c) for c in notebook["cells"] if marker in source(c)]
    assert len(found) == 1
    return found[0]


def test_the_settings_cell_has_the_lock_override_and_the_new_folder_rule() -> None:
    settings = cell_with("DRY_RUN = True")

    assert "BREAK_LOCK = False" in settings
    assert "new DATA_FOLDER" in settings


def test_the_settings_cell_names_the_data_folder_and_the_frozen_one() -> None:
    settings = cell_with("DRY_RUN = True")

    assert 'DATA_FOLDER = "data-c"' in settings
    assert 'FROZEN_FROM = "data"' in settings
    assert "dry run too" in settings


def test_the_job_cell_passes_the_frozen_folder_and_the_card_is_the_new_ones() -> None:
    job = cell_with('"ml.data"')
    card = cell_with("data_card.txt")

    assert '"--out-dir",\n    BASE / DATA_FOLDER,' in job
    assert '"--frozen-from",\n    BASE / FROZEN_FROM,' in job
    assert 'BASE / "data"' not in job and 'BASE / "data"' not in card
    assert 'BASE / DATA_FOLDER / "data_card.txt"' in card


def test_the_job_cell_passes_the_override_only_when_asked_and_tells_the_truth() -> None:
    job = cell_with('"ml.data"')

    assert 'if BREAK_LOCK:\n    arguments += ["--break-lock"]' in job
    assert "Interrupting this cell stops the job" in job
    assert "safe to stop" not in job


def test_installing_is_a_cell_of_its_own_so_the_helper_can_be_tested() -> None:
    assert 'run(UV, "sync", "--locked")' not in cell_with("def run(")
    assert cell_with('run(UV, "sync", "--locked")').count("run(") == 1


CHILD = """
import pathlib, signal, sys, time
signal.signal(signal.SIGINT, signal.default_int_handler)
try:
    print("ready", flush=True)
    time.sleep(60)
finally:
    pathlib.Path(sys.argv[1]).write_text("let go")
"""


def helper(tmp_path: Path, printed: Any) -> Any:
    (tmp_path / "backend" / "ml").mkdir(parents=True)
    namespace: dict[str, Any] = {"CODE": tmp_path, "print": printed}
    exec(compile(cell_with("def run("), "cell", "exec"), namespace)  # noqa: S102
    return namespace["run"]


def test_interrupting_the_cell_interrupts_the_command_and_waits_for_it(
    tmp_path: Path,
) -> None:
    marker = tmp_path / "marker"
    seen: list[str] = []

    def printed(line: str, end: str = "") -> None:
        seen.append(line)
        _thread.interrupt_main()

    run = helper(tmp_path, printed)
    with pytest.raises(KeyboardInterrupt):
        run(sys.executable, "-c", CHILD, marker)

    assert seen == ["ready\n"]
    assert marker.read_text() == "let go"


def test_a_command_that_ignores_the_interrupt_is_ended_after_the_grace_period(
    tmp_path: Path,
) -> None:
    stubborn = (
        "import os, signal, time\n"
        "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "print(os.getpid(), flush=True)\n"
        "time.sleep(120)\n"
    )
    seen: list[str] = []

    def printed(line: str, end: str = "") -> None:
        seen.append(line)
        _thread.interrupt_main()

    run = helper(tmp_path, printed)
    run.__globals__["GRACE_SECONDS"] = 0.5
    with pytest.raises(KeyboardInterrupt):
        run(sys.executable, "-c", stubborn)

    with pytest.raises(ProcessLookupError):
        os.kill(int(seen[0]), 0)


STREAMING_CHILD = """
import pathlib, sys, time
print("first line")
gate = pathlib.Path(sys.argv[1])
end = time.monotonic() + 5
while not gate.exists() and time.monotonic() < end:
    time.sleep(0.05)
sys.exit(0 if gate.exists() else 7)
"""


def test_a_line_reaches_the_cell_while_the_command_is_still_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PYTHONUNBUFFERED", raising=False)
    gate = tmp_path / "gate"
    seen: list[str] = []

    def printed(line: str, end: str = "") -> None:
        seen.append(line)
        gate.write_text("open")

    run = helper(tmp_path, printed)
    run(sys.executable, "-c", STREAMING_CHILD, gate)

    assert seen == ["first line\n"]


def test_a_command_that_fails_stops_the_cell_and_one_that_works_shows_its_lines(
    tmp_path: Path,
) -> None:
    lines: list[str] = []
    run = helper(tmp_path, lambda line, end="": lines.append(line))

    run(sys.executable, "-c", "print('one'); print('two')")
    assert lines == ["one\n", "two\n"]
    with pytest.raises(SystemExit, match="code 3"):
        run(sys.executable, "-c", "raise SystemExit(3)")


def test_the_data_notebook_installs_without_the_train_group() -> None:
    data = "\n".join(
        source(c) for c in json.loads((NOTEBOOKS / "data.ipynb").read_text())["cells"]
    )

    assert "--group" not in data and "torch" not in data


@pytest.mark.parametrize(
    "marker",
    ["UV_VERSION", 'drive.mount("/content/drive")', "shutil.copyfile(", "def run("],
)
def test_the_train_notebook_shares_its_setup_cells_with_the_data_notebook(
    marker: str,
) -> None:
    assert cell_with(marker, "train") == cell_with(marker)


def test_the_train_settings_cell_has_the_plan_the_run_folder_and_the_override() -> None:
    settings = cell_with("PLAN = ", "train")

    assert 'PLAN = "a"' in settings and 'RUN_NAME = "train-a"' in settings
    assert "BREAK_LOCK = False" in settings
    assert "new RUN_NAME" in settings and "DRY_RUN" not in settings


def test_the_train_settings_cell_names_the_trial_plans_the_workers_and_the_stop() -> (
    None
):
    settings = cell_with("PLAN = ", "train")

    assert "WORKERS = 2" in settings and "STOP_AFTER_EPOCH = None" in settings
    for plan in ("b-gate", "b-head", "b-both"):
        assert f'"{plan}"' in settings
    assert "CPU" in settings


def test_the_train_notebook_installs_the_train_group_in_a_cell_of_its_own() -> None:
    install = cell_with('run(UV, "sync"', "train")

    assert 'run(UV, "sync", "--locked", "--group", "train")' in install
    assert install.count("run(") == 1


def test_the_train_job_cell_runs_the_locked_job_on_a_gpu_and_tells_the_truth() -> None:
    job = cell_with('"ml.train"', "train")

    assert '"run", "--locked", "--group", "train", "python", "-m", "ml.train"' in job
    assert re.search(r'"--device",\s+"cuda"', job)
    assert 'if BREAK_LOCK:\n    arguments += ["--break-lock"]' in job
    assert "Interrupting this cell stops the job" in job
    assert "safe to stop" not in job
    assert "RUN_FOLDER = BASE / RUN_NAME" in job


def test_the_train_notebook_ends_by_printing_the_run_file() -> None:
    assert '"run.json"' in cell_with("RUN_FOLDER / ", "train")


def execute(cell: str, namespace: dict[str, Any]) -> None:
    exec(compile(cell, "cell", "exec"), namespace)  # noqa: S102


class FakeTimer:
    def __init__(self, delay: float, function: Any) -> None:
        self.delay, self.function = delay, function
        self.daemon, self.started, self.cancelled = False, False, False

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.cancelled = True


class Smi:
    def __init__(self, path: str | None) -> None:
        self.path = path
        self.calls: list[list[str]] = []

    def which(self, name: str) -> str | None:
        assert name == "nvidia-smi"
        return self.path

    def run(self, command: list[str], **options: Any) -> Any:
        self.calls.append(command)
        return type("Shown", (), {"stdout": "GPU 0: busy\n"})()


def train_namespace(shown: list[str], smi: Smi, **settings: Any) -> dict[str, Any]:
    def printed(*parts: Any, end: str = "\n") -> None:
        shown.append(" ".join(str(part) for part in parts))

    namespace: dict[str, Any] = {
        "print": printed,
        "shutil": smi,
        "subprocess": smi,
        "os": os,
        "BASE": Path("/drive"),
        "WORK": Path("/disk"),
        "RUN_NAME": "trial",
        "DATA_FOLDER": "data",
        "PLAN": "b-both",
        "zip_sha256": "a" * 64,
        "commit": "b" * 40,
        "UV": Path("/uv"),
        "BREAK_LOCK": False,
        "WORKERS": 2,
        "STOP_AFTER_EPOCH": None,
        **settings,
    }
    execute(cell_with("READING_AFTER_SECONDS = ", "train"), namespace)
    return namespace


def run_job(namespace: dict[str, Any], fake_run: Any) -> list[FakeTimer]:
    timers: list[FakeTimer] = []

    def make(delay: float, function: Any) -> FakeTimer:
        timers.append(FakeTimer(delay, function))
        return timers[-1]

    namespace["threading"] = type("Fake", (), {"Timer": staticmethod(make)})
    namespace["run"] = fake_run
    execute(cell_with('"ml.train"', "train"), namespace)
    return timers


def test_the_job_cell_passes_the_workers_and_the_stop_only_when_they_are_set() -> None:
    commands: list[tuple[Any, ...]] = []

    run_job(train_namespace([], Smi(None)), lambda *c: commands.append(c))
    run_job(
        train_namespace([], Smi(None), WORKERS=6, STOP_AFTER_EPOCH=1),
        lambda *c: commands.append(c),
    )

    plain, trial = (list(map(str, c)) for c in commands)
    assert plain[plain.index("--workers") + 1] == "2"
    assert "--stop-after-epoch" not in plain
    assert trial[trial.index("--workers") + 1] == "6"
    assert trial[trial.index("--stop-after-epoch") + 1] == "1"
    assert trial[trial.index("--plan") + 1] == "b-both"
    assert "--break-lock" not in trial


def test_one_gpu_reading_is_scheduled_for_the_job_and_cancelled_if_it_ends_first() -> (
    None
):
    shown: list[str] = []
    namespace = train_namespace(shown, Smi(None))

    (timer,) = run_job(namespace, lambda *c: None)

    assert timer.delay == namespace["READING_AFTER_SECONDS"] == 600
    assert timer.function is namespace["read_gpu"]
    assert timer.daemon and timer.started and timer.cancelled
    assert any("No nvidia-smi reading was taken" in line for line in shown)
    assert any(
        re.fullmatch(r"Wall time of this session: \d+\.\d minutes", n) for n in shown
    )
    assert any(line.startswith("CPUs in this runtime:") for line in shown)


def test_a_reading_taken_during_the_job_is_shown_and_not_reported_missing() -> None:
    shown: list[str] = []
    smi = Smi("/usr/bin/nvidia-smi")
    namespace = train_namespace(shown, smi)

    def job_with_reading(*command: Any) -> None:
        namespace["read_gpu"]()

    run_job(namespace, job_with_reading)

    assert smi.calls == [["/usr/bin/nvidia-smi"]]
    assert any(line == "nvidia-smi reading:\nGPU 0: busy\n" for line in shown)
    assert not any("No nvidia-smi reading" in line for line in shown)


def test_no_nvidia_smi_is_said_and_the_wall_time_is_shown_when_the_job_fails() -> None:
    shown: list[str] = []
    namespace = train_namespace(shown, Smi(None))

    def fails(*command: Any) -> None:
        namespace["read_gpu"]()
        raise SystemExit("The command failed with code 1.")

    with pytest.raises(SystemExit):
        run_job(namespace, fails)

    assert "nvidia-smi is not in this runtime" in shown
    assert any(line.startswith("Wall time of this session:") for line in shown)
