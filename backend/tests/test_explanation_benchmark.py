import chess

from app.explain import explain
from app.explanation_check import Reason, check
from app.explanation_facts import ExplanationFacts, MistakeType, build_facts
from app.judging import HIGH, judge
from app.vocab import Color
from tests.benchmark import games

GAMES = games()
COLORS: list[Color] = ["white", "black"]
KINDS: tuple[tuple[str, MistakeType], ...] = (
    ("This move made your position worse.", "other"),
    ("You could have given checkmate.", "missed_mate"),
    ("You had a forced checkmate in ", "missed_mate"),
    ("This move is stalemate", "stalemate"),
    ("This move lets your opponent", "allowed_mate"),
    ("This move leaves your pawn", "left_pawn"),
    ("This move takes a pawn, but leaves your pawn", "left_pawn"),
    ("This move leaves your", "left_piece"),
    ("This move takes a", "left_piece"),
    ("You missed a chance to win a free pawn", "missed_pawn"),
    ("You could have taken back", "missed_piece"),
    ("You missed a chance to win a", "missed_piece"),
)


def kind_of(sentence: str) -> MistakeType:
    return next(kind for start, kind in KINDS if sentence.startswith(start))


def sheets() -> list[ExplanationFacts]:
    found = []
    for game in GAMES:
        for color in COLORS:
            for flag in judge(game.evals, game.moves, color, HIGH):
                board = chess.Board()
                for uci in game.moves[: flag.half_move - 1]:
                    board.push_uci(uci)
                played = chess.Move.from_uci(game.moves[flag.half_move - 1])
                before = game.evals[flag.half_move - 1]
                after = game.evals[flag.half_move]
                text = explain(board, played, before, after)
                found.append(
                    build_facts(
                        board, played, before, after, flag, kind_of(text), text, None
                    )
                )
    return found


SHEETS = sheets()


def test_the_sheets_are_the_flagged_moves_the_templates_were_read_on() -> None:
    assert len(SHEETS) == 284
    assert {facts.type for facts in SHEETS} == {kind for _, kind in KINDS}


def test_every_template_sentence_passes_the_check_against_its_own_fact_sheet() -> None:
    failed = [(facts.fact, check(facts.fact, facts)) for facts in SHEETS]

    assert [f for f in failed if f[1] is not None] == []


def test_the_same_sentences_with_one_false_claim_added_all_fail() -> None:
    for facts in SHEETS:
        assert check(f"{facts.fact} It was a fork.", facts) is Reason.WORD
        assert check(f"{facts.fact} Your chance is 101%.", facts) is Reason.NUMBER
        assert check(f"{facts.fact} Qa1 was best.", facts) is Reason.MOVE


def test_no_allowed_move_passes_with_a_check_mark_the_sheet_does_not_give_it() -> None:
    unmarked = marked = 0
    for facts in SHEETS:
        for move in facts.allowed_moves:
            bare = move.rstrip("+#")
            assert check(f"{bare} was the reply.", facts) is None, move
            assert check(f"{move} was the reply.", facts) is None, move
            if move == bare:
                unmarked += 1
                assert check(f"{bare}+ was the reply.", facts) is Reason.MOVE, move
            else:
                marked += 1

    assert unmarked > 500
    assert marked > 20


def test_a_material_claim_is_refused_on_the_sheets_with_no_capture_in_them() -> None:
    refused = passed = 0
    for facts in SHEETS:
        board = facts.board_facts
        holds = (
            board.took is not None
            or any("x" in move for move in facts.allowed_moves)
            or bool(board.your_loose or board.their_loose)
            or facts.type in ("left_piece", "left_pawn", "missed_piece", "missed_pawn")
        )
        result = check(f"{facts.fact} It loses material.", facts)
        if holds:
            passed += 1
            assert result is None, facts.fact
        else:
            refused += 1
            assert result is Reason.WORD, facts.fact

    assert refused > 0
    assert passed > 0


def test_a_draw_claim_is_refused_on_every_sheet_but_the_stalemate_one() -> None:
    results = {
        facts.type: check(f"{facts.fact} It was a draw.", facts)
        for facts in SHEETS
        if check(f"{facts.fact} It was a draw.", facts) is not Reason.WORD
    }

    assert results == {"stalemate": None}


def test_a_hanging_claim_needs_a_loose_piece_or_a_left_type_on_every_sheet() -> None:
    refused = passed = 0
    for facts in SHEETS:
        board = facts.board_facts
        backed = bool(board.your_loose or board.their_loose) or facts.type in (
            "left_piece",
            "left_pawn",
        )
        result = check(f"{facts.fact} It leaves a piece hanging.", facts)
        if backed:
            passed += 1
            assert result is None, facts.fact
        else:
            refused += 1
            assert result is Reason.WORD, facts.fact

    assert refused > 100
    assert passed > 0
