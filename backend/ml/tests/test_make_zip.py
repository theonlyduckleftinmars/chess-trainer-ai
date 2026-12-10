import subprocess  # noqa: S404
import zipfile
from pathlib import Path

import pytest

from ml import make_zip
from ml.make_zip import FILES, ZipError

IDENTITY = ["-c", "user.name=test", "-c", "user.email=test@example.invalid"]
TRACKED = [
    "backend/ml/pyproject.toml",
    "backend/ml/ml/__init__.py",
    "backend/ml/tests/fixtures/sample_games.json",
    "backend/maia_export/export.py",
    "backend/tests/fixtures/maia2_reference.json",
    "backend/tests/fixtures/benchmark_games.json",
    "backend/app/history_encoding.py",
    "backend/app/maia_encoding.py",
    "backend/app/judging.py",
    "backend/app/game_check.py",
    "backend/app/limits.py",
    "backend/app/vocab.py",
]
LEFT_OUT = [
    "backend/app/main.py",
    "backend/app/maia.py",
    "backend/tests/test_main.py",
    "backend/tests/fixtures/other.json",
    "backend/pyproject.toml",
    "web/index.html",
    "README.md",
]


def git(repo: Path, *arguments: str) -> str:
    done = subprocess.run(  # noqa: S603
        ["git", *IDENTITY, "-C", str(repo), *arguments],  # noqa: S607
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def commit_files(repo: Path, names: list[str], message: str) -> str:
    for name in names:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{name} {message}\n")
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "--quiet", "--initial-branch=main")
    commit_files(path, TRACKED + LEFT_OUT, "first")
    git(path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return path


def test_the_zip_holds_exactly_the_listed_files_of_a_merged_commit(
    repo: Path, tmp_path: Path
) -> None:
    head = git(repo, "rev-parse", "HEAD")

    path = make_zip.make_zip(repo, "origin/main", tmp_path / "out")

    assert path == tmp_path / "out" / f"chess-ml-{head[:7]}.zip"
    with zipfile.ZipFile(path) as archive:
        names = sorted(n for n in archive.namelist() if not n.endswith("/"))
        assert archive.comment.decode() == head
    assert names == sorted(TRACKED)
    assert all(n.startswith(FILES) for n in names)


def test_the_files_a_commit_changes_afterwards_do_not_enter_the_zip(
    repo: Path, tmp_path: Path
) -> None:
    first = git(repo, "rev-parse", "HEAD")
    commit_files(repo, ["backend/ml/ml/later.py"], "second")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")

    path = make_zip.make_zip(repo, first, tmp_path / "out")

    with zipfile.ZipFile(path) as archive:
        assert "backend/ml/ml/later.py" not in archive.namelist()


def test_a_commit_that_is_not_on_main_is_refused(repo: Path, tmp_path: Path) -> None:
    git(repo, "checkout", "--quiet", "-b", "feature")
    commit_files(repo, ["backend/ml/ml/new.py"], "unmerged")

    with pytest.raises(ZipError, match="not merged"):
        make_zip.make_zip(repo, "HEAD", tmp_path / "out")
    assert not list((tmp_path / "out").glob("*.zip"))


def test_a_folder_inside_the_repo_is_refused(repo: Path) -> None:
    with pytest.raises(ZipError, match="outside the repo"):
        make_zip.make_zip(repo, "origin/main", repo / "dist")


def test_a_commit_that_lacks_a_listed_file_is_refused(
    repo: Path, tmp_path: Path
) -> None:
    git(repo, "rm", "--quiet", "backend/app/vocab.py")
    git(repo, "commit", "--quiet", "-m", "remove")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")

    with pytest.raises(ZipError, match="vocab"):
        make_zip.make_zip(repo, "origin/main", tmp_path / "out")


def test_an_unknown_commit_is_refused(repo: Path, tmp_path: Path) -> None:
    with pytest.raises(ZipError):
        make_zip.make_zip(repo, "no-such-commit", tmp_path / "out")


def test_the_command_line_prints_the_path_or_says_what_went_wrong(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = ["--repo", str(repo), "--out-dir", str(tmp_path / "out")]

    assert make_zip.main(arguments) == 0
    assert capsys.readouterr().out.strip().endswith(".zip")
    assert make_zip.main([*arguments, "--commit", "no-such-commit"]) == 1
    assert "no-such-commit" in capsys.readouterr().err


def test_the_zip_comes_out_the_same_when_run_from_backend_ml(
    repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(repo / "backend" / "ml")

    assert make_zip.main(["--out-dir", str(tmp_path / "out")]) == 0

    path = Path(capsys.readouterr().out.strip())
    with zipfile.ZipFile(path) as archive:
        names = sorted(n for n in archive.namelist() if not n.endswith("/"))
        assert archive.comment.decode() == git(repo, "rev-parse", "HEAD")
    assert names == sorted(TRACKED)
    assert path.stat().st_size > 0


def test_a_failed_zip_leaves_no_file_behind(repo: Path, tmp_path: Path) -> None:
    git(repo, "rm", "--quiet", "backend/app/vocab.py")
    git(repo, "commit", "--quiet", "-m", "remove")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")

    with pytest.raises(ZipError, match="vocab"):
        make_zip.make_zip(repo / "backend" / "ml", "origin/main", tmp_path / "out")
    assert list((tmp_path / "out").iterdir()) == []
