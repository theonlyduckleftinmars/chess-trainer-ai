import re
import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
MODULE_PATTERN = re.compile(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*(\.\*)?")


def test_every_mypy_override_names_a_module_pattern() -> None:
    config = tomllib.loads(PYPROJECT.read_text())

    modules = [
        name
        for override in config["tool"]["mypy"]["overrides"]
        for name in override["module"]
    ]

    assert "pyarrow" in modules and "app.*" in modules
    assert [m for m in modules if not MODULE_PATTERN.fullmatch(m)] == []
