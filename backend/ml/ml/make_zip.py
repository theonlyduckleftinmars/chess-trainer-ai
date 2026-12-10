import argparse
import shutil
import subprocess  # noqa: S404
import sys
import zipfile
from collections.abc import Sequence
from pathlib import Path

FILES = (
    "backend/ml",
    "backend/maia_export",
    "backend/tests/fixtures/maia2_reference.json",
    "backend/tests/fixtures/benchmark_games.json",
    "backend/app/history_encoding.py",
    "backend/app/maia_encoding.py",
    "backend/app/judging.py",
    "backend/app/game_check.py",
    "backend/app/limits.py",
    "backend/app/vocab.py",
)
MAIN = "origin/main"


class ZipError(Exception):
    pass


def _git(repo: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    git = shutil.which("git")
    if git is None:
        raise ZipError("git is not installed")
    return subprocess.run(  # noqa: S603
        [git, "-C", str(repo), *arguments], capture_output=True, text=True, check=False
    )


def _output(repo: Path, *arguments: str) -> str:
    done = _git(repo, *arguments)
    if done.returncode != 0:
        raise ZipError(done.stderr.strip() or f"git {arguments[0]} failed")
    return done.stdout.strip()


def make_zip(repo: Path, commit: str, out_dir: Path) -> Path:
    """The code zip for Colab: the files of one commit that is already on `main`,
    written outside the repo and named by the commit's short SHA. `git archive`
    stores the full commit ID as the zip's comment.
    """
    root = Path(_output(repo, "rev-parse", "--show-toplevel")).resolve()
    if out_dir.resolve().is_relative_to(root):
        raise ZipError("Write the zip outside the repo")
    found = _git(root, "rev-parse", "--verify", f"{commit}^{{commit}}")
    if found.returncode != 0:
        raise ZipError(f"{commit} is not a commit of this repo")
    full = found.stdout.strip()
    if _git(root, "merge-base", "--is-ancestor", full, MAIN).returncode != 0:
        raise ZipError(f"{full} is not merged to {MAIN}")
    short = _output(root, "rev-parse", "--short", full)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"chess-ml-{short}.zip"
    try:
        _output(root, "archive", "--format=zip", "-o", str(path), full, "--", *FILES)
        with zipfile.ZipFile(path) as archive:
            if archive.comment.decode() != full:
                raise ZipError("The zip does not carry the commit as its comment")
    except ZipError:
        path.unlink(missing_ok=True)
        raise
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.make_zip")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--commit", default=MAIN)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    try:
        path = make_zip(args.repo, args.commit, args.out_dir)
    except ZipError as error:
        print(error, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
