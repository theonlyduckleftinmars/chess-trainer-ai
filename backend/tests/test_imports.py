import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[1]
HEAVY = ("numpy", "onnxruntime", "app.maia", "app.maia_encoding", "app.bot_play")


def without_the_switch() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}


def fresh(code: str, env: dict[str, str] | None = None) -> Any:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=BACKEND,
        env=env,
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
import app.bot_games, app.bot_job, app.bot_store, app.bot_rules
print(json.dumps([name for name in {HEAVY!r} if name in sys.modules]))
"""
    assert fresh(code) == []


def test_the_api_and_the_workers_never_import_the_scheduler() -> None:
    code = """
import json, sys
import app.main, app.worker, app.sync_job, app.analysis_job, app.syncs
import app.chess_accounts
print(json.dumps("app.scheduler" in sys.modules))
"""
    assert fresh(code) is False


def test_the_scheduler_is_imported_by_no_other_module() -> None:
    importers = [
        path.name
        for path in sorted((BACKEND / "app").glob("*.py"))
        if "scheduler" in path.read_text()
    ]

    assert importers == ["scheduler.py"]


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


def test_a_bot_game_loads_the_models_only_when_it_is_played() -> None:
    code = f"""
import json, sys
from uuid import uuid4
from app import bot_job
from app.bot_store import Claimed

seen = {{}}
heavy = {HEAVY!r}


class Store:
    def claim(self, user_id, game_id):
        return Claimed("blitz", "lichess", "white", 1500, 1900, 7)

    def save(self, user_id, game_id, moves, result, ending):
        seen["saved"] = [moves, result, ending]

    def fail(self, user_id, game_id, code):
        seen["failed"] = code


def play(claimed):
    seen["while_it_plays"] = [n for n in heavy if n in sys.modules]
    return ["f2f3", "e7e5", "g2g4", "d8h4"]


seen["before"] = [n for n in heavy if n in sys.modules]
bot_job.run(uuid4(), uuid4(), Store(), play)
print(json.dumps(seen))
"""
    seen = fresh(code)

    assert seen["before"] == seen["while_it_plays"] == []
    assert seen["saved"] == ["f2f3 e7e5 g2g4 d8h4", "black", "checkmate"]
    assert "failed" not in seen


def test_the_play_job_is_where_the_models_are_first_imported() -> None:
    code = f"""
import json, sys
from pathlib import Path
from app import bot_job, maia_files
from app.bot_store import Claimed

maia_files.MODELS_DIR = Path("/nonexistent")
try:
    bot_job.play_game_moves(Claimed("blitz", "lichess", "white", 1500, 1900, 7))
except Exception:
    pass
print(json.dumps([n for n in {HEAVY!r} if n in sys.modules]))
"""
    seen = fresh(code, {**os.environ, "ORT_DISABLE_TELEMETRY": "1"})

    assert "app.bot_play" in seen
    assert "app.maia" in seen


def test_only_one_module_touches_onnx_runtime() -> None:
    users = [
        path.name
        for path in sorted((BACKEND / "app").glob("*.py"))
        if "onnxruntime" in path.read_text()
    ]

    assert users == ["maia.py"]
    assert (BACKEND / "app" / "maia.py").read_text().count("onnxruntime") <= 3


def test_the_telemetry_switch_is_already_on_when_onnx_runtime_is_first_imported() -> (
    None
):
    code = """
import importlib.abc, json, os, sys
from pathlib import Path

seen = []


class Watch(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name == "onnxruntime":
            seen.append(os.environ.get("ORT_DISABLE_TELEMETRY"))
        return None


sys.meta_path.insert(0, Watch())
from app import maia

before = len(seen)
try:
    maia.open_model(Path("/nonexistent/model.onnx"))
except Exception:
    pass
print(json.dumps([before, seen]))
"""
    before, seen = fresh(code, without_the_switch())

    assert before == 0
    assert seen == ["1"]
