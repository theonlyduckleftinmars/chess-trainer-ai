import contextlib
import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from dataclasses import replace
from pathlib import Path
from typing import Any, NamedTuple

import chess
import chess.engine

from ml.evaluate import Options, Paths
from ml.export import export, write_onnx
from ml.export_record import FILE_NAMES
from ml.fixture import Inputs
from ml.onnx_runtime import open_model
from ml.stockfish import Player
from tests.eval_support import BACKEND, FIXTURE_PATH, REFERENCE, tiny_model
from tests.training_support import CODE, build_data

BENCHMARK = BACKEND / "tests" / "fixtures" / "benchmark_games.json"


class FirstLegal:
    """An engine that plays the first legal move and keeps what it was asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.games: list[object] = []

    def play(
        self, board: chess.Board, limit: chess.engine.Limit, *, game: object = None
    ) -> chess.engine.PlayResult:
        self.asked.append(board.fen())
        self.games.append(game)
        return chess.engine.PlayResult(next(iter(board.legal_moves)), None)


class Drops(FirstLegal):
    """An engine whose session ends after `after` positions."""

    def __init__(self, after: int) -> None:
        super().__init__()
        self.after = after

    def play(
        self, board: chess.Board, limit: chess.engine.Limit, *, game: object = None
    ) -> chess.engine.PlayResult:
        if len(self.asked) == self.after:
            raise OSError("the session ended")
        return super().play(board, limit, game=game)


def engine_of(engine: FirstLegal) -> Callable[[Path], AbstractContextManager[Player]]:
    @contextlib.contextmanager
    def started(path: Path) -> Iterator[Player]:
        yield engine

    return started


class World(NamedTuple):
    paths: Paths
    fixture: Path
    maia_dir: Path


def write_maia_stand_in(folder: Path, seed: int, fixture: Path) -> None:
    """Two files that are not Maia-2 but are read as if they were, and a fixture
    holding what they answer, as the official fixture holds Maia-2's answers.
    """
    model = tiny_model(seed)
    folder.mkdir(parents=True, exist_ok=True)
    positions = []
    inputs = Inputs(REFERENCE["positions"])
    tops: dict[str, list[list[tuple[str, float]]]] = {}
    for number, name in enumerate(FILE_NAMES):
        write_onnx(model, number, folder / FILE_NAMES[name])
        infer = open_model(folder / FILE_NAMES[name])
        tops[name] = inputs.tops(infer(inputs.boards, inputs.elo_self, inputs.elo_oppo))
    for n, position in enumerate(REFERENCE["positions"]):
        positions.append(
            {
                "fen": position["fen"],
                "self_bucket": position["self_bucket"],
                "oppo_bucket": position["oppo_bucket"],
                "top": {name: tops[name][n] for name in FILE_NAMES},
            }
        )
    fixture.write_text(json.dumps({"positions": positions}))


def make_world(root: Path) -> World:
    data_dir = build_data(root)
    ours_dir = root / "ours"
    from tests.eval_support import write_checkpoint

    export(
        write_checkpoint(root / "best.pt"),
        FIXTURE_PATH,
        ours_dir,
        root / "export-disk",
        CODE,
        log=lambda _: None,
    )
    maia_dir, fixture = root / "maia", root / "stand_in_fixture.json"
    write_maia_stand_in(maia_dir, 1, fixture)
    paths = Paths(
        data_dir,
        ours_dir,
        maia_dir,
        fixture,
        Path("stockfish"),
        BENCHMARK,
        root / "report",
        root / "report-disk",
    )
    return World(paths, fixture, maia_dir)


def options_with(engine: FirstLegal, **changes: Any) -> Options:
    return replace(Options(engine=engine_of(engine)), **changes)
