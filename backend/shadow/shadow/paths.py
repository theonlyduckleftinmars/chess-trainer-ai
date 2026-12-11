from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def require_outside_repo(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved.is_relative_to(REPO):
        raise SystemExit(f"{resolved} is inside the repo: use a folder outside it")
    return resolved
