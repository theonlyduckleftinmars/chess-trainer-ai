import json
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app import judging
from app.engine import EngineError, evaluate_game
from app.evals import Position
from app.weakness_tags import PHASES, GameTags, tag_game
from scripts.reference_config import DEFENCE, ROWS, SITE, TACTICS
from scripts.reference_sample import Sampled

Evaluate = Callable[[Sequence[str], bool], list[Position]]
SEVERITIES = ("inaccuracy", "mistake", "blunder")


def _side_rows(tags: GameTags) -> dict[str, list[int]]:
    """[moves, inaccuracies, mistakes, blunders] for each row of one player's game."""
    total = sum(tags.your_moves.values())
    rows = {row: [total, 0, 0, 0] for row in ROWS}
    for phase in PHASES:
        rows[phase][0] = tags.your_moves[phase]
    for flagged in tags.flagged:
        index = 1 + SEVERITIES.index(flagged.severity)
        rows[flagged.phase][index] += 1
        if flagged.type in TACTICS:
            rows["tactics"][index] += 1
        elif flagged.type in DEFENCE:
            rows["defence"][index] += 1
    return rows


def review(game: Sampled, evaluate: Evaluate | None = None) -> dict[str, Any]:
    """The game as the app reviews it, once for each player: the same engine search,
    `judge` at the cutoffs of the game's group, and the app's type and phase tags.
    """
    base: dict[str, Any] = {
        "key": game.key,
        "group": game.group,
        "time_class": game.time_class,
    }
    try:
        positions = (evaluate or evaluate_game)(game.moves, game.drawn)
    except EngineError as error:
        return {**base, "failed": error.code}
    totals: Counter[tuple[str, int]] = Counter()
    for color in ("white", "black"):
        row = SimpleNamespace(
            site=SITE,
            user_color=color,
            moves=" ".join(game.moves),
            evals=positions,
            human_moves=None,
        )
        for name, values in _side_rows(tag_game(row, game.group)).items():
            for index, value in enumerate(values):
                totals[(name, index)] += value
    rows = {name: [totals[(name, index)] for index in range(4)] for name in ROWS}
    return {**base, "rows": rows}


def cutoffs_of(group: int) -> judging.Cutoffs:
    return judging.cutoffs_for(SITE, group)


def load_results(path: Path) -> list[dict[str, Any]]:
    """Every finished game in the file. A last line cut off by a kill is dropped and
    cut from the file, so the next append starts on a fresh line.
    """
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    complete, _, torn = text.rpartition("\n")
    if torn:
        path.write_text(complete + "\n" if complete else "", encoding="utf-8")
    return [json.loads(line) for line in complete.splitlines() if line]


def append_result(path: Path, record: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, separators=(",", ":")) + "\n")


def pending(games: Iterable[Sampled], done: Iterable[dict[str, Any]]) -> list[Sampled]:
    finished = {record["key"] for record in done if "rows" in record}
    return [game for game in games if game.key not in finished]
