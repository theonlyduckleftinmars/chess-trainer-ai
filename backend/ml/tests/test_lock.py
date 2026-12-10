from pathlib import Path

import pytest

from ml.lock import LOCK, LockHeld, locked


def test_a_second_run_is_refused_while_the_first_holds_the_folder(
    tmp_path: Path,
) -> None:
    with locked(tmp_path / "drive"):
        assert (tmp_path / "drive" / LOCK).exists()
        with pytest.raises(LockHeld, match="started 20"):
            with locked(tmp_path / "drive"):
                pass
        assert (tmp_path / "drive" / LOCK).exists()

    assert not (tmp_path / "drive" / LOCK).exists()
    with locked(tmp_path / "drive"):
        pass


def test_the_lock_is_let_go_when_the_run_fails_or_is_interrupted(
    tmp_path: Path,
) -> None:
    for error in (OSError("the disk"), KeyboardInterrupt()):
        with pytest.raises(type(error)), locked(tmp_path):
            raise error
        assert not (tmp_path / LOCK).exists()


def test_a_lock_left_by_a_dead_session_is_overridden_only_when_asked(
    tmp_path: Path,
) -> None:
    (tmp_path / LOCK).write_text("started 2026-12-09T10:00:00+00:00\n")

    with pytest.raises(LockHeld, match="--break-lock"), locked(tmp_path):
        pass
    assert (tmp_path / LOCK).read_text().startswith("started 2026-12-09T10")
    with locked(tmp_path, break_lock=True):
        assert "2026-12-09T10" not in (tmp_path / LOCK).read_text()
    assert not (tmp_path / LOCK).exists()


def test_an_unreadable_lock_still_refuses(tmp_path: Path) -> None:
    (tmp_path / LOCK).write_bytes(b"\xff\xfe")

    with pytest.raises(LockHeld, match="at an unknown time"), locked(tmp_path):
        pass


def test_a_lock_can_carry_another_name_and_the_message_says_which(
    tmp_path: Path,
) -> None:
    with locked(tmp_path, name="validation.lock"):
        assert (tmp_path / "validation.lock").exists()
        assert not (tmp_path / LOCK).exists()
        with pytest.raises(LockHeld, match="holds validation.lock"):
            with locked(tmp_path, name="validation.lock"):
                pass

    assert list(tmp_path.iterdir()) == []
