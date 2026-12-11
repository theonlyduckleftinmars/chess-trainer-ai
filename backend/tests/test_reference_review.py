import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from app.engine import EngineUnavailable
from app.evals import Position
from app.explain import MistakeType
from app.judging import Severity
from app.weakness_tags import GameTags, Phase, Tagged
from scripts import reference_review as review
from scripts.reference_sample import Sampled
from tests.reference_games import LINE

WHITE_BLUNDER = 3


def position(cp: int) -> Position:
    return Position(cp=cp, best="a2a3")


def evaluate(moves: Sequence[str], drawn: bool) -> list[Position]:
    return [position(0 if n < WHITE_BLUNDER else -600) for n in range(len(moves) + 1)]


def sampled(key: str = "k1", group: int = 1400) -> Sampled:
    return Sampled(key, group, "blitz", tuple(LINE), drawn=False)


def test_a_game_is_reviewed_for_both_players_at_the_groups_cutoffs() -> None:
    record = review.review(sampled(), evaluate)
    assert record["key"] == "k1"
    rows = record["rows"]
    assert rows["opening"] == [20, 0, 0, 1]
    assert rows["middlegame"] == [2, 0, 0, 0]
    assert rows["endgame"] == [0, 0, 0, 0]
    assert sum(rows["tactics"][1:]) + sum(rows["defence"][1:]) <= 1
    assert rows["tactics"][0] == rows["defence"][0] == 22


def test_the_high_band_has_inaccuracies_and_a_low_group_does_not() -> None:
    def small_slip(moves: Sequence[str], drawn: bool) -> list[Position]:
        return [
            position(0 if n < WHITE_BLUNDER else -60) for n in range(len(moves) + 1)
        ]

    high = review.review(sampled(group=1800), small_slip)["rows"]["opening"]
    low = review.review(sampled(group=1400), small_slip)["rows"]["opening"]
    assert high[1:] == [1, 0, 0]
    assert low[1:] == [0, 0, 0]


def test_the_engine_is_given_the_moves_and_whether_the_game_was_drawn() -> None:
    seen = []

    def spy(moves: Sequence[str], drawn: bool) -> list[Position]:
        seen.append((tuple(moves), drawn))
        return evaluate(moves, drawn)

    review.review(Sampled("k", 1400, "blitz", tuple(LINE), drawn=True), spy)
    assert seen == [(tuple(LINE), True)]


def test_an_engine_failure_is_recorded_not_raised() -> None:
    def broken(moves: Sequence[str], drawn: bool) -> list[Position]:
        raise EngineUnavailable("no engine")

    assert review.review(sampled(), broken) == {
        "key": "k1",
        "group": 1400,
        "time_class": "blitz",
        "failed": "engine_unavailable",
    }


def test_results_are_appended_and_read_back(tmp_path: Path) -> None:
    path = tmp_path / "results.jsonl"
    assert review.load_results(path) == []
    review.append_result(path, {"key": "a", "rows": {}})
    review.append_result(path, {"key": "b", "failed": "x"})
    assert [r["key"] for r in review.load_results(path)] == ["a", "b"]


def test_a_line_cut_off_by_a_kill_is_dropped_and_cut_from_the_file(
    tmp_path: Path,
) -> None:
    path = tmp_path / "results.jsonl"
    review.append_result(path, {"key": "a", "rows": {}})
    with path.open("a") as handle:
        handle.write('{"key": "b", "ro')
    assert [r["key"] for r in review.load_results(path)] == ["a"]
    review.append_result(path, {"key": "c", "rows": {}})
    assert [json.loads(line)["key"] for line in path.read_text().splitlines()] == [
        "a",
        "c",
    ]


def test_a_file_that_is_only_a_torn_line_is_emptied(tmp_path: Path) -> None:
    path = tmp_path / "results.jsonl"
    path.write_text('{"ke')
    assert review.load_results(path) == []
    assert path.read_text() == ""


def test_a_corrupt_line_in_the_middle_is_an_error(tmp_path: Path) -> None:
    path = tmp_path / "results.jsonl"
    path.write_text('{"key": "a"}\nnot json\n{"key": "c"}\n')
    with pytest.raises(json.JSONDecodeError):
        review.load_results(path)


def test_finished_games_are_not_reviewed_again_but_failed_ones_are() -> None:
    games = [sampled("a"), sampled("b"), sampled("c")]
    done: list[dict[str, Any]] = [{"key": "a", "rows": {}}, {"key": "b", "failed": "x"}]
    assert [g.key for g in review.pending(games, done)] == ["b", "c"]


def tag(n: int, kind: MistakeType, phase: Phase, severity: Severity) -> Tagged:
    return Tagged(n, severity, kind, phase, "unknown")


def test_every_mistake_type_lands_in_its_rows() -> None:
    flagged = (
        tag(1, "missed_mate", "opening", "blunder"),
        tag(2, "missed_piece", "middlegame", "mistake"),
        tag(3, "missed_pawn", "endgame", "inaccuracy"),
        tag(4, "allowed_mate", "opening", "blunder"),
        tag(5, "left_piece", "middlegame", "mistake"),
        tag(6, "left_pawn", "endgame", "inaccuracy"),
        tag(7, "stalemate", "opening", "mistake"),
        tag(8, "other", "endgame", "mistake"),
    )
    tags = GameTags({"opening": 10, "middlegame": 20, "endgame": 5}, flagged)
    rows = review._side_rows(tags)
    assert rows["tactics"] == [35, 1, 1, 1]
    assert rows["defence"] == [35, 1, 1, 1]
    assert rows["opening"] == [10, 0, 1, 2]
    assert rows["middlegame"] == [20, 0, 2, 0]
    assert rows["endgame"] == [5, 2, 1, 0]
