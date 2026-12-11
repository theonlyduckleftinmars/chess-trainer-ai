from pathlib import Path

from app.vocab import Site, TimeClass

HOST_PREFIX = "https://database.lichess.org/standard/"
DUMP_NAME = "lichess_db_standard_rated_2016-12.pgn.zst"
DUMP_SHA256 = "285d09bcb7f47af2d58594ecee7da8c18f9e800fd7df2e0158b4fb5429f9a904"
MAX_DUMP_BYTES = 3 * 1024**3
READ_SECONDS = 30.0
CHUNK_BYTES = 1024 * 1024
USER_AGENT = "player-card-reference/1.0"

SEED = 20261211
GROUP_EDGES = (1000, 1200, 1400, 1600, 1800, 2000, 2200, 2400)
TIME_CLASSES: tuple[TimeClass, ...] = ("bullet", "blitz", "rapid", "classical")
GAMES_PER_CELL = 400
MIN_HALF_MOVES = 20
TERMINATIONS = frozenset({"Normal", "Time forfeit"})
EXCLUDED_TITLES = frozenset({"BOT"})

WEIGHTS = {"inaccuracy": 1, "mistake": 2, "blunder": 3}
TACTICS = frozenset({"missed_mate", "missed_piece", "missed_pawn"})
DEFENCE = frozenset({"allowed_mate", "left_piece", "left_pawn"})
ROWS = ("tactics", "defence", "opening", "middlegame", "endgame")
RESAMPLES = 2000
CONFIDENCE = 0.90
TOLERANCE = 0.20

SITE: Site = "lichess"
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "player-card"
