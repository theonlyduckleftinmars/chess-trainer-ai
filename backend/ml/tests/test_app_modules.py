import json
import os
import pkgutil
import subprocess  # noqa: S404
import sys
from pathlib import Path
from typing import Any

import chess
import numpy as np

import ml
from app.judging import bucket
from app.maia_encoding import VOCABULARY_SHA256, VOCABULARY_SIZE, encode, vocabulary
from ml.make_zip import FILES

ML = Path(__file__).resolve().parents[1]
BACKEND = ML.parent
REFERENCE: dict[str, Any] = json.loads(
    (BACKEND / "tests" / "fixtures" / "maia2_reference.json").read_text()
)
APP_MODULES = [
    "app",
    "app.game_check",
    "app.history_encoding",
    "app.judging",
    "app.limits",
    "app.maia_encoding",
    "app.vocab",
]


TRAINING = {
    "average",
    "batches",
    "checkpoint",
    "export",
    "model",
    "tracking",
    "train",
}


def fresh(code: str) -> str:
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ML), str(BACKEND)])}
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=ML,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return done.stdout


def test_the_pipeline_and_training_load_six_app_modules_and_no_service_code() -> None:
    names = [m.name for m in pkgutil.iter_modules(ml.__path__)]
    code = f"""
import importlib, json, sys
for name in {names!r}:
    importlib.import_module("ml." + name)
watched = ("app", "pydantic", "onnxruntime", "sqlalchemy", "fastapi")
print(json.dumps(sorted(m for m in sys.modules if m.split(".")[0] in watched)))
"""

    assert {"data", "make_zip", "train", "batches", "model"} <= set(names)
    assert json.loads(fresh(code)) == APP_MODULES


def test_the_data_job_and_the_zip_script_never_import_torch() -> None:
    names = [m.name for m in pkgutil.iter_modules(ml.__path__)]
    data_names = [n for n in names if n not in TRAINING]
    code = f"""
import importlib, sys
sys.modules["torch"] = None
for name in {data_names!r}:
    importlib.import_module("ml." + name)
print("imported")
"""

    assert TRAINING <= set(names)
    assert {
        "data",
        "make_zip",
        "lock",
        "manifest",
        "evaluate",
        "folder",
        "frozen",
    } <= set(data_names)
    assert fresh(code).strip() == "imported"


def test_the_training_modules_do_import_torch() -> None:
    code = """
import importlib, sys
sys.modules["torch"] = None
try:
    importlib.import_module("ml.train")
except ImportError:
    print("needs torch")
"""

    assert fresh(code).strip() == "needs torch"


def test_the_encoder_still_gives_the_planes_and_moves_maia_gave_in_the_fixture() -> (
    None
):
    assert VOCABULARY_SIZE == REFERENCE["vocabulary"]["size"]
    assert VOCABULARY_SHA256 == REFERENCE["vocabulary"]["sha256"]
    assert len(vocabulary()) == VOCABULARY_SIZE
    for position in REFERENCE["positions"]:
        encoded = encode(chess.Board(position["fen"]))
        packed = np.packbits(encoded.planes.reshape(-1).astype(np.uint8)).tobytes()

        assert packed.hex() == position["planes"]
        assert encoded.legal.tolist() == position["legal"]


def test_the_rating_groups_are_still_the_ones_maia_picks() -> None:
    assert [bucket(r) for r in range(100, 3501)] == REFERENCE["buckets"]


def test_the_code_zip_carries_every_app_module_the_code_loads() -> None:
    listed = {f"backend/app/{m.split('.')[1]}.py" for m in APP_MODULES if m != "app"}

    assert listed <= set(FILES)
