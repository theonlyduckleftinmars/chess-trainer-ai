import json
import subprocess
import sys
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
HEAVY = ("numpy", "onnxruntime", "app.maia", "app.maia_encoding")


def fresh(code: str) -> Any:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(done.stdout)


def test_the_api_and_the_workers_never_import_numpy_or_onnx_runtime() -> None:
    code = f"""
import json, sys
import app.main, app.worker, app.analysis_job, app.analysis_store, app.games
print(json.dumps([name for name in {HEAVY!r} if name in sys.modules]))
"""
    assert fresh(code) == []


def test_maia_is_imported_only_after_the_engine_has_finished() -> None:
    code = f"""
import json, sys
from uuid import uuid4
from app import analysis_job
from app.analysis_store import Claimed
from app.evals import Position

seen = {{}}
heavy = {HEAVY!r}


class Store:
    def claim(self, user_id, game_id):
        return Claimed("e2e4", False, "white", "lichess", "blitz", 1500)

    def save(self, user_id, game_id, positions, human_moves):
        seen["saved"] = human_moves

    def fail(self, user_id, game_id, code):
        seen["failed"] = code


def evaluate(moves, drawn):
    seen["while_the_engine_runs"] = [n for n in heavy if n in sys.modules]
    return [Position(cp=20, best="e2e4"), Position(cp=20, best="e7e5")]


analysis_job.run(uuid4(), uuid4(), Store(), evaluate, analysis_job.humanize)
seen["afterwards"] = [n for n in heavy if n in sys.modules]
print(json.dumps(seen))
"""
    seen = fresh(code)

    assert seen["while_the_engine_runs"] == []
    assert seen["saved"] == []
    assert "failed" not in seen
    assert "app.maia" in seen["afterwards"]


def test_only_one_module_touches_onnx_runtime() -> None:
    users = [
        path.name
        for path in sorted((BACKEND / "app").glob("*.py"))
        if "onnxruntime" in path.read_text()
    ]

    assert users == ["maia.py"]
    assert (BACKEND / "app" / "maia.py").read_text().count("onnxruntime") <= 3


def test_opening_a_model_switches_onnx_runtimes_telemetry_off_before_importing_it() -> (
    None
):
    code = """
import json, os, sys
from pathlib import Path
from app import maia

before = ["onnxruntime" in sys.modules, os.environ.get("ORT_DISABLE_TELEMETRY")]
try:
    maia.open_model(Path("/nonexistent/model.onnx"))
except Exception:
    pass
after = os.environ.get("ORT_DISABLE_TELEMETRY")
print(json.dumps([before, after, "onnxruntime" in sys.modules]))
"""
    before, after, imported = fresh(code)

    assert before == [False, None]
    assert after == "1"
    assert imported is True
