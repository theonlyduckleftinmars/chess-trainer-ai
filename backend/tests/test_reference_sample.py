import pytest

from app.vocab import TimeClass
from scripts import reference_sample as sampling
from scripts.reference_config import GROUP_EDGES, TIME_CLASSES
from tests.reference_games import LINE, pgn

ALL_GROUPS = frozenset(GROUP_EDGES[:-1])
ALL_CLASSES = frozenset(TIME_CLASSES)


def pick(
    games: list[str],
    per_cell: int = 10,
    groups: frozenset[int] = ALL_GROUPS,
    classes: frozenset[TimeClass] = ALL_CLASSES,
) -> list[sampling.Sampled]:
    return sampling.sample(iter(games), per_cell, groups, classes)


def test_groups_are_at_most_200_wide_and_never_straddle_a_cutoff_band() -> None:
    from app.judging import GOAL_BANDS

    widths = {b - a for a, b in zip(GROUP_EDGES, GROUP_EDGES[1:])}
    assert max(widths) <= 200
    assert set(GOAL_BANDS["lichess"]) <= set(GROUP_EDGES)


@pytest.mark.parametrize(
    ("rating", "group"),
    [(999, None), (1000, 1000), (1199, 1000), (1200, 1200), (2399, 2200), (2400, None)],
)
def test_group_edges(rating: int, group: int | None) -> None:
    assert sampling.group_of(rating) == group


def test_both_players_must_share_a_group() -> None:
    kept = pick([pgn("a", 1450, 1410), pgn("b", 1450, 1250), pgn("c", 1450, 1600)])
    assert [(g.group, g.time_class) for g in kept] == [(1400, "blitz")]


@pytest.mark.parametrize(
    "game",
    [
        pgn("a", white="?"),
        pgn("b", black=""),
        pgn("c", white=500),
        pgn("d", control="-"),
        pgn("e", control="15+0"),
        pgn("f", control="abc"),
        pgn("g", termination="Abandoned"),
        pgn("h", extra='[WhiteTitle "BOT"]\n'),
        pgn("i", extra='[BlackTitle "BOT"]\n'),
        pgn("j", moves=LINE[:10]),
        pgn("k", extra='[FEN "8/8/8/8/8/8/8/K6k w - - 0 1"]\n'),
        pgn("l", extra='[Variant "Chess960"]\n'),
        pgn("m", result="*"),
        pgn("n").replace("e4", "e5", 1),
    ],
)
def test_games_the_reference_does_not_use_are_left_out(game: str) -> None:
    assert pick([game, pgn("fine")]) == pick([pgn("fine")]) != []


def test_a_game_is_kept_with_its_moves_and_result() -> None:
    [game] = pick([pgn("a", result="1/2-1/2")])
    assert game.moves == tuple(LINE)
    assert game.drawn
    assert len(game.key) == 64
    assert "lichess" not in game.key


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        ("-", None),
        ("15+0", None),
        ("29+0", None),
        ("30+0", "bullet"),
        ("60+1", "bullet"),
        ("179+0", "bullet"),
        ("180+0", "blitz"),
        ("300+3", "blitz"),
        ("479+0", "blitz"),
        ("480+0", "rapid"),
        ("600+5", "rapid"),
        ("1499+0", "rapid"),
        ("1500+0", "classical"),
        ("1800+20", "classical"),
        ("5+x", None),
        (None, None),
    ],
)
def test_time_classes_follow_lichess_clock_rules(
    control: str | None, expected: str | None
) -> None:
    assert sampling.time_class_of(control) == expected


def test_the_time_class_comes_from_the_clock() -> None:
    kept = pick([pgn("a", control="600+0"), pgn("b", control="60+0")])
    assert sorted(g.time_class for g in kept) == ["bullet", "rapid"]


def test_the_sample_is_fixed_by_the_seed_not_by_file_order() -> None:
    games = [pgn(f"id{n}") for n in range(30)]
    first = pick(games, 5)
    assert len(first) == 5
    assert pick(list(reversed(games)), 5) == first
    assert sampling.sample(iter(games), 5, ALL_GROUPS, ALL_CLASSES, seed=1) != first


def test_a_smaller_sample_starts_a_larger_one_and_other_cells_do_not_matter() -> None:
    blitz = [pgn(f"b{n}") for n in range(30)]
    rapid = [pgn(f"r{n}", 1650, 1620, "600+0") for n in range(30)]
    small = pick(blitz, 4)
    large = pick(blitz, 8)
    assert set(small) <= set(large)
    alone = pick(blitz + rapid, 4, frozenset({1400}))
    assert alone == small


def test_an_invalid_game_does_not_take_a_slot() -> None:
    games = [pgn(f"id{n}") for n in range(20)]
    broken = [g.replace("e4", "e5", 1) for g in games[:10]]
    kept = pick(broken + games[10:], 5)
    assert len(kept) == 5
    assert all(k.key in {x.key for x in pick(games[10:], 5)} for k in kept)


def test_only_wanted_cells_are_kept() -> None:
    games = [pgn("a"), pgn("b", 1650, 1620), pgn("c", control="600+0")]
    kept = pick(games, groups=frozenset({1600}), classes=frozenset({"blitz"}))
    assert [(g.group, g.time_class) for g in kept] == [(1600, "blitz")]


def test_headers_stop_at_the_moves() -> None:
    found = sampling.headers(pgn("a"))
    assert found["WhiteElo"] == "1450"
    assert "1" not in found
    assert sampling.headers("no headers here") == {}
