import math

from ml.interval import Interval
from ml.report import (
    BandReport,
    BenchmarkRow,
    ClassReport,
    Engine,
    group_label,
    render,
)
from ml.scoring import Metrics, Summary
from ml.verdict import BEATS, WITHIN, WORSE, Comparison


def summary(top1: float, far: bool = True) -> Summary:
    cells = {0: Metrics(500, top1, 0.70, 2.5), 6: Metrics(500, top1 + 0.02, 0.75, 2.0)}
    macro = Metrics(1000, top1 + 0.01, 0.725, 2.25)
    return Summary(cells, {6: cells[6]} if far else {}, macro, macro if far else None)


def bands(first: float, one: str, two: str) -> BandReport:
    return BandReport(
        {one: Metrics(400, first, 0.70, 2.5), two: Metrics(50, first, 0.60, 3.0)},
        {one: Metrics(400, 0.50, 0.70, 2.5), two: Metrics(50, 0.45, 0.65, 3.0)},
    )


def class_report(
    name: str,
    verdict: str,
    engine: bool = True,
    top1: float = 0.52,
    interval: Interval = Interval(2.0, 0.5, 3.5),
) -> ClassReport:
    ours, maia = summary(top1, far=False), summary(0.50, far=False)
    found = Comparison(2.0, 0.0, 2.0, None, interval, Interval(0.0, -1.0, 1.0))
    shown = Engine(ours, maia, summary(0.30, far=False)) if engine else None
    return ClassReport(
        name,
        ours,
        maia,
        found,
        verdict,
        shown,
        bands(0.55, "11-20", "61+"),
        bands(0.40, "30-59 s", "600+ s"),
    )


def test_the_groups_are_named_by_their_rating_range() -> None:
    assert [group_label(n) for n in (0, 1, 6, 9, 10)] == [
        "under 1100",
        "1100-1199",
        "1600-1699",
        "1900-1999",
        "2000 and up",
    ]


def test_the_report_leads_with_the_facts_and_a_verdict_per_class_in_exact_words() -> (
    None
):
    text = render(
        [("Month", "2026-11"), ("Commit", "abc")],
        [class_report("blitz", BEATS), class_report("rapid", WORSE)],
        None,
    )

    lines = text.splitlines()
    assert lines[:2] == [
        "Chess Coach evaluation report",
        "Test split only, scored once.",
    ]
    assert "Month: 2026-11" in lines and "Commit: abc" in lines
    assert lines[lines.index("Verdicts against Maia-2") + 1 :][:2] == [
        "  blitz: beats",
        "  rapid: worse",
    ]
    assert 'D73: only "beats" qualifies for replacing Maia-2' in text
    assert "== blitz: beats ==" in lines and "== rapid: worse ==" in lines
    assert text.endswith("(no benchmark file was given)\n")


def test_within_a_point_is_everything_that_is_neither_worse_nor_beats() -> None:
    text = render([], [class_report("blitz", WITHIN)], None)

    assert "  within a point  anything else\n" in text
    assert "that lower end not above zero" not in text


def test_the_numbers_are_percentages_with_signed_differences_and_the_rules_shown() -> (
    None
):
    text = render([], [class_report("blitz", BEATS)], None)

    assert "Macro over 2 of 11 rating groups, 1000 positions" in text
    assert "  top-1        53.00  51.00     +2.00" in text
    assert "  macro top-1                   +2.00   worse below -1" in text
    assert "  lowest group top-1            +2.00   worse below -2" in text
    assert "  far positions, macro top-1    no such positions   worse below -2" in text
    assert (
        "  1600-1699        500    54.00  52.00  +2.00    75.00  75.00  +0.00" in text
    )
    assert "  no such positions" in text


def test_stockfish_is_shown_beside_both_models_when_it_played() -> None:
    with_engine = render([], [class_report("blitz", BEATS)], None)
    without = render([], [class_report("blitz", BEATS, engine=False)], None)

    assert "Stockfish 19 on the same positions" in with_engine
    assert "  macro                 31.00     53.00  51.00" in with_engine
    assert "Stockfish 19" not in without


def test_the_benchmark_section_is_marked_as_reported_only() -> None:
    rows = [
        BenchmarkRow(
            "blitz", Metrics(640, 0.06, 0.17, 3.5), Metrics(640, 0.07, 0.18, 3.4), 0.38
        )
    ]

    text = render([], [class_report("blitz", BEATS)], (rows, 18))

    assert "== Benchmark games: 18 games ==" in text
    assert "Reported only, never part of a verdict" in text
    assert "  blitz    640     6.00   7.00  38.00" in text


def test_a_class_without_positions_says_so_instead_of_numbers() -> None:
    empty = Summary({}, {}, None, None)
    report = ClassReport(
        "blitz",
        empty,
        empty,
        Comparison(
            0.0, 0.0, 0.0, None, Interval(0.0, -1.0, 1.0), Interval(0.0, -1.0, 1.0)
        ),
        "worse",
        None,
        BandReport({}, {}),
        BandReport({}, {}),
    )

    assert "No positions were scored" in render([], [report], None)


def test_the_macro_lines_show_each_difference_with_its_95_percent_interval() -> None:
    text = render([], [class_report("blitz", BEATS)], None)

    assert "  top-1        53.00  51.00     +2.00   [+0.50, +3.50]" in text
    assert "  top-3        72.50  72.50     +0.00   [-1.00, +1.00]" in text
    assert "95% interval" in text and "the game as the unit" in text


def test_an_interval_that_cannot_be_estimated_is_said_so_not_printed_as_inf() -> None:
    open_ended = Interval(2.0, -math.inf, math.inf)
    text = render([], [class_report("blitz", WITHIN, interval=open_ended)], None)

    assert "  top-1        53.00  51.00     +2.00   not estimable" in text
    assert "inf" not in text
    assert "  top-1 interval, low end       not estimable" in text


def test_the_rules_say_beats_needs_the_top_one_interval_above_zero() -> None:
    text = render([], [class_report("blitz", BEATS)], None)

    assert "  top-1 interval, low end       +0.50   beats needs above 0" in text
    assert "lower end of the 95% interval of the macro top-1 difference" in text


def test_each_class_says_whether_our_model_meets_the_accuracy_target() -> None:
    met = render([], [class_report("blitz", BEATS)], None)
    missed = render([], [class_report("rapid", WORSE, top1=0.40)], None)

    target = "Accuracy target (macro top-1 at least 48%, no rating group below 44%)"
    assert f"{target}: met (macro 53.00%, lowest group 52.00%)" in met
    assert f"{target}: not met (macro 41.00%, lowest group 40.00%)" in missed


def test_accuracy_by_half_move_band_and_clock_band_is_shown_for_both_models() -> None:
    text = render([], [class_report("blitz", BEATS)], None)

    assert "By half-move band (positions pooled)" in text
    assert "By the mover's clock band (positions pooled)" in text
    assert "  band" in text
    assert "  11-20            400    55.00  50.00  +5.00" in text
    assert "  600+ s            50    40.00  45.00  -5.00" in text
