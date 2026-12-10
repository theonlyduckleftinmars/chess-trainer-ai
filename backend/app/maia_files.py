from pathlib import Path

from app.human_moves import ModelName

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
NAMES: tuple[ModelName, ...] = ("blitz", "rapid")


class ModelsMissing(Exception):
    pass


def model_path(name: ModelName, folder: Path | None = None) -> Path:
    return (folder or MODELS_DIR) / f"{name}.onnx"


def _present(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def check_models(environment: str, folder: Path | None = None) -> None:
    """Production never starts without both model files, and nothing downloads them."""
    if environment != "production":
        return
    missing = [name for name in NAMES if not _present(model_path(name, folder))]
    if missing:
        raise ModelsMissing(f"Missing Maia-2 model files: {', '.join(missing)}")
