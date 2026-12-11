from pathlib import Path

import pytest

from shadow.paths import REPO, require_outside_repo


def test_a_folder_outside_the_repo_is_accepted(tmp_path: Path) -> None:
    assert require_outside_repo(tmp_path / "weights") == tmp_path.resolve() / "weights"


@pytest.mark.parametrize("inside", ["data/weights", "backend/shadow", "."])
def test_a_folder_inside_the_repo_is_refused(inside: str) -> None:
    with pytest.raises(SystemExit, match="inside the repo"):
        require_outside_repo(REPO / inside)


def test_a_link_into_the_repo_is_followed_and_refused(tmp_path: Path) -> None:
    link = tmp_path / "link"
    link.symlink_to(REPO)

    with pytest.raises(SystemExit, match="inside the repo"):
        require_outside_repo(link / "backend")


def test_a_dotted_path_that_comes_back_into_the_repo_is_refused() -> None:
    with pytest.raises(SystemExit, match="inside the repo"):
        require_outside_repo(REPO / "backend" / ".." / "data")


def test_a_folder_inside_another_checkout_of_the_repo_is_refused(
    tmp_path: Path,
) -> None:
    (tmp_path / "other" / ".git").mkdir(parents=True)

    with pytest.raises(SystemExit, match="inside the repo"):
        require_outside_repo(tmp_path / "other" / "data" / "weights")


def test_a_linked_worktree_whose_git_entry_is_a_file_is_refused(
    tmp_path: Path,
) -> None:
    (tmp_path / "tree").mkdir()
    (tmp_path / "tree" / ".git").write_text("gitdir: /elsewhere\n")

    with pytest.raises(SystemExit, match="inside the repo"):
        require_outside_repo(tmp_path / "tree" / "out")


def test_a_differently_cased_path_to_the_repo_is_refused() -> None:
    recased = Path(str(REPO).swapcase())
    if not recased.exists():
        pytest.skip("this disk tells upper and lower case apart")

    with pytest.raises(SystemExit, match="inside the repo"):
        require_outside_repo(recased / "data")


def test_a_differently_cased_path_to_another_checkout_is_refused(
    tmp_path: Path,
) -> None:
    (tmp_path / "Other" / ".git").mkdir(parents=True)
    if not (tmp_path / "oTHER").exists():
        pytest.skip("this disk tells upper and lower case apart")

    with pytest.raises(SystemExit, match="inside the repo"):
        require_outside_repo(tmp_path / "oTHER" / "data")
