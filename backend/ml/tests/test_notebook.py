import ast
import json
import re
from pathlib import Path
from typing import Any

NOTEBOOKS = Path(__file__).resolve().parents[1] / "notebooks"
ALLOWED_METADATA = {"kernelspec", "language_info"}


def notebooks() -> list[Path]:
    return sorted(NOTEBOOKS.glob("*.ipynb"))


def source(cell: dict[str, Any]) -> str:
    return "".join(cell["source"])


def test_every_notebook_is_committed_clean_with_code_cells_only() -> None:
    assert [p.name for p in notebooks()] == ["data.ipynb", "train.ipynb"]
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


def test_the_train_notebook_resumes_the_locked_job_on_a_gpu_from_the_same_folder() -> (
    None
):
    codes = {
        name: "\n".join(
            source(cell)
            for cell in json.loads((NOTEBOOKS / f"{name}.ipynb").read_text())["cells"]
        )
        for name in ("data", "train")
    }
    code = codes["train"]

    for line in re.findall(r'^UV_(?:VERSION|SHA256) = ".*"$', codes["data"], re.M):
        assert line in code
    assert code.index("hashlib.sha256(archive)") < code.index("UV.write_bytes")
    assert 'drive.mount("/content/drive")' in code
    assert code.count("MyDrive") == 1
    assert "shutil.copyfile(BASE / ZIP_NAME" in code
    assert 'print("Zip SHA-256:"' in code and 'print("Commit:"' in code
    assert 'run(UV, "sync", "--locked")' in code
    assert '"run", "--locked", "python", "-m", "ml.train"' in code
    assert re.search(r'"--device",\s+"cuda"', code)
    assert 'PLAN = "a"' in code and "DRY_RUN" not in code
    assert '"run.json"' in code
