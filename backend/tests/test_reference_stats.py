import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from app.engine import NODE_LIMIT
from app.weakness_tags import PHASE_VERSION
from scripts import reference_stats as stats
from scripts.reference_config import ROWS, WEIGHTS

FIXTURES = Path(__file__).parent / "fixtures"
SHIPPED_FILES = [FIXTURES / "player_card_reference.json"]


def game(
    key: str, group: int = 1400, time_class: str = "blitz", **rows: list[int]
) -> dict[str, Any]:
    base = {row: [40, 0, 0, 0] for row in ROWS}
    return {"key": key, "group": group, "time_class": time_class, "rows": base | rows}


def test_weights_are_three_two_one() -> None:
    assert WEIGHTS == {"blunder": 3, "mistake": 2, "inaccuracy": 1}
    assert stats.weighted([1, 1, 1]) == 6
    assert stats.weighted([4, 0, 2]) == 10


def test_the_rate_is_pooled_over_games_not_averaged() -> None:
    games = [
        game("a", tactics=[10, 0, 0, 1]),
        game("b", tactics=[90, 0, 1, 0]),
    ]
    row = stats.row_stats(games, "tactics", (1,))
    assert row.moves == 100
    assert row.rate == pytest.approx(5.0)
    assert row.flagged == {"inaccuracy": 0, "mistake": 1, "blunder": 1}


def test_no_moves_means_no_rate_and_no_range() -> None:
    row = stats.row_stats([game("a", endgame=[0, 0, 0, 0])], "endgame", (1,))
    assert (row.rate, row.low, row.high, row.within) == (None, None, None, False)
    assert stats.pooled_rate(0, 0) is None
    assert stats.bootstrap_range([], [], (1,)) is None


def test_the_bootstrap_is_fixed_by_its_seed() -> None:
    moves = [40, 55, 30, 70, 45, 60]
    points = [0, 3, 1, 5, 0, 2]
    first = stats.bootstrap_range(moves, points, (7, 1))
    assert first == stats.bootstrap_range(moves, points, (7, 1))
    assert first != stats.bootstrap_range(moves, points, (7, 2))
    assert first is not None
    low, high = first
    pooled = 100 * sum(points) / sum(moves)
    assert low < pooled < high


def test_identical_games_have_no_spread() -> None:
    low, high = stats.bootstrap_range([50] * 20, [2] * 20, (3,)) or (0, 0)
    assert low == pytest.approx(4.0)
    assert high == pytest.approx(4.0)


def test_a_90_percent_range_is_narrower_than_a_99_percent_one() -> None:
    moves = [40] * 50
    points = [n % 7 for n in range(50)]
    narrow = stats.bootstrap_range(moves, points, (1,), confidence=0.90)
    wide = stats.bootstrap_range(moves, points, (1,), confidence=0.99)
    assert narrow and wide
    assert wide[0] < narrow[0] and narrow[1] < wide[1]


@pytest.mark.parametrize(
    ("rate", "low", "high", "expected"),
    [
        (10.0, 8.0, 12.0, True),
        (10.0, 7.99, 12.0, False),
        (10.0, 8.0, 12.01, False),
        (10.0, 9.0, 11.0, True),
        (0.0, 0.0, 0.0, True),
        (0.0, 0.0, 0.5, False),
        (None, None, None, False),
        (10.0, None, 11.0, False),
    ],
)
def test_the_range_must_sit_within_20_percent_of_the_rate(
    rate: float | None, low: float | None, high: float | None, expected: bool
) -> None:
    assert stats.within_tolerance(rate, low, high) is expected


def test_failed_and_repeated_games_are_not_counted_twice() -> None:
    failed = {"key": "a", "group": 1400, "time_class": "blitz", "failed": "x"}
    records = [failed, game("b"), game("b"), game("c")]
    assert [r["key"] for r in stats.finished(records)] == ["b", "c"]


def test_a_later_good_record_replaces_an_earlier_failure() -> None:
    failed = {"key": "a", "group": 1400, "time_class": "blitz", "failed": "x"}
    assert [r["key"] for r in stats.finished([failed, game("a")])] == ["a"]


def sample_output() -> dict[str, Any]:
    games = [game(f"k{n}", tactics=[40, 0, n % 2, 0]) for n in range(30)]
    games += [game(f"r{n}", 1800, "rapid") for n in range(5)]
    return stats.build_output(games)


def test_output_holds_every_cell_with_games_and_its_cutoffs() -> None:
    output = sample_output()
    cells = {(c["group"], c["time_class"]): c for c in output["cells"]}
    assert set(cells) == {(1400, "blitz"), (1800, "rapid")}
    blitz = cells[(1400, "blitz")]
    assert blitz["games"] == 30
    assert blitz["cutoffs"] == {"inaccuracy": None, "mistake": 10, "blunder": 20}
    assert cells[(1800, "rapid")]["cutoffs"] == {
        "inaccuracy": 5,
        "mistake": 10,
        "blunder": 15,
    }
    assert set(blitz["rows"]) == set(ROWS)
    assert blitz["rows"]["tactics"]["moves"] == 1200
    assert blitz["rows"]["tactics"]["rate"] == pytest.approx(100 * 30 / 1200)


def test_output_names_no_game_player_day_or_page() -> None:
    text = json.dumps(sample_output()["cells"]).lower()
    for word in ("http", "lichess", "key", "k0", "pgn", "date", "name", '"id"'):
        assert word not in text


def test_an_unplayed_group_is_not_in_the_output() -> None:
    assert stats.build_output([])["cells"] == []


@pytest.mark.parametrize("path", SHIPPED_FILES, ids=lambda path: path.name)
def test_a_data_file_was_made_with_the_constants_in_the_code(path: Path) -> None:
    assert stats.check_constants(json.loads(path.read_text())) == []


def test_the_constants_are_the_ones_the_app_reviews_with() -> None:
    now = stats.constants()
    assert now["node_limit"] == NODE_LIMIT
    assert now["phase_version"] == PHASE_VERSION
    assert now["weights"] == WEIGHTS


@pytest.mark.parametrize(
    ("name", "changed"),
    [
        ("phase_version", PHASE_VERSION + 1),
        ("node_limit", NODE_LIMIT * 2),
        ("weights", {"inaccuracy": 1, "mistake": 2, "blunder": 4}),
        ("group_edges", [1000, 1300]),
        ("time_classes", ["blitz"]),
        ("confidence", 0.95),
        ("tolerance", 0.1),
        ("rows", ["tactics"]),
        ("site", "chesscom"),
        ("format", 99),
    ],
)
def test_a_changed_constant_is_reported(name: str, changed: object) -> None:
    data: Mapping[str, Any] = {**sample_output(), name: changed}
    assert [line.split(":")[0] for line in stats.check_constants(data)] == [name]


def test_a_missing_constant_and_changed_cutoffs_are_reported() -> None:
    data = sample_output()
    del data["phase_version"]
    data["cells"][0]["cutoffs"]["blunder"] = 99
    problems = stats.check_constants(data)
    assert len(problems) == 2
    assert problems[0].startswith("phase_version")
    assert "cutoffs of group 1400" in problems[1]
