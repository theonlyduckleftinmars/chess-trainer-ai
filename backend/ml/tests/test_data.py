import hashlib
import json
import os
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import pytest
import zstandard

from ml import data
from ml.data import Code, run
from ml.lichess import ByteSource, IncompleteStream, Source
from ml.lock import LockHeld
from ml.manifest import Manifest, ManifestError, load
from ml.manifest import save as real_save
from ml.pgn import RawGame
from ml.positions import Position
from ml.positions import extract as real_extract
from ml.rows import SCHEMA
from ml.settings import SPLITS, Plan
from ml.shard import Shard
from ml.shard import read_shard as real_read_shard
from tests.pipeline_support import (
    LineSpy,
    cut,
    history_of,
    many_games,
    moves_of,
    replayed_fen,
    sample_games,
    served,
    served_blob,
    with_tag,
    zstd_frames,
)

PLAN = Plan(shard_games=60, chunk_games=20, chunk_cap=4, cell_target=1000)
CODE = Code("a" * 64, "b" * 40)
TEXT = many_games(230)


def job(
    tmp_path: Path,
    name: str = "run",
    text: str = TEXT,
    max_shards: int | None = None,
    plan: Plan = PLAN,
    code: Code = CODE,
    served_as: tuple[Callable[[], ByteSource], Source] | None = None,
) -> Manifest:
    opener, source = served_as or served(text)
    return run(
        plan,
        source,
        opener,
        tmp_path / name / "drive",
        tmp_path / name / "disk",
        code,
        max_shards,
        log=lambda _: None,
    )


def rows_of(directory: Path) -> dict[str, list[dict[str, object]]]:
    found: dict[str, list[dict[str, object]]] = {}
    for split in SPLITS:
        files = sorted((directory / "drive" / split).glob("shard-*.parquet"))
        found[split] = [row for f in files for row in pq.read_table(f).to_pylist()]
    return found


def test_a_straight_run_writes_shards_a_manifest_and_a_card(tmp_path: Path) -> None:
    done = job(tmp_path)

    assert done.complete
    assert done.games_read == 230
    assert done.shards == 4
    drive = tmp_path / "run" / "drive"
    names = sorted(
        p.relative_to(drive).as_posix() for p in drive.rglob("*") if p.is_file()
    )
    assert names == sorted(
        ["manifest.json", "data_card.txt"]
        + [f"{s}/shard-{n:05d}.parquet" for s in SPLITS for n in range(4)]
    )
    assert not list((tmp_path / "run" / "disk").glob("*/*.parquet"))
    assert json.loads((drive / "manifest.json").read_text())["complete"] is True


def test_the_files_the_manifest_lists_hold_the_rows_it_counts(tmp_path: Path) -> None:
    done = job(tmp_path)
    drive = tmp_path / "run" / "drive"

    for name, count in done.files.items():
        table = pq.read_table(drive / name)
        assert table.num_rows == count
        assert table.schema == SCHEMA
    total = sum(done.files.values())
    assert total == sum(done.counts["rows"].values())
    assert total == sum(done.counts["cells"].values())
    assert total == sum(done.counts["pairs"].values())
    assert total == sum(done.counts["hundreds"].values())
    assert total == sum(done.counts["clocks"].values())
    assert total > 100


def test_no_cell_passes_the_chunk_cap_in_any_chunk_of_games(tmp_path: Path) -> None:
    job(tmp_path)

    by_chunk: dict[tuple[int, str], int] = {}
    ids = {hashlib.sha256(f"g{n:07d}".encode()).hexdigest()[:16]: n for n in range(230)}
    for rows in rows_of(tmp_path / "run").values():
        for row in rows:
            number = ids[str(row["game_hash"])]
            cell = (
                f"{row['time_class']}/{(int(str(row['mover_rating'])) - 1000) // 100}"
            )
            key = (number // PLAN.chunk_games, cell)
            by_chunk[key] = by_chunk.get(key, 0) + 1
    assert max(by_chunk.values()) <= PLAN.chunk_cap


def test_every_row_the_job_writes_holds_the_eight_moves_before_its_position(
    tmp_path: Path,
) -> None:
    job(tmp_path)

    games = sample_games()
    ids = {hashlib.sha256(f"g{n:07d}".encode()).hexdigest()[:16]: n for n in range(230)}
    seen = 0
    for rows in rows_of(tmp_path / "run").values():
        for row in rows:
            moves = moves_of(games[ids[str(row["game_hash"])] % len(games)])
            half_move = int(str(row["half_move"]))
            history = str(row["history"])
            assert len(history.split()) == 8
            assert (history, row["history_captures"]) == history_of(moves, half_move)
            assert replayed_fen(moves, half_move, history) == row["fen"]
            assert row["move"] == moves[half_move - 1]
            seen += 1
    assert seen > 100


def test_the_cell_target_stops_a_cell_for_good(tmp_path: Path) -> None:
    done = job(tmp_path, plan=Plan(60, 20, 4, cell_target=3))

    assert max(done.counts["cells"].values()) == 3


def test_a_straight_run_and_an_interrupted_one_give_identical_rows(
    tmp_path: Path,
) -> None:
    straight = job(tmp_path, "straight")
    first = job(tmp_path, "stopped", max_shards=1)
    assert not first.complete and first.shards == 1 and first.games_read == 60
    second = job(tmp_path, "stopped", max_shards=2)
    assert not second.complete and second.shards == 3 and second.games_read == 180
    last = job(tmp_path, "stopped")

    assert last == straight
    assert rows_of(tmp_path / "stopped") == rows_of(tmp_path / "straight")
    assert (tmp_path / "stopped" / "drive" / "data_card.txt").read_text() == (
        tmp_path / "straight" / "drive" / "data_card.txt"
    ).read_text()


def test_a_restart_skips_the_games_the_manifest_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job(tmp_path, max_shards=2)
    starts: list[int] = []

    def spy(games: Iterator[RawGame], start: int, *rest: Any) -> Shard:
        starts.append(start)
        return real_read_shard(games, start, *rest)

    monkeypatch.setattr("ml.data.read_shard", spy)
    job(tmp_path)

    assert starts == [120, 180]


def test_a_crash_between_the_shard_files_and_the_manifest_loses_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    straight = job(tmp_path, "straight")
    calls: list[int] = []

    def crashing(manifest: Manifest, work_dir: Path, out_dir: Path) -> None:
        calls.append(1)
        if len(calls) == 2:
            raise OSError("the session ended")
        real_save(manifest, work_dir, out_dir)

    monkeypatch.setattr("ml.data.save", crashing)
    with pytest.raises(OSError, match="session ended"):
        job(tmp_path, "crashed")
    monkeypatch.undo()
    resumed = job(tmp_path, "crashed")

    assert resumed == straight
    assert rows_of(tmp_path / "crashed") == rows_of(tmp_path / "straight")


def test_files_reach_drive_under_a_temporary_name_and_are_then_renamed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str, bool, bool]] = []

    def watching(source: Path, destination: Path) -> None:
        seen.append(
            (
                Path(source).name,
                Path(destination).name,
                Path(source).exists(),
                Path(destination).exists(),
            )
        )
        os.replace(source, destination)

    monkeypatch.setattr("ml.manifest.replace", watching)
    job(tmp_path, max_shards=1)

    assert len(seen) == 3 + 1 + 1
    for temporary, final, had_temporary, had_final in seen:
        assert temporary == final + ".tmp"
        assert (
            had_temporary
            and not had_final
            or final in {"manifest.json", "data_card.txt"}
        )
    assert not list((tmp_path / "run" / "drive").rglob("*.tmp"))


def test_the_end_of_the_file_is_checked_against_the_listed_size_and_hash(
    tmp_path: Path,
) -> None:
    opener, source = served(TEXT)
    wrong_hash = Source(source.month, source.url, source.size, "0" * 64)
    wrong_size = Source(source.month, source.url, source.size + 1, source.sha256)

    with pytest.raises(IncompleteStream, match="SHA-256"):
        job(tmp_path, "hash", served_as=(opener, wrong_hash))
    with pytest.raises(IncompleteStream, match="Read"):
        job(tmp_path, "size", served_as=(opener, wrong_size))

    for name in ("hash", "size"):
        saved = json.loads((tmp_path / name / "drive" / "manifest.json").read_text())
        assert saved["complete"] is False
        assert saved["games_read"] == 180
        assert not (tmp_path / name / "drive" / "data_card.txt").exists()


@pytest.mark.parametrize("fraction", [0.2, 0.5, 0.66, 0.95, 0.999])
def test_a_stream_the_server_closes_early_leaves_nothing_a_later_run_would_trust(
    tmp_path: Path, fraction: float
) -> None:
    straight = job(tmp_path, "straight")
    opener, source = served(TEXT)

    with pytest.raises((IncompleteStream, zstandard.ZstdError)):
        job(tmp_path, "cut", served_as=(cut(opener, fraction), source))
    resumed = job(tmp_path, "cut", served_as=(opener, source))

    assert resumed == straight
    assert rows_of(tmp_path / "cut") == rows_of(tmp_path / "straight")
    assert (tmp_path / "cut" / "drive" / "data_card.txt").read_text() == (
        tmp_path / "straight" / "drive" / "data_card.txt"
    ).read_text()


def test_a_stream_that_ends_inside_the_last_game_of_a_full_shard_is_not_recorded(
    tmp_path: Path,
) -> None:
    straight = job(tmp_path, "straight")
    _, source = served(TEXT)
    next_game = TEXT.rfind("[Event ", 0, TEXT.index("g0000060"))
    short, _ = served(TEXT[: next_game - 200])

    with pytest.raises(IncompleteStream):
        job(tmp_path, "cut", served_as=(short, source))
    assert not list((tmp_path / "cut" / "drive").rglob("*.parquet"))
    resumed = job(tmp_path, "cut", served_as=(served(TEXT)[0], source))

    assert resumed == straight
    assert rows_of(tmp_path / "cut") == rows_of(tmp_path / "straight")


def test_a_stream_that_ends_exactly_after_a_full_shard_is_complete_at_once(
    tmp_path: Path,
) -> None:
    done = job(tmp_path, text=many_games(120))

    assert done.complete and done.shards == 2 and done.games_read == 120


def test_a_dry_run_does_not_claim_the_month_was_read(tmp_path: Path) -> None:
    job(tmp_path, max_shards=1)

    card = (tmp_path / "run" / "drive" / "data_card.txt").read_text()
    assert "Status: PARTIAL" in card
    assert "equal to Lichess's: no" in card


def test_a_finished_folder_is_not_read_again(tmp_path: Path) -> None:
    done = job(tmp_path)

    def never() -> ByteSource:
        raise AssertionError("the stream was opened")

    _, source = served(TEXT)
    again = run(
        PLAN, source, never, tmp_path / "run" / "drive", tmp_path / "x", CODE, log=print
    )

    assert again == done


def test_a_folder_made_by_other_code_is_refused(tmp_path: Path) -> None:
    job(tmp_path, max_shards=1)

    with pytest.raises(ManifestError, match="another version"):
        job(tmp_path, code=Code("c" * 64, "b" * 40))
    with pytest.raises(ManifestError, match="another version"):
        job(tmp_path, code=Code("a" * 64, "d" * 40))


def test_a_new_folder_is_written_as_manifest_version_2(tmp_path: Path) -> None:
    done = job(tmp_path)

    assert done.version == 2
    saved = json.loads((tmp_path / "run" / "drive" / "manifest.json").read_text())
    assert saved["version"] == 2


def test_a_version_1_manifest_still_loads_but_is_never_extended_by_this_code(
    tmp_path: Path,
) -> None:
    job(tmp_path, max_shards=1)
    drive = tmp_path / "run" / "drive"
    old = json.loads((drive / "manifest.json").read_text()) | {"version": 1}
    (drive / "manifest.json").write_text(json.dumps(old))

    loaded = load(drive)

    assert loaded is not None and loaded.version == 1 and loaded.shards == 1
    with pytest.raises(ManifestError, match="another version"):
        job(tmp_path)


def test_a_manifest_that_cannot_be_read_is_refused(tmp_path: Path) -> None:
    drive = tmp_path / "run" / "drive"
    drive.mkdir(parents=True)

    for text in (
        "not json",
        '{"version": 1}',
        '{"version": 2}',
        json.dumps({"version": 9}),
    ):
        (drive / "manifest.json").write_text(text)
        with pytest.raises(ManifestError):
            job(tmp_path)


def test_the_work_folder_may_not_be_the_output_folder(tmp_path: Path) -> None:
    opener, source = served(TEXT)

    with pytest.raises(ValueError, match="work folder"):
        run(PLAN, source, opener, tmp_path, tmp_path, CODE)


def test_a_stream_shorter_than_the_manifest_says_is_refused(tmp_path: Path) -> None:
    job(tmp_path, max_shards=2)
    shorter, _ = served(many_games(10))
    _, source = served(TEXT)

    with pytest.raises(ValueError, match="only 10 games"):
        run(
            PLAN,
            source,
            shorter,
            tmp_path / "run" / "drive",
            tmp_path / "run" / "disk",
            CODE,
        )


def test_the_card_names_the_code_the_cells_and_the_link_to_public_games(
    tmp_path: Path,
) -> None:
    job(tmp_path)

    card = (tmp_path / "run" / "drive" / "data_card.txt").read_text()
    assert "Status: COMPLETE" in card
    assert CODE.zip_sha256 in card and CODE.commit in card
    assert "Bots dropped: 0" in card
    assert "600-1099" in card and "2000-2600" in card
    assert "Anyone with the public database" in card
    assert "First game: unknown" in card
    assert "mover \\ opponent" in card


def test_game_times_reach_the_manifest_and_the_card(tmp_path: Path) -> None:
    games = sample_games()
    stamped = "".join(
        with_tag(
            with_tag(g, "UTCDate", "2026.11.0" + str(1 + n % 3)),
            "UTCTime",
            f"0{n % 10}:00:00",
        )
        for n, g in enumerate(games)
    )

    done = job(tmp_path, text=stamped, plan=Plan(10, 5, 4, 1000))

    assert done.first_game == "2026.11.01 00:00:00"
    assert done.last_game == "2026.11.03 08:00:00"
    assert (
        "First game: 2026.11.01 00:00:00"
        in (tmp_path / "run" / "drive" / "data_card.txt").read_text()
    )


def test_dropped_and_refused_games_are_counted_not_named(tmp_path: Path) -> None:
    base = sample_games()[0]
    games = [
        with_tag(base, "WhiteTitle", "BOT"),
        with_tag(base, "Termination", "Abandoned"),
        with_tag(base, "WhiteElo", "500"),
        with_tag(base, "TimeControl", "60+0"),
        with_tag(base, "Site", "https://example.com/x"),
        base.replace(" 4. ", " 4. Qh8 ", 1),
        base,
    ]

    done = job(tmp_path, text="".join(games), plan=Plan(10, 5, 4, 1000))

    assert done.counts["dropped"] == {
        "bot": 1,
        "termination": 1,
        "rating": 1,
        "time_class": 1,
        "site": 1,
    }
    assert done.counts["games"] == {"refused": 1, "parsed": 1}


def test_a_game_whose_cells_are_full_is_not_parsed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parsed: list[int] = []

    def counting(raw: RawGame) -> tuple[list[Position], list[Position]] | None:
        parsed.append(1)
        return real_extract(raw)

    monkeypatch.setattr("ml.shard.extract", counting)
    base = sample_games()[0]
    done = job(tmp_path, text=base * 10, plan=Plan(10, 10, 3, 1000))

    assert len(parsed) == 1
    assert done.counts["games"] == {"parsed": 1, "full": 9}


def test_a_name_and_an_illegal_move_leave_no_trace_anywhere(
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    base = sample_games()[0]
    named = with_tag(
        with_tag(base, "White", "Zebulon_Quirkle"), "Black", "Xanthippe_Voss"
    )
    games = [named, named.replace(" 4. ", " 4. Qh8 ", 1), sample_games()[1]]
    opener, source = served("".join(games))

    run(
        Plan(10, 5, 4, 1000),
        source,
        opener,
        tmp_path / "drive",
        tmp_path / "disk",
        CODE,
    )

    out = capfd.readouterr()
    everything = out.out + out.err + caplog.text
    for path in tmp_path.rglob("*"):
        if path.is_file():
            everything += path.read_bytes().decode("latin-1")
    for name in ("Zebulon", "Xanthippe", "Quirkle", "Voss", "Qh8"):
        assert name not in everything
    assert "Shard 0 written: 3 games read" in out.out


def test_the_command_line_takes_the_hashes_and_an_optional_shard_limit(
    tmp_path: Path,
) -> None:
    opener, source = served(many_games(12))
    arguments = [
        "--out-dir", str(tmp_path / "drive"),
        "--work-dir", str(tmp_path / "disk"),
        "--zip-sha256", "a" * 64,
        "--commit", "b" * 40,
    ]  # fmt: skip

    assert (
        data.main([*arguments, "--shards", "1"], source=source, open_stream=opener) == 0
    )

    assert (
        json.loads((tmp_path / "drive" / "manifest.json").read_text())["commit"]
        == "b" * 40
    )


def test_the_command_flushes_each_line_as_it_is_logged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opener, source = served(many_games(12))
    spy = LineSpy()
    monkeypatch.setattr(sys, "stdout", spy)

    data.main(
        [
            "--out-dir",
            str(tmp_path / "drive"),
            "--work-dir",
            str(tmp_path / "disk"),
            "--zip-sha256",
            "a" * 64,
            "--commit",
            "b" * 40,
        ],  # fmt: skip
        source=source,
        open_stream=opener,
    )

    assert "Shard 0 written" in spy.getvalue()
    assert spy.unflushed_lines == 0


@pytest.mark.parametrize(
    "bad",
    [
        ["--zip-sha256", "xyz"],
        ["--commit", "B" * 40],
        ["--shards", "0"],
        ["--shards", "many"],
    ],
)
def test_the_command_line_refuses_bad_values(tmp_path: Path, bad: list[str]) -> None:
    arguments = [
        "--out-dir", str(tmp_path / "drive"),
        "--work-dir", str(tmp_path / "disk"),
        "--zip-sha256", "a" * 64,
        "--commit", "b" * 40,
    ]  # fmt: skip
    index = arguments.index(bad[0]) if bad[0] in arguments else len(arguments)
    arguments[index : index + 2] = bad

    with pytest.raises(SystemExit):
        data.main(arguments)


def test_a_bad_game_time_neither_stops_the_job_nor_reaches_the_outputs(
    tmp_path: Path,
) -> None:
    games = sample_games()[:4]
    stamped = [
        with_tag(with_tag(g, "UTCDate", "2026.11.02"), "UTCTime", "03:04:05")
        for g in games[:2]
    ]
    garbled = [
        with_tag(with_tag(games[2], "UTCDate", "Zebulon_Quirkle"), "UTCTime", "XX"),
        with_tag(with_tag(games[3], "UTCDate", "2026.11.03"), "UTCTime", "@@@@"),
    ]
    data_bytes = ("".join(stamped + garbled)).encode().replace(b'"@@@@"', b'"\xff\xfe"')
    opener, source = served_blob(zstd_frames(data_bytes))

    done = run(
        Plan(10, 5, 4, 1000),
        source,
        opener,
        tmp_path / "drive",
        tmp_path / "disk",
        CODE,
        log=lambda _: None,
    )

    assert done.first_game == done.last_game == "2026.11.02 03:04:05"
    everything = b"".join(p.read_bytes() for p in (tmp_path / "drive").rglob("*.*"))
    assert b"Zebulon" not in everything


def drive_of(tmp_path: Path) -> Path:
    return tmp_path / "run" / "drive"


def test_a_missing_shard_file_stops_a_resume(tmp_path: Path) -> None:
    job(tmp_path, max_shards=2)
    (drive_of(tmp_path) / "validation" / "shard-00001.parquet").unlink()

    with pytest.raises(ManifestError, match="validation/shard-00001.parquet"):
        job(tmp_path)


def test_a_shard_file_with_other_rows_than_recorded_stops_a_resume(
    tmp_path: Path,
) -> None:
    job(tmp_path, max_shards=2)
    path = drive_of(tmp_path) / "train" / "shard-00000.parquet"
    table = pq.read_table(path)
    pq.write_table(table.slice(0, table.num_rows - 1), path)

    with pytest.raises(ManifestError, match="train/shard-00000.parquet"):
        job(tmp_path)


def test_a_shard_file_that_cannot_be_read_stops_a_resume(tmp_path: Path) -> None:
    job(tmp_path, max_shards=1)
    (drive_of(tmp_path) / "test" / "shard-00000.parquet").write_bytes(b"not parquet")

    with pytest.raises(ManifestError, match="test/shard-00000.parquet"):
        job(tmp_path)


def test_a_manifest_that_does_not_list_the_shards_it_counts_stops_a_resume(
    tmp_path: Path,
) -> None:
    job(tmp_path, max_shards=2)
    path = drive_of(tmp_path) / "manifest.json"
    saved = json.loads(path.read_text())
    del saved["files"]["train/shard-00001.parquet"]
    path.write_text(json.dumps(saved))

    with pytest.raises(ManifestError, match="does not list"):
        job(tmp_path)


def test_a_finished_folder_with_a_missing_shard_is_not_called_complete(
    tmp_path: Path,
) -> None:
    job(tmp_path)
    (drive_of(tmp_path) / "train" / "shard-00003.parquet").unlink()

    with pytest.raises(ManifestError, match="train/shard-00003.parquet"):
        job(tmp_path)


def test_a_second_job_on_the_same_folder_is_refused_while_one_is_running(
    tmp_path: Path,
) -> None:
    refused: list[str] = []

    def other_session(message: str) -> None:
        if not refused:
            with pytest.raises(LockHeld) as held:
                job(tmp_path, "run", max_shards=1)
            refused.append(str(held.value))

    opener, source = served(TEXT)
    run(
        PLAN,
        source,
        opener,
        tmp_path / "run" / "drive",
        tmp_path / "run" / "disk",
        CODE,
        max_shards=1,
        log=other_session,
    )

    assert "run.lock" in refused[0]
    assert not (tmp_path / "run" / "drive" / "run.lock").exists()
    assert job(tmp_path, "run", max_shards=1).shards == 2


def test_a_lock_left_behind_is_broken_on_request(tmp_path: Path) -> None:
    drive = tmp_path / "run" / "drive"
    drive.mkdir(parents=True)
    (drive / "run.lock").write_text("started 2026-12-09T10:00:00+00:00\n")
    opener, source = served(TEXT)

    with pytest.raises(LockHeld):
        job(tmp_path, max_shards=1)
    done = run(
        PLAN,
        source,
        opener,
        drive,
        tmp_path / "run" / "disk",
        CODE,
        max_shards=1,
        break_lock=True,
        log=lambda _: None,
    )

    assert done.shards == 1 and not (drive / "run.lock").exists()


def test_a_refused_job_lets_go_of_the_lock(tmp_path: Path) -> None:
    job(tmp_path, max_shards=1)

    with pytest.raises(ManifestError):
        job(tmp_path, code=Code("c" * 64, "b" * 40))
    assert not (tmp_path / "run" / "drive" / "run.lock").exists()


def test_the_command_line_can_break_a_stale_lock(tmp_path: Path) -> None:
    opener, source = served(many_games(12))
    (tmp_path / "drive").mkdir()
    (tmp_path / "drive" / "run.lock").write_text("started 2026-12-09T10:00:00+00:00\n")
    arguments = [
        "--out-dir", str(tmp_path / "drive"),
        "--work-dir", str(tmp_path / "disk"),
        "--zip-sha256", "a" * 64,
        "--commit", "b" * 40,
    ]  # fmt: skip

    with pytest.raises(LockHeld):
        data.main(arguments, source=source, open_stream=opener)
    assert (
        data.main([*arguments, "--break-lock"], source=source, open_stream=opener) == 0
    )
