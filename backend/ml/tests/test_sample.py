import json
import re

from app.game_check import standard_game
from tests.pipeline_support import FIXTURES, sample_games

MAX_GAMES = 20
MAX_BYTES = 100 * 1024
KEPT_TAGS = {
    "Event",
    "Site",
    "White",
    "Black",
    "Result",
    "WhiteElo",
    "BlackElo",
    "TimeControl",
    "Termination",
}


def test_the_sample_stays_within_its_limits() -> None:
    path = FIXTURES / "sample_games.json"

    assert 0 < len(sample_games()) <= MAX_GAMES
    assert path.stat().st_size <= MAX_BYTES
    assert set(json.loads(path.read_text())) == {"games"}


def test_the_sample_carries_no_names_titles_dates_times_ids_or_links() -> None:
    for number, game in enumerate(sample_games(), 1):
        tags = dict(re.findall(r'^\[(\w+) "([^"]*)"\]$', game, re.M))

        assert set(tags) == KEPT_TAGS
        assert tags["White"] == tags["Black"] == "?"
        assert re.fullmatch(r"Rated (Blitz|Rapid|Bullet|Classical) game", tags["Event"])
        assert tags["Site"] == f"https://lichess.org/game/sample{number:02d}"
        assert game.count("http") == 1
        assert not re.search(r"\d{4}\.\d{2}\.\d{2}", game)


def test_every_sample_game_is_a_real_standard_game_with_a_clock_on_every_move() -> None:
    for game in sample_games():
        parsed = standard_game(game)

        assert parsed is not None
        assert game.count("[%clk") == len(list(parsed.mainline_moves()))


def test_the_notice_beside_the_sample_says_cc0_and_where_the_games_came_from() -> None:
    notice = (FIXTURES / "NOTICE.txt").read_text()

    assert "CC0 1.0" in notice
    assert "database.lichess.org" in notice
