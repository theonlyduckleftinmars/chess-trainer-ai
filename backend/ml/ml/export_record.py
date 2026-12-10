import hashlib
import json
from pathlib import Path
from typing import Any

from ml.settings import TIME_CLASSES

RECORD = "export.json"
SCORED = "scored.json"
FILE_NAMES = {name: f"{name}.onnx" for name, _, _ in TIME_CLASSES}


class RecordError(Exception):
    pass


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_record(folder: Path) -> dict[str, Any]:
    """What the export job wrote about its two files, checked against the files in the
    folder now, so that scoring can only run on files that passed the parity check.
    """
    try:
        record: dict[str, Any] = json.loads((folder / RECORD).read_text())
        for name, file_name in FILE_NAMES.items():
            if not record["parity"][name]["passed"]:
                raise RecordError(f"The {name} export did not pass its parity check")
            if sha256_of(folder / file_name) != record["files"][file_name]["sha256"]:
                raise RecordError(f"{file_name} is not the file the export wrote")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RecordError("The export folder is missing or incomplete") from error
    return record
