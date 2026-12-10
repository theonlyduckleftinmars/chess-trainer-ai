import re

import numpy as np
import pytest

from ml.evaluate import Scored
from ml.interval import paired_interval
from ml.report import group_label
from ml.scoring import Groups, Scores
from ml.settings import HALF_MOVE_BANDS
from ml.validation_report import GUARDS, INTRO, TITLE, class_result, render

POSITIONS = 600


def synthetic(far_gap: bool = True, seed: int = 3) -> Scored:
    """Three rating groups, 20 games each of 10 positions, with a hand-set difference
    between the two models and a spread of half-move numbers over three bands.
    """
    rng = np.random.default_rng(seed)
    bucket = np.repeat(np.array([2, 5, 9], np.int64), POSITIONS // 3)
    games = np.repeat(np.arange(POSITIONS // 10, dtype=np.int64), 10)
    far = (bucket == 9) if far_gap else np.zeros(POSITIONS, np.bool_)
    maia_top1 = rng.random(POSITIONS) < 0.5
    ours_top1 = maia_top1 ^ (rng.random(POSITIONS) < 0.1)
    ours_top3 = ours_top1 | (rng.random(POSITIONS) < 0.3)
    maia_top3 = maia_top1 | (rng.random(POSITIONS) < 0.3)
    half_move = rng.choice([12, 25, 45], POSITIONS).tolist()
    loss = np.zeros(POSITIONS)
    return Scored(
        "blitz",
        {"half_move": half_move},
        Groups(bucket, far),
        games,
        np.zeros(POSITIONS, np.bool_),
        Scores(ours_top1, ours_top3, loss),
        Scores(maia_top1, maia_top3, loss),
    )


def test_the_macro_intervals_are_paired_interval_on_the_classs_own_arrays() -> None:
    part = synthetic()
    found = class_result(part)

    for line, field in ((found.top1, "top1"), (found.top3, "top3")):
        expected = paired_interval(
            getattr(part.ours, field),
            getattr(part.maia, field),
            part.groups.bucket,
            part.games,
        )
        assert line.interval == expected
        assert line.n == POSITIONS
    assert found.top1.ours == pytest.approx(
        np.mean([part.ours.top1[part.groups.bucket == g].mean() for g in (2, 5, 9)])
    )
    assert found.top3.maia == pytest.approx(
        np.mean([part.maia.top3[part.groups.bucket == g].mean() for g in (2, 5, 9)])
    )
    assert found.positions == POSITIONS and found.groups == 3


def test_each_rating_group_is_its_own_interval_on_its_own_positions() -> None:
    part = synthetic()
    found = class_result(part)

    assert [line.label for line in found.by_group] == [
        group_label(n) for n in (2, 5, 9)
    ]
    for line, number in zip(found.by_group, (2, 5, 9), strict=True):
        mine = part.groups.bucket == number
        expected = paired_interval(
            part.ours.top1[mine],
            part.maia.top1[mine],
            part.groups.bucket[mine],
            part.games[mine],
        )
        assert line.n == mine.sum()
        assert line.ours == pytest.approx(part.ours.top1[mine].mean())
        assert line.maia == pytest.approx(part.maia.top1[mine].mean())
        assert line.interval == expected
        assert line.interval.difference == pytest.approx(
            100 * (part.ours.top1[mine].mean() - part.maia.top1[mine].mean())
        )


def test_each_half_move_band_pools_the_groups_and_has_one_interval_of_its_own() -> None:
    part = synthetic()
    found = class_result(part)
    half = np.array(part.rows["half_move"])

    assert [line.label for line in found.by_band] == ["11-20", "21-30", "41-60"]
    for line, (low, high) in zip(
        found.by_band, ((11, 21), (21, 31), (41, 61)), strict=True
    ):
        mine = (half >= low) & (half < high)
        expected = paired_interval(
            part.ours.top1[mine],
            part.maia.top1[mine],
            np.zeros(mine.sum(), np.int64),
            part.games[mine],
        )
        assert line.n == mine.sum()
        assert line.ours == pytest.approx(part.ours.top1[mine].mean())
        assert line.maia == pytest.approx(part.maia.top1[mine].mean())
        assert line.interval == expected
    assert sum(line.n for line in found.by_band) == POSITIONS


def test_the_far_positions_are_a_macro_over_the_groups_that_have_them() -> None:
    part = synthetic()
    far = part.groups.far
    found = class_result(part).far

    assert found is not None
    assert found.n == far.sum()
    assert found.interval == paired_interval(
        part.ours.top1[far],
        part.maia.top1[far],
        part.groups.bucket[far],
        part.games[far],
    )
    assert found.ours == pytest.approx(part.ours.top1[far].mean())
    assert class_result(synthetic(far_gap=False)).far is None


def test_the_lowest_group_is_the_one_with_the_smallest_top_one_difference() -> None:
    text = render([], [class_result(synthetic())])
    found = class_result(synthetic())
    lowest = min(found.by_group, key=lambda line: line.interval.difference)

    assert re.search(rf"^  lowest group, {lowest.label} +{lowest.n} ", text, re.M)


def test_no_positions_give_no_result() -> None:
    empty = Scored(
        "blitz",
        {"half_move": []},
        Groups(np.zeros(0, np.int64), np.zeros(0, np.bool_)),
        np.zeros(0, np.int64),
        np.zeros(0, np.bool_),
        Scores(np.zeros(0, np.bool_), np.zeros(0, np.bool_), np.zeros(0)),
        Scores(np.zeros(0, np.bool_), np.zeros(0, np.bool_), np.zeros(0)),
    )

    with pytest.raises(ValueError, match="no positions"):
        class_result(empty)


def test_the_text_says_what_it_is_and_gives_no_verdict_or_target() -> None:
    text = render([("Month", "2026-11")], [class_result(synthetic())])

    assert text.startswith(f"{TITLE}\n")
    assert "This is the validation split. It is not the test split" in text
    assert "nothing here is a verdict" in " ".join(text.split())
    assert "Month: 2026-11" in text
    assert not re.search(r"beats|within a point|worse", text, re.I)
    assert "Verdicts" not in text and "Accuracy target" not in text
    assert "Test split" not in text and "evaluation report" not in text
    assert "scored once" not in text
    assert all(line in text for line in GUARDS)
    assert all(line in text for line in INTRO)


def test_the_text_names_d84s_quantities_the_two_tables_and_that_bands_are_pooled() -> (
    None
):
    text = render([], [class_result(synthetic())])

    assert "D84's quantities (hit rates in %, differences in points)" in text
    for label in ("macro top-1", "macro top-3", "far positions, macro top-1"):
        assert re.search(rf"^  {label} +\d+ ", text, re.M)
    assert "Top-1 by the mover's rating group" in text
    assert "Top-1 by half-move band (positions pooled over the rating groups)" in text
    assert "== blitz: 600 positions, 3 of 11 rating groups ==" in text


def test_it_says_there_is_no_far_group_when_there_are_no_such_positions() -> None:
    text = render([], [class_result(synthetic(far_gap=False))])

    assert "far positions, macro top-1: no such positions" in text


def test_the_interval_count_line_counts_the_intervals_printed_and_names_d84s_two() -> (
    None
):
    first, second = class_result(synthetic()), class_result(synthetic(seed=4))
    text = render([], [first, second])

    printed = len(re.findall(r"\[[-+][\d.]+, [-+][\d.]+\]", text))
    shown = int(re.search(r"This report prints (\d+) intervals", text).group(1))  # type: ignore[union-attr]
    assert shown + 2 == printed
    assert "each a 95% interval" in text and "one or two" in text
    assert "Only the two macro top-1 intervals, one per time class" in text


def test_the_overall_figure_is_the_macro_over_the_cells_and_not_a_d84_quantity() -> (
    None
):
    first, second = class_result(synthetic()), class_result(synthetic(seed=4))
    text = render([], [first, second])
    cells = [*first.by_group, *second.by_group]
    ours = 100 * np.mean([line.ours for line in cells])
    maia = 100 * np.mean([line.maia for line in cells])

    assert "the macro over the 6 cells" in text
    assert "Not a D84 quantity" in text
    assert (
        f"ours {ours:6.2f} %   Maia-2 {maia:6.2f} %   diff {ours - maia:+.2f}" in text
    )


def test_an_interval_that_cannot_be_estimated_is_said_so() -> None:
    part = synthetic()
    one_game = Scored(
        part.name,
        part.rows,
        part.groups,
        np.zeros(POSITIONS, np.int64),
        part.engine,
        part.ours,
        part.maia,
    )

    text = render([], [class_result(one_game)])

    assert "not estimable" in text and "inf" not in text
    assert "This report prints 0 intervals" in text
    assert HALF_MOVE_BANDS[0][0] in text
