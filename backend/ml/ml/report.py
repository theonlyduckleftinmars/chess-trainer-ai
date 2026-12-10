import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TypeVar

from app.judging import MAIA_BUCKETS
from ml.interval import Interval
from ml.scoring import Metrics, Summary
from ml.verdict import (
    CELL,
    FAR,
    POINT,
    TARGET_GROUP,
    TARGET_MACRO,
    Comparison,
    target_of,
)

Key = TypeVar("Key")

RULES = (
    "How the verdict is reached, per time class, on the test split (plan section 7;",
    'D73: only "beats" qualifies for replacing Maia-2):',
    f"  worse           macro top-1 or macro top-3 more than {POINT:g} point below",
    f"                  Maia-2's, or a rating group more than {CELL:g} points below",
    "                  on top-1, or the positions where the two players' groups",
    f"                  are 2 or more apart more than {FAR:g} points below on top-1",
    "  beats           none of that, macro top-3 not below Maia-2's, and the",
    "                  lower end of the 95% interval of the macro top-1 difference",
    "                  above zero",
    "  within a point  none of that, and that lower end not above zero",
    "Macro is the plain average over the rating groups of the mover. The 95% interval",
    "is on paired differences over the same positions, with the game as the unit",
    "within each rating group and the groups combined as the macro is (normal",
    "approximation); it is open when a group holds the positions of a single game.",
)
BENCHMARK_NOTE = (
    "Reported only, never part of a verdict: the games are from 2013, have no clocks,",
    "and fall inside Maia-2's training window. Bullet and blitz games go to the blitz",
    "model, the others to the rapid one, as in the app. Positions from half-move 11.",
)


def _head(first: str) -> str:
    return (
        f"  {first:<12} {'n':>7}   top-1 ours  Maia-2    diff"
        "   top-3 ours  Maia-2    diff   loss ours  Maia-2"
    )


@dataclass(frozen=True)
class Engine:
    """Ours, Maia-2 and Stockfish on the same positions."""

    ours: Summary
    maia: Summary
    stockfish: Summary


@dataclass(frozen=True)
class BandReport:
    """Positions pooled by band, for our model and for Maia-2."""

    ours: dict[str, Metrics]
    maia: dict[str, Metrics]


@dataclass(frozen=True)
class ClassReport:
    name: str
    ours: Summary
    maia: Summary
    comparison: Comparison
    verdict: str
    engine: Engine | None
    half_moves: BandReport
    clocks: BandReport


@dataclass(frozen=True)
class BenchmarkRow:
    name: str
    ours: Metrics
    maia: Metrics
    stockfish_top1: float


def group_label(number: int) -> str:
    if number == 0:
        return "under 1100"
    if number == MAIA_BUCKETS - 1:
        return "2000 and up"
    return f"{1000 + 100 * number}-{1099 + 100 * number}"


def _pct(value: float) -> str:
    return f"{100 * value:6.2f}"


def _diff(ours: float, theirs: float) -> str:
    return f"{100 * (ours - theirs):+6.2f}"


def _interval(found: Interval) -> str:
    if not (math.isfinite(found.low) and math.isfinite(found.high)):
        return "not estimable"
    return f"[{found.low:+.2f}, {found.high:+.2f}]"


def _macro_lines(report: ClassReport) -> list[str]:
    ours, maia = report.ours.macro, report.maia.macro
    if ours is None or maia is None:
        return ["No positions were scored"]
    found, comparison = len(report.ours.cells), report.comparison
    loss = f"{ours.loss:6.3f} {maia.loss:6.3f}    {ours.loss - maia.loss:+6.3f}"
    return [
        f"Macro over {found} of {MAIA_BUCKETS} rating groups, {ours.n} positions",
        "                 ours  Maia-2    diff (points)   95% interval of the diff",
        f"  top-1       {_pct(ours.top1)} {_pct(maia.top1)}    "
        f"{_diff(ours.top1, maia.top1)}   {_interval(comparison.top1_interval)}",
        f"  top-3       {_pct(ours.top3)} {_pct(maia.top3)}    "
        f"{_diff(ours.top3, maia.top3)}   {_interval(comparison.top3_interval)}",
        f"  log-loss    {loss}   (lower is better; reported, not judged)",
    ]


def _rule_lines(found: Comparison) -> list[str]:
    far = "no such positions" if found.far is None else f"{found.far:+.2f}"
    low = found.top1_interval.low
    shown = "not estimable" if not math.isfinite(low) else f"{low:+.2f}"
    return [
        "Rules (differences in points)",
        f"  macro top-1                   {found.top1:+.2f}   worse below {-POINT:g}",
        f"  macro top-3                   {found.top3:+.2f}   worse below {-POINT:g}",
        f"  lowest group top-1            {found.worst_cell:+.2f}   "
        f"worse below {-CELL:g}",
        f"  far positions, macro top-1    {far}   worse below {-FAR:g}",
        f"  top-1 interval, low end       {shown}   beats needs above 0",
    ]


def _target_line(report: ClassReport) -> str:
    asked = (
        f"Accuracy target (macro top-1 at least {TARGET_MACRO:.0%}, "
        f"no rating group below {TARGET_GROUP:.0%})"
    )
    found = target_of(report.ours)
    if found is None:
        return f"{asked}: not judged, no positions"
    state = "met" if found.met else "not met"
    return (
        f"{asked}: {state} (macro {100 * found.macro:.2f}%, "
        f"lowest group {100 * found.lowest:.2f}%)"
    )


def _table(
    title: str,
    first: str,
    ours: Mapping[Key, Metrics],
    maia: Mapping[Key, Metrics],
    label: Callable[[Key], str],
) -> list[str]:
    lines = [title, _head(first)]
    if not ours:
        lines.append("  no such positions")
    for key, a in ours.items():
        b = maia[key]
        lines.append(
            f"  {label(key):<12} {a.n:>7}   {_pct(a.top1)} {_pct(b.top1)} "
            f"{_diff(a.top1, b.top1)}   {_pct(a.top3)} {_pct(b.top3)} "
            f"{_diff(a.top3, b.top3)}   {a.loss:6.3f} {b.loss:6.3f}"
        )
    return lines


def _engine_lines(engine: Engine) -> list[str]:
    lines = [
        "Stockfish 19 on the same positions (top-1 only: it gives no chances)",
        "  group             n   Stockfish    ours  Maia-2",
    ]
    for number in sorted(engine.stockfish.cells):
        found = engine.stockfish.cells[number]
        lines.append(
            f"  {group_label(number):<12} {found.n:>7}   {_pct(found.top1)}    "
            f"{_pct(engine.ours.cells[number].top1)} "
            f"{_pct(engine.maia.cells[number].top1)}"
        )
    stockfish, ours, maia = (
        engine.stockfish.macro,
        engine.ours.macro,
        engine.maia.macro,
    )
    if stockfish is not None and ours is not None and maia is not None:
        lines.append(
            f"  macro                {_pct(stockfish.top1)}    "
            f"{_pct(ours.top1)} {_pct(maia.top1)}"
        )
    return lines


def _class_lines(report: ClassReport) -> list[str]:
    lines = [f"== {report.name}: {report.verdict} ==", ""]
    lines += _macro_lines(report) + [""] + _rule_lines(report.comparison) + [""]
    lines += [_target_line(report), ""]
    lines += _table(
        "All positions, by the mover's rating group",
        "group",
        report.ours.cells,
        report.maia.cells,
        group_label,
    )
    lines += [""] + _table(
        "Positions where the two players' groups are 2 or more apart",
        "group",
        report.ours.far,
        report.maia.far,
        group_label,
    )
    lines += [""] + _table(
        "By half-move band (positions pooled)",
        "band",
        report.half_moves.ours,
        report.half_moves.maia,
        str,
    )
    lines += [""] + _table(
        "By the mover's clock band (positions pooled)",
        "band",
        report.clocks.ours,
        report.clocks.maia,
        str,
    )
    if report.engine is not None:
        lines += [""] + _engine_lines(report.engine)
    return lines


def _benchmark_lines(rows: Sequence[BenchmarkRow], games: int) -> list[str]:
    lines = [f"== Benchmark games: {games} games ==", *BENCHMARK_NOTE, ""]
    lines.append("  model      n   top-1 ours  Maia-2  Stockfish   top-3 ours  Maia-2")
    for row in rows:
        lines.append(
            f"  {row.name:<7} {row.ours.n:>4}   {_pct(row.ours.top1)} "
            f"{_pct(row.maia.top1)} {_pct(row.stockfish_top1)}   "
            f"{_pct(row.ours.top3)} {_pct(row.maia.top3)}"
        )
    return lines


def render(
    facts: Sequence[tuple[str, str]],
    classes: Sequence[ClassReport],
    benchmark: tuple[Sequence[BenchmarkRow], int] | None,
) -> str:
    lines = ["Chess Coach evaluation report", "Test split only, scored once.", ""]
    lines += [f"{key}: {value}" for key, value in facts] + [""]
    lines += ["Verdicts against Maia-2"]
    lines += [f"  {report.name}: {report.verdict}" for report in classes] + [""]
    lines += [*RULES, ""]
    for report in classes:
        lines += _class_lines(report) + [""]
    if benchmark is None:
        lines += ["Benchmark games: not scored (no benchmark file was given)"]
    else:
        lines += _benchmark_lines(*benchmark)
    return "\n".join(lines) + "\n"
