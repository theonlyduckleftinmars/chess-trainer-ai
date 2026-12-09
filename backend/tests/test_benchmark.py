from collections import Counter

import chess
import pytest

from app.engine import ENGINE_NAME, NODE_LIMIT
from app.explain import PAWN_DROP_LIMIT, explain
from app.judging import HIGH, LOW, MIDDLE, Cutoffs, chances, judge, white_score
from app.vocab import Color
from tests.benchmark import FIXTURE, BenchmarkGame, games, raw

GAMES = games()
COLORS: list[Color] = ["white", "black"]
TIERS = {"low": LOW, "middle": MIDDLE, "high": HIGH}
SENTENCES = (
    "This move made your position worse.",
    "You could have given checkmate.",
    "You had a forced checkmate in ",
    "This move is stalemate, so the game is a draw.",
    "This move lets your opponent give checkmate next move.",
    "This move lets your opponent force checkmate in ",
    "This move leaves your ",
    "This move takes a ",
    "You missed a chance to win a ",
)


def test_the_file_is_small_and_holds_no_names_dates_links_or_pgn() -> None:
    text = FIXTURE.read_text()

    assert FIXTURE.stat().st_size <= 200 * 1024
    assert len(GAMES) <= 20
    assert {key for game in raw()["games"] for key in game} == {
        "moves",
        "white_rating",
        "black_rating",
        "time_class",
        "result",
        "evals",
    }
    assert set(raw()) == {"engine", "node_limit", "games"}
    assert "http" not in text
    assert "lichess" not in text.lower()
    assert "[Event" not in text
    assert "1. e4" not in text


def test_the_saved_evaluations_say_which_engine_and_node_limit_made_them() -> None:
    assert raw()["engine"] == ENGINE_NAME
    assert raw()["node_limit"] == NODE_LIMIT


def test_the_games_cover_ratings_time_classes_results_and_how_games_end() -> None:
    ratings = [r for g in GAMES for r in (g.white_rating, g.black_rating)]

    assert len({g.time_class for g in GAMES}) == 4
    assert {g.result for g in GAMES} == {"1-0", "0-1", "1/2-1/2"}
    assert min(ratings) < 1300
    assert max(ratings) > 1900
    assert {g.evals[-1].end for g in GAMES} >= {"checkmate", "draw"}
    assert any(p.mate is not None for g in GAMES for p in g.evals)


@pytest.mark.parametrize("game", GAMES, ids=lambda g: f"{g.time_class}-{len(g.moves)}")
def test_every_game_is_legal_and_every_position_has_an_entry_of_the_right_kind(
    game: BenchmarkGame,
) -> None:
    board = chess.Board()
    for index, position in enumerate(game.evals):
        last = index == len(game.moves)
        assert (position.end is not None) == (last and board.is_game_over()), index
        if position.best is not None:
            assert board.is_legal(chess.Move.from_uci(position.best)), index
        if index < len(game.moves):
            board.push_uci(game.moves[index])

    assert len(game.evals) == len(game.moves) + 1


def flags_of(tier: Cutoffs) -> list[tuple[int, Color, int, str]]:
    return [
        (number, color, flag.half_move, flag.severity)
        for number, game in enumerate(GAMES)
        for color in COLORS
        for flag in judge(game.evals, game.moves, color, tier)
    ]


def test_judging_gives_the_same_flags_every_time() -> None:
    for tier in TIERS.values():
        assert flags_of(tier) == flags_of(tier)


def test_the_winning_chances_are_zero_to_a_hundred_for_every_position() -> None:
    for game in GAMES:
        for color in COLORS:
            found = chances(game.evals, color)
            assert len(found) == len(game.moves) + 1
            assert all(0 <= chance <= 100 for chance in found)


def test_only_the_moves_of_the_player_are_flagged() -> None:
    for _, color, half_move, _ in flags_of(HIGH):
        assert (half_move % 2 == 1) == (color == "white")


def test_a_lower_goal_flags_fewer_moves_and_never_one_a_higher_goal_does_not() -> None:
    flagged = {
        name: {(n, c, h) for n, c, h, _ in flags_of(tier)}
        for name, tier in TIERS.items()
    }

    assert flagged["low"] <= flagged["middle"] <= flagged["high"]
    assert len(flagged["low"]) < len(flagged["middle"]) < len(flagged["high"])


def test_no_flagged_move_is_the_engines_own_best_move() -> None:
    for tier in TIERS.values():
        for number, _, half_move, _ in flags_of(tier):
            game = GAMES[number]
            assert game.evals[half_move - 1].best != game.moves[half_move - 1]


def test_the_flags_on_these_games_are_the_ones_found_when_the_rules_were_set() -> None:
    totals = {
        name: dict(Counter(severity for *_, severity in flags_of(tier)))
        for name, tier in TIERS.items()
    }

    assert totals == {
        "low": {"blunder": 56, "mistake": 47},
        "middle": {"blunder": 75, "mistake": 80},
        "high": {"blunder": 103, "mistake": 52, "inaccuracy": 129},
    }


def explanations() -> list[tuple[int, Color, int, str]]:
    found = []
    for number, game in enumerate(GAMES):
        for color in COLORS:
            for flag in judge(game.evals, game.moves, color, HIGH):
                board = chess.Board()
                for uci in game.moves[: flag.half_move - 1]:
                    board.push_uci(uci)
                played = chess.Move.from_uci(game.moves[flag.half_move - 1])
                text = explain(
                    board,
                    played,
                    game.evals[flag.half_move - 1],
                    game.evals[flag.half_move],
                )
                found.append((number, color, flag.half_move, text))
    return found


def test_every_flagged_move_gets_a_known_sentence_that_names_a_legal_move_once() -> (
    None
):
    found = explanations()

    assert len(found) == 284
    for number, _, half_move, text in found:
        assert text.startswith(SENTENCES), text
        assert text.count("Better was ") == 1, text
        game = GAMES[number]
        board = chess.Board()
        for uci in game.moves[: half_move - 1]:
            board.push_uci(uci)
        better = (
            text.rsplit("Better was ", 1)[1].removesuffix(".").removesuffix(" for you")
        )
        assert board.parse_san(better).uci() == game.evals[half_move - 1].best, text


def test_a_reply_named_in_the_general_message_is_the_engines_best_move_after_it() -> (
    None
):
    named = 0
    for number, _, half_move, text in explanations():
        game = GAMES[number]
        after = game.evals[half_move]
        if "best reply is " not in text:
            assert not text.startswith(SENTENCES[0]) or after.best is None, text
            continue
        board = chess.Board()
        for uci in game.moves[:half_move]:
            board.push_uci(uci)
        reply = text.split("best reply is ", 1)[1].split(". ", 1)[0].removesuffix(".")
        assert board.parse_san(reply).uci() == after.best, text
        assert text.startswith(SENTENCES[0]), text
        named += 1

    assert named > 200


def test_a_pawn_is_named_only_where_the_engine_drop_is_under_two_pawns() -> None:
    named = 0
    for number, color, half_move, text in explanations():
        evals = GAMES[number].evals
        before, after = evals[half_move - 1], evals[half_move]
        white = color == "white"
        drop = white_score(before, white) - white_score(after, not white)
        if not white:
            drop = -drop
        pawn = text.startswith("This move leaves your pawn") or text.startswith(
            "You missed a chance to win a free pawn"
        )
        named += pawn
        assert not pawn or drop < PAWN_DROP_LIMIT, text

    assert named == 9


@pytest.mark.parametrize(
    ("number", "color", "half_move", "text"),
    [
        (
            1,
            "white",
            23,
            "This move leaves your bishop on a5 to be taken for free. Better was Bb2.",
        ),
        (
            1,
            "black",
            24,
            "You missed a chance to win a free bishop on a5. Better was Nxa5.",
        ),
        (
            5,
            "white",
            19,
            "This move made your position worse. Your opponent's best reply is Nxg4. "
            "Better was h3.",
        ),
        (
            9,
            "black",
            18,
            "This move made your position worse. Your opponent's best reply is Qxb7. "
            "Better was Nc6.",
        ),
        (
            16,
            "white",
            9,
            "This move leaves your pawn on e4 to be taken for free. Better was Bd3.",
        ),
        (
            3,
            "black",
            62,
            "You missed a chance to win a free pawn on b2. Better was Bxb2.",
        ),
        (
            12,
            "white",
            93,
            "This move is stalemate, so the game is a draw. Better was Kf6.",
        ),
        (
            1,
            "black",
            16,
            "You missed a chance to win a free bishop on h3. Better was Bxh3.",
        ),
        (
            1,
            "black",
            20,
            "This move takes a pawn, but leaves your bishop on c3 to be taken for "
            "free. Better was Bc5.",
        ),
        (
            1,
            "black",
            28,
            "This move takes a pawn, but leaves your queen on e3 to be taken for "
            "free. Better was Nd4+.",
        ),
        (
            10,
            "white",
            63,
            "This move leaves your bishop on a4 to be taken for free. Better was Bb3+.",
        ),
        (
            12,
            "white",
            29,
            "This move made your position worse. Your opponent's best reply is c3. "
            "Better was c3 for you.",
        ),
        (
            3,
            "white",
            25,
            "This move leaves your bishop on e6 to be taken by a pawn. Better was h4.",
        ),
        (
            7,
            "white",
            51,
            "This move leaves your rook on h1 to be taken for free. Better was Nd5.",
        ),
        (
            7,
            "white",
            63,
            "You had a forced checkmate in 6 moves. Better was Qf6+.",
        ),
        (
            14,
            "black",
            30,
            "This move leaves your queen on d8 to be taken by a knight. "
            "Better was dxc6.",
        ),
        (
            16,
            "white",
            63,
            "This move lets your opponent give checkmate next move. Better was Kg1.",
        ),
        (
            0,
            "black",
            6,
            "This move made your position worse. Your opponent's best reply is Bxc4. "
            "Better was e5.",
        ),
        (
            15,
            "black",
            12,
            "This move made your position worse. Your opponent's best reply is Bxc5. "
            "Better was d5.",
        ),
        (
            16,
            "black",
            44,
            "This move made your position worse. Your opponent's best reply is Rxb7. "
            "Better was f6.",
        ),
        (
            12,
            "white",
            61,
            "This move made your position worse. Your opponent's best reply is Nxf2+. "
            "Better was Kg1.",
        ),
        (
            2,
            "black",
            26,
            "This move made your position worse. Your opponent's best reply is g3. "
            "Better was bxc5.",
        ),
        (
            1,
            "white",
            15,
            "This move leaves your bishop on h3 to be taken for free. Better was Bxc8.",
        ),
    ],
)
def test_explanations_that_were_read_and_checked_by_hand_do_not_change(
    number: int, color: str, half_move: int, text: str
) -> None:
    assert (number, color, half_move, text) in explanations()
