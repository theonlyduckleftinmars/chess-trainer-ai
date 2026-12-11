import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import torch

from shadow import experiment, fit, parity, stats
from shadow.export import FIRST_TRAINED, load_games
from shadow.paths import REPO
from shadow.positions import build_positions
from shadow.scoring import evaluate
from shadow.split import split_games
from tests.shadow_support import (
    game_row,
    install_tiny_weights,
    rows_for,
    sensitive_model,
    write_export,
)

FLOOR = 20
UCI = re.compile(r"\b[a-h][1-8][a-h][1-8][qrbn]?\b")


@pytest.fixture(autouse=True)
def small_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(experiment, "MIN_GAMES", FLOOR)
    monkeypatch.setattr(stats, "MIN_GAMES", 5)
    monkeypatch.setattr(stats, "MIN_POSITIONS", 50)
    monkeypatch.setattr(fit, "E_MIN_UPDATES", 20)
    monkeypatch.setattr(fit, "E_MAX_UPDATES", 40)
    monkeypatch.setattr(fit, "E_CHECK_EVERY", 10)
    monkeypatch.setattr(fit, "E_PATIENCE", 20)


@pytest.fixture
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    weights_folder, out = tmp_path / "weights", tmp_path / "out"
    weights_folder.mkdir()
    install_tiny_weights(weights_folder, tmp_path / "fixture.json", monkeypatch)
    return weights_folder, out


def export_of(tmp_path: Path, blitz: int = 30, rapid: int = 8) -> Path:
    return write_export(tmp_path / "export.json", rows_for(blitz, rapid))


def run(
    export: Path, folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> tuple[dict[str, Any], str]:
    weights_folder, out = folders
    experiment.main([str(export), "--weights", str(weights_folder), "--out", str(out)])
    captured = capsys.readouterr()
    return json.loads(captured.out), captured.err


def test_count_only_reports_the_families_and_touches_no_model(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    rows = [*rows_for(30, 8), game_row(90, plies=5), {"junk": 1}]
    monkeypatch.setattr(experiment, "load_model", lambda *_: pytest.fail("model"))
    monkeypatch.setattr(parity, "verify", lambda *_: pytest.fail("parity"))

    experiment.main([str(write_export(tmp_path / "e.json", rows)), "--count-only"])

    assert capsys.readouterr().out.splitlines() == [
        "Usable games: 38. Not usable: 2.",
        "blitz: 30 games, 450 positions from half-move 11; meets the 20-game floor;"
        " held out: 6 games, 90 positions (enough to tell).",
        "rapid: 8 games, 120 positions from half-move 11; is below the 20-game floor;"
        " held out: 1 games, 15 positions (too few to tell).",
    ]


def test_a_run_reports_both_families_with_the_floor_and_the_rule_applied(
    tmp_path: Path, folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    report, _ = run(export_of(tmp_path), folders, capsys)

    assert report["unusable_rows"] == 0
    assert report["settings"]["min_games"] == FLOOR
    rapid = report["families"]["rapid"]
    assert rapid["verdict"] == experiment.NOT_ENOUGH
    assert rapid["games"]["usable"] == 8
    assert "held_out" not in rapid
    blitz = report["families"]["blitz"]
    assert blitz["games"] == {"usable": 30, "train": 22, "inner": 2, "held_out": 6}
    assert blitz["positions"] == {
        "train": 330,
        "inner": 30,
        "held_out": 90,
        "held_out_from_first_move": 120,
    }
    assert blitz["verdict"] in {stats.BETTER, stats.NOT_SHOWN}
    assert blitz["chosen"] in {"rating", "embedding"}
    assert 0 <= blitz["rating_group"] <= 10
    assert set(blitz["inner_validation"]) == {
        "rating_log_loss",
        "embedding_log_loss",
        "embedding_updates",
        "embedding_best_update",
    }
    assert (
        blitz["inner_validation"]["embedding_log_loss"]
        <= blitz["inner_validation"]["rating_log_loss"]
    )
    assert (Path(folders[1]) / "report.json").read_text() == json.dumps(
        report, indent=2
    )


def stub_embedding(
    monkeypatch: pytest.MonkeyPatch, change: float | None
) -> torch.Tensor:
    """E's answer is fixed: a vector nothing like R's group, whose inner validation
    log-loss is R's plus `change`, or R's exactly when `change` is None.
    """
    vector = sensitive_model(0).elo_embedding.weight[3].detach() + 1

    def learned(model: Any, train: Any, inner: Any, start: torch.Tensor) -> fit.Learned:
        rating = fit.mean_nll(model, inner, start.expand(len(inner), -1))
        return fit.Learned(vector, rating + (change or 0.0), 7, 5)

    monkeypatch.setattr(fit, "learn_embedding", learned)
    return vector


@pytest.mark.parametrize(
    ("change", "chosen"), [(-0.1, "embedding"), (None, "rating"), (0.1, "rating")]
)
def test_the_lower_inner_log_loss_goes_forward_and_r_wins_a_tie(
    change: float | None,
    chosen: str,
    tmp_path: Path,
    folders: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    vector = stub_embedding(monkeypatch, change)
    export = export_of(tmp_path)

    report, _ = run(export, folders, capsys)
    blitz = report["families"]["blitz"]

    assert blitz["chosen"] == chosen
    assert blitz["inner_validation"]["embedding_updates"] == 7
    assert blitz["inner_validation"]["embedding_best_update"] == 5
    model = sensitive_model(0)
    games = tuple(g for g in load_games(export).games if g.family == "blitz")
    held = build_positions(model, split_games(games).held_out, 1)
    rows = fit.group_rows(model)
    mine = rows[blitz["rating_group"]] if chosen == "rating" else vector
    baseline = evaluate(model, held, rows[held.self_bucket])
    shadow = evaluate(model, held, mine.expand(len(held), -1))
    main = held.half_move >= FIRST_TRAINED
    assert blitz["held_out"]["positions"] == int(main.sum())
    assert blitz["held_out_from_first_move"]["positions"] == len(held)
    for key, scores in (("baseline", baseline), ("shadow", shadow)):
        for name, column in (("top1", "top1"), ("top3", "top3"), ("log_loss", "nll")):
            scale = 1 if name == "log_loss" else 100
            for part, mask in (
                (blitz["held_out"], main),
                (blitz["held_out_from_first_move"], torch.ones_like(main)),
            ):
                found = float(getattr(scores, column)[mask].mean()) * scale
                assert part[key][name] == pytest.approx(found, abs=1e-4)
    for part in (blitz["held_out"], blitz["held_out_from_first_move"]):
        for name in ("top1", "top3", "log_loss"):
            interval = part["difference"][name]
            gap = part["shadow"][name] - part["baseline"][name]
            assert interval["mean"] == pytest.approx(gap, abs=2e-4)
            assert interval["low"] <= interval["mean"] <= interval["high"]
    assert set(blitz["held_out"]) == {"positions", "baseline", "shadow", "difference"}


def recorded(calls: list[str], name: str, real: Callable[..., Any]) -> Any:
    def call(*args: Any) -> Any:
        calls.append(name)
        return real(*args)

    return call


def test_every_run_checks_parity_before_it_reads_the_export_or_scores_anything(
    tmp_path: Path,
    folders: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(parity, "verify", recorded(calls, "verify", parity.verify))
    monkeypatch.setattr(
        "shadow.experiment.load_games", recorded(calls, "export", load_games)
    )
    monkeypatch.setattr(
        "shadow.experiment.measure", recorded(calls, "scored", experiment.measure)
    )

    run(export_of(tmp_path), folders, capsys)

    assert calls == ["verify", "export", "scored"]


def test_a_model_that_disagrees_with_the_fixture_stops_the_run_before_the_export(
    tmp_path: Path,
    folders: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(parity, "verify", lambda *_: ["blitz position 3"])
    monkeypatch.setattr("shadow.experiment.load_games", lambda _: pytest.fail("export"))

    with pytest.raises(SystemExit, match="does not agree.*blitz position 3"):
        experiment.main(
            [
                str(export_of(tmp_path)),
                "--weights",
                str(folders[0]),
                "--out",
                str(folders[1]),
            ]
        )
    assert not folders[1].exists()


def test_a_second_run_prints_the_stored_report_and_scores_nothing(
    tmp_path: Path,
    folders: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    export = export_of(tmp_path)
    first, _ = run(export, folders, capsys)
    markers = sorted(folders[1].glob("look-*"))
    assert len(markers) == 1
    monkeypatch.setattr(experiment, "load_model", lambda *_: pytest.fail("model"))
    monkeypatch.setattr(experiment, "measure", lambda *_: pytest.fail("scored"))

    second, log = run(export, folders, capsys)

    assert second == first
    assert "scored already" in log
    assert sorted(folders[1].glob("look-*")) == markers


def test_other_held_out_games_or_other_code_are_a_new_look(
    tmp_path: Path,
    folders: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run(export_of(tmp_path), folders, capsys)
    run(export_of(tmp_path, blitz=31), folders, capsys)
    assert len(list(folders[1].glob("look-blitz-*"))) == 2

    monkeypatch.setattr(experiment, "code_version", lambda: "changed")
    run(export_of(tmp_path, blitz=31), folders, capsys)
    assert len(list(folders[1].glob("look-blitz-*"))) == 3


def test_a_marker_that_cannot_be_read_stops_the_run_and_is_not_replaced(
    tmp_path: Path, folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    export = export_of(tmp_path)
    run(export, folders, capsys)
    (marker,) = folders[1].glob("look-blitz-*")
    marker.write_text("{")

    with pytest.raises(SystemExit, match="already taken"):
        run(export, folders, capsys)
    assert marker.read_text() == "{"


def test_too_few_held_out_positions_say_so_and_look_at_nothing(
    tmp_path: Path,
    folders: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(stats, "MIN_POSITIONS", 91)
    monkeypatch.setattr(experiment, "load_model", lambda *_: pytest.fail("model"))

    report, _ = run(export_of(tmp_path), folders, capsys)

    assert report["families"]["blitz"]["verdict"] == stats.TOO_FEW
    assert report["families"]["blitz"]["positions"]["held_out"] == 90
    assert list(folders[1].glob("look-*")) == []


def test_the_report_the_log_and_the_files_hold_no_name_id_date_or_move(
    tmp_path: Path, folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [
        {**row, "external_id": f"SECRETID{n}", "id": f"SECRETROW{n}"}
        for n, row in enumerate(rows_for(30, 8))
    ]
    export = tmp_path / "export.json"
    export.write_text(
        json.dumps({"chess_accounts": [{"username": "secretname"}], "games": rows})
    )

    experiment.main(
        [str(export), "--weights", str(folders[0]), "--out", str(folders[1])]
    )
    captured = capsys.readouterr()

    seen = [
        captured.out,
        captured.err,
        "\n".join(experiment.count_lines(load_games(export))),
    ]
    seen += [path.read_text() for path in folders[1].iterdir()]
    assert len(seen) == 5
    for text in seen:
        assert not re.search(r"secret|2026-|-01-", text, re.I)
        assert not UCI.search(text)


def test_an_export_or_an_output_folder_inside_the_repo_is_refused(
    tmp_path: Path, folders: tuple[Path, Path]
) -> None:
    export = export_of(tmp_path)

    with pytest.raises(SystemExit, match="inside the repo"):
        experiment.main([str(REPO / "export.json"), "--count-only"])
    with pytest.raises(SystemExit, match="inside the repo"):
        experiment.main(
            [str(export), "--weights", str(folders[0]), "--out", str(REPO / "out")]
        )
    assert not (REPO / "out").exists()


def test_a_run_needs_the_weights_and_an_output_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        experiment.main([str(export_of(tmp_path))])

    assert stopped.value.code == 2
    assert "--weights and --out are needed" in capsys.readouterr().err


def test_the_code_version_follows_the_package_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.py").write_text("one")
    monkeypatch.setattr(experiment, "__file__", str(tmp_path / "a.py"))
    first = experiment.code_version()

    assert experiment.code_version() == first
    (tmp_path / "a.py").write_text("two")
    assert experiment.code_version() != first
    assert len(first) == 64


def test_the_thread_cap_is_set_for_a_run(
    tmp_path: Path, folders: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    torch.set_num_threads(parity.THREADS + 1)

    run(export_of(tmp_path, blitz=2, rapid=2), folders, capsys)

    assert torch.get_num_threads() == parity.THREADS
