from dataclasses import dataclass

FIRST_HALF_MOVE = 11
MIN_CLOCK_SECONDS = 30
MIN_RATING = 600
MAX_RATING = 2600
INCREMENT_WEIGHT = 40
TIME_CLASSES = (("blitz", 180, 479), ("rapid", 480, 1499))
TERMINATIONS = frozenset({b"Normal", b"Time forfeit"})
BOT_TITLE = b"BOT"

SPLIT_MODULUS = 22
VALIDATION_REMAINDER = 0
TEST_REMAINDER = 1
SPLITS = ("train", "validation", "test")

HALF_MOVE_BANDS = (
    ("11-20", 11, 21),
    ("21-30", 21, 31),
    ("31-40", 31, 41),
    ("41-60", 41, 61),
    ("61+", 61, None),
)
CLOCK_BANDS = (
    ("30-59 s", 30, 60),
    ("60-119 s", 60, 120),
    ("120-299 s", 120, 300),
    ("300-599 s", 300, 600),
    ("600+ s", 600, None),
)


@dataclass(frozen=True)
class Plan:
    shard_games: int = 2_000_000
    chunk_games: int = 20_000
    chunk_cap: int = 210
    cell_target: int = 1_000_000
    train_chunk_cap: int = 1_050
    train_cell_target: int = 5_000_000

    def __post_init__(self) -> None:
        sizes = (
            self.shard_games,
            self.chunk_games,
            self.chunk_cap,
            self.cell_target,
            self.train_chunk_cap,
            self.train_cell_target,
        )
        if min(sizes) < 1 or self.shard_games % self.chunk_games:
            raise ValueError("A shard must hold a whole number of chunks")
        if (
            self.train_chunk_cap < self.chunk_cap
            or self.train_cell_target < self.cell_target
        ):
            raise ValueError(
                "The train rule must allow at least what the frozen rule does"
            )
