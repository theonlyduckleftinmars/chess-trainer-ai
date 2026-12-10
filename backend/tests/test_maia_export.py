import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "maia_export" / "make_fixture.py"
README = BACKEND / "maia_export" / "README.md"


def calls(function: str) -> list[str]:
    tree = ast.parse(SCRIPT.read_text())
    [found] = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == function
    ]
    inside = [node for node in ast.walk(found) if isinstance(node, ast.Call)]
    inside.sort(key=lambda node: (node.lineno, node.col_offset))
    return [ast.unparse(node.func) for node in inside]


def test_a_downloaded_file_is_hashed_against_the_official_value_before_loading() -> (
    None
):
    order = calls("official_model")

    assert order.index("download_google_drive_file") < order.index("sha256_of")
    assert order.index("sha256_of") < order.index("require")
    assert order.index("require") < order.index("from_pretrained")


def test_nothing_else_in_the_script_loads_a_checkpoint() -> None:
    text = SCRIPT.read_text()

    assert text.count("from_pretrained(") == 1
    assert "torch.load" not in text
    assert "OFFICIAL_SHA256[name]" in text


def test_the_script_refuses_a_weights_folder_that_already_holds_files() -> None:
    assert calls("main")[0] == "require_empty"
    assert any(call.endswith("iterdir") for call in calls("require_empty"))
    assert "empty folder" in README.read_text()
