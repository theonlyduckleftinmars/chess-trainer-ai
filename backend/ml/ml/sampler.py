from collections import Counter
from collections.abc import Mapping, Sequence

from ml.positions import Position
from ml.settings import Plan


class Sampler:
    """Maia-2's balance: inside every chunk of games read, a cell takes game-sides in
    order until it holds `chunk_cap` positions, and a cell never passes `cell_target`
    in all. No randomness, so the same stream always gives the same rows.
    """

    def __init__(self, plan: Plan, totals: Mapping[str, int]) -> None:
        self._plan = plan
        self._totals = Counter(totals)
        self._chunk: Counter[str] = Counter()

    def new_chunk(self) -> None:
        self._chunk = Counter()

    def room(self, cell: str) -> int:
        return max(
            0,
            min(
                self._plan.chunk_cap - self._chunk[cell],
                self._plan.cell_target - self._totals[cell],
            ),
        )

    def take(self, cell: str, positions: Sequence[Position]) -> Sequence[Position]:
        taken = positions[: self.room(cell)]
        self._chunk[cell] += len(taken)
        self._totals[cell] += len(taken)
        return taken
