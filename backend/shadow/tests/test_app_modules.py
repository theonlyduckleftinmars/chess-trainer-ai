import json
import os
import pkgutil
import subprocess  # noqa: S404
import sys
from pathlib import Path

import shadow

SHADOW = Path(__file__).resolve().parents[1]
APP_MODULES = ["app", "app.judging", "app.maia_encoding", "app.vocab"]
NOT_WANTED = ["ml", "maia2", "einops", "onnxruntime", "pandas", "gdown", "requests"]


def fresh(code: str) -> str:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=SHADOW,
        env={**os.environ, "PYTHONPATH": str(SHADOW)},
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return done.stdout


def test_every_module_loads_four_app_modules_and_no_training_or_service_code() -> None:
    names = [m.name for m in pkgutil.iter_modules(shadow.__path__)]
    code = f"""
import importlib, json, sys
for name in {names!r}:
    importlib.import_module("shadow." + name)
unwanted = {NOT_WANTED!r}
print(json.dumps([
    sorted(m for m in sys.modules if m.split(".")[0] == "app"),
    sorted(m for m in sys.modules if m.split(".")[0] in unwanted),
]))
"""

    assert {"maia2", "maia2_model", "parity", "paths", "weights"} <= set(names)
    assert json.loads(fresh(code)) == [APP_MODULES, []]


def test_the_package_puts_the_backend_folder_on_the_path_for_the_app_modules() -> None:
    found = fresh("import shadow, app.maia_encoding as m; print(m.__file__)")

    assert found.strip() == str(shadow.BACKEND / "app" / "maia_encoding.py")


def test_no_shadow_test_module_has_the_name_of_one_in_the_backend_tests() -> None:
    mine = {p.name for p in (SHADOW / "tests").glob("*.py")}
    theirs = {p.name for p in (SHADOW.parent / "tests").glob("*.py")}

    assert mine & theirs == set()
