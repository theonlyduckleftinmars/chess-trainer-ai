from shadow.export import Game, parse_game
from shadow.split import split_games
from tests.shadow_support import game_row


def games(count: int) -> tuple[Game, ...]:
    parsed = [parse_game(game_row(number, plies=20)) for number in range(count)]
    return tuple(g for g in parsed if g is not None)


def test_the_newest_fifth_is_held_out_then_a_tenth_of_the_rest_validates() -> None:
    parts = split_games(games(150))

    assert [len(p) for p in (parts.train, parts.inner, parts.held_out)] == [108, 12, 30]
    assert max(g.played_at for g in parts.train) < min(g.played_at for g in parts.inner)
    assert max(g.played_at for g in parts.inner) < min(
        g.played_at for g in parts.held_out
    )
    assert {g.key for g in parts.held_out} == {
        f"lichess:game-{n}" for n in range(120, 150)
    }


def test_the_order_of_the_export_does_not_matter() -> None:
    ordered = games(40)

    assert split_games(ordered[::-1]) == split_games(ordered)


def test_games_played_at_the_same_moment_are_ordered_by_their_key() -> None:
    same = tuple(
        Game(**{**g.__dict__, "played_at": games(1)[0].played_at}) for g in games(10)
    )

    assert split_games(same[::-1]) == split_games(same)
    assert [g.key for g in split_games(same).held_out] == [
        "lichess:game-8",
        "lichess:game-9",
    ]


def test_fractions_round_down_so_no_more_than_a_fifth_is_held_out() -> None:
    parts = split_games(games(9))

    assert [len(p) for p in (parts.train, parts.inner, parts.held_out)] == [8, 0, 1]
    assert len(split_games(()).held_out) == 0
