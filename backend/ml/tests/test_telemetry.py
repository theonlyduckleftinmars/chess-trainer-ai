import ast
from pathlib import Path

import ml.onnx_runtime as runtime

TESTS = Path(__file__).parent
ML = Path(runtime.__file__).parent


def top_level_imports_of_onnxruntime(folder: Path) -> list[str]:
    found = []
    for path in sorted(folder.glob("*.py")):
        for node in ast.parse(path.read_text()).body:
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(name.split(".")[0] == "onnxruntime" for name in names):
                found.append(path.name)
    return found


def test_only_open_model_imports_onnxruntime_so_telemetry_is_off_before_it_loads() -> (
    None
):
    assert top_level_imports_of_onnxruntime(ML) == []
    assert top_level_imports_of_onnxruntime(TESTS) == []
