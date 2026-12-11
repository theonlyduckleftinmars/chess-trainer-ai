from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def require_outside_repo(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    for folder in (resolved, *resolved.parents):
        if (folder / ".git").exists():
            raise SystemExit(
                f"{resolved} is inside the repo at {folder}: use a folder outside it"
            )
    return resolved
