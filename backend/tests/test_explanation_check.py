from dataclasses import replace
from typing import get_args

import pytest

from app.explain import MistakeType
from app.explanation_check import (
    CAPTURE_TYPES,
    MAX_CHARS,
    REFUSED_CHARACTERS,
    Reason,
    check,
)
from app.explanation_facts import BoardFacts, Loose
from tests.fake_provider import (
    GOOD_ANSWERS,
    bad_answers,
    capture_facts,
    italian_facts,
)

FACTS = italian_facts()
NO_CASTLING = replace(FACTS, goal_moves=FACTS.goal_moves[:1])
CAPTURES = capture_facts()
REPLY_TAKES = italian_facts(
    "other",
    "This move made your position worse. Your opponent's best reply is Nxe4. "
    "Better was d3.",
    "f6e4",
)


def passes(text: str) -> None:
    assert check(text, FACTS) is None, text


@pytest.mark.parametrize("text", GOOD_ANSWERS)
def test_answers_that_say_only_what_the_facts_say_pass(text: str) -> None:
    passes(text)


def test_every_bad_answer_of_the_fake_fails_on_the_rule_it_was_written_for() -> None:
    for name, (text, reason) in bad_answers(FACTS).items():
        assert check(text, FACTS) is reason, name


def test_the_echo_of_the_prompt_is_refused_by_a_character_rule_not_by_its_size() -> (
    None
):
    echo = bad_answers(FACTS)["echo"].text

    assert 0 < len(echo) <= MAX_CHARS
    assert "\n" not in echo
    assert "_" in echo
    assert check(echo, FACTS) is Reason.CHARACTERS


def test_a_text_of_exactly_the_most_characters_passes_and_one_more_does_not() -> None:
    longest = "d3 " * 133 + "d"

    assert len(longest) == MAX_CHARS
    passes(longest)
    assert check(longest + "d", FACTS) is Reason.SIZE


@pytest.mark.parametrize("text", ["", " ", "   "])
def test_nothing_is_refused_as_size(text: str) -> None:
    assert check(text, FACTS) is Reason.SIZE


def test_four_sentences_pass_and_five_do_not() -> None:
    four = "Ng5 was bad. d3 was better. d5 was bad. O-O was fine."

    passes(four)
    assert check(four + " Ng5 again.", FACTS) is Reason.SENTENCES


def test_a_second_paragraph_or_a_new_line_is_refused() -> None:
    assert check("Ng5 was bad.\nd3 was better.", FACTS) is Reason.PARAGRAPH
    assert check("Ng5 was bad.\r\n\r\nd3 was better.", FACTS) is Reason.PARAGRAPH


@pytest.mark.parametrize("char", sorted(REFUSED_CHARACTERS))
def test_every_refused_character_fails_where_a_plain_one_would_not(char: str) -> None:
    assert check(f"d3 {char} d5", FACTS) is Reason.CHARACTERS
    passes("d3 - d5")


@pytest.mark.parametrize(
    "text", ["♘g5 was bad.", "Ng5 — bad.", "Bеtter was d3.", "d3\tbetter"]
)
def test_only_the_ascii_printable_characters_are_allowed(text: str) -> None:
    assert check(text, FACTS) is Reason.CHARACTERS


@pytest.mark.parametrize(
    "text", ["see http", "WWW.example", "go to www.x", "mail me@x", "HTTPS"]
)
def test_links_and_addresses_are_refused(text: str) -> None:
    assert check(text, FACTS) is Reason.LINK


def test_a_hash_or_equals_sign_is_allowed_only_inside_an_allowed_move() -> None:
    mate = replace(FACTS, best="Ra8#", type="missed_mate")
    promotion = replace(FACTS, best="a8=Q")

    assert check("Ra8# was checkmate.", mate) is None
    assert check("Ra8 was checkmate.", mate) is None
    assert check("Ng5# was checkmate.", mate) is Reason.CHARACTERS
    assert check("Promoting with a8=Q was better.", promotion) is None
    assert check("Promoting with a8=R was better.", promotion) is Reason.CHARACTERS
    assert check("# Ng5 was bad.", FACTS) is Reason.CHARACTERS


@pytest.mark.parametrize(
    "text",
    [
        "Ng5 was bad.",
        "Ng5! was bad.",
        "Ng5?! was bad.",
        "d3 and d5 were the moves.",
        "O-O was common.",
        "(Ng5) was bad.",
        "Ng5, d3, d5 and O-O.",
    ],
)
def test_an_allowed_move_passes_with_or_without_its_marks(text: str) -> None:
    passes(text)


@pytest.mark.parametrize(
    "text",
    [
        "d5+ was the reply.",
        "Ng5+ was bad.",
        "d3++ was better.",
        "O-O+ was common.",
        "Ng5+! was bad.",
        "(d5+) was the reply.",
    ],
)
def test_a_check_mark_written_on_a_move_that_has_none_in_the_sheet_is_refused(
    text: str,
) -> None:
    assert check(text, FACTS) is Reason.MOVE, text


def test_a_check_mark_is_allowed_only_where_the_sheet_has_it_and_may_be_left_off() -> (
    None
):
    check_move = replace(FACTS, best="Bxf7+")
    mate_move = replace(FACTS, best="Ra8#")

    assert check("Bxf7+ was possible.", check_move) is None
    assert check("Bxf7 was possible.", check_move) is None
    assert check("Bxf7+! was possible.", check_move) is None
    assert check("Bxf7# was possible.", check_move) is Reason.CHARACTERS
    assert check("Ra8# was possible.", mate_move) is None
    assert check("Ra8 was possible.", mate_move) is None
    assert check("Ra8+ was possible.", mate_move) is Reason.MOVE
    assert check("Ng5+ was bad.", check_move) is Reason.MOVE
    assert check("Look at g5+.", FACTS) is Reason.MOVE


@pytest.mark.parametrize(
    "text",
    [
        "Nf3 was better.",
        "Ng4 was bad.",
        "nf3 was better.",
        "NG5 was bad.",
        "ng5 was bad.",
        "Nxg5 was bad.",
        "N5g5 was bad.",
        "Ngf3 was better.",
        "dxe4 was bad.",
        "exd5 was bad.",
        "d4 was better.",
        "O-O-O was better.",
        "o-o was common.",
        "0-0 was common.",
        "0-0-0 was common.",
        "g1f3 was bad.",
        "G1F3 was bad.",
        "e7e8q was bad.",
        "Ng1-f3 was bad.",
        "Ng1f3 was bad.",
        "e2-e4 was bad.",
        "e2e4 was bad.",
        "ab3 was bad.",
        "D3 was better.",
        "E4 was better.",
        "d3-d5 was bad.",
    ],
)
def test_a_move_that_is_not_allowed_is_refused_in_any_form_or_case(text: str) -> None:
    assert check(text, FACTS) in (Reason.MOVE, Reason.SQUARE), text


@pytest.mark.parametrize(
    "text", ["Better was d3.", "Look at g5 and f3.", "The d2 pawn."]
)
def test_a_square_the_sheet_names_is_allowed(text: str) -> None:
    passes(text)


@pytest.mark.parametrize("text", ["The pawn on e4 is loose.", "Look at h4.", "a1"])
def test_a_square_the_sheet_does_not_name_is_refused(text: str) -> None:
    assert check(text, FACTS) is Reason.SQUARE


@pytest.mark.parametrize(
    "text",
    [
        "A knight takes g5.",
        "The knight captures f3.",
        "Knight to g5 was bad.",
        "The knight moves to g5.",
        "The knight goes g5.",
        "The pawn takes the knight.",
        "The knights takes your pawn.",
        "You moved your knight to g5.",
        "It moved to d5.",
        "It went to d3.",
        "A move to d5 was needed.",
        "Your knight moved to d5.",
        "Your knight went to d5.",
        "Your knight jumped to d3.",
        "Your knight could move to d5.",
        "Your knight took the pawn on d7.",
        "Your knight captured the pawn on d7.",
        "Your knight took on d5.",
        "The pawn takes his knight.",
    ],
)
def test_a_move_written_in_words_is_refused(text: str) -> None:
    assert check(text, FACTS) is Reason.MOVE


SUBJECTS = [
    "Your knight",
    "The knight",
    "Their pawn",
    "Your opponent's pawn",
    "The black pawn",
    "The white knights",
    "The knight on f3",
    "The pawn at d7",
]
VERBS = [
    "takes",
    "took",
    "taking",
    "captures",
    "captured",
    "recaptures",
    "moves to",
    "moved to",
    "moving to",
    "goes to",
    "went to",
    "gone to",
    "jumps to",
    "jumped to",
    "slid to",
    "advanced to",
    "retreated to",
    "can take",
    "could capture",
    "would move to",
    "should have gone to",
    "might have taken",
    "has just moved to",
    "will not go to",
    "could not recapture",
    "took on",
    "can take on",
    "came to",
    "come to",
    "comes to",
    "coming to",
    "could come to",
    "reached",
    "reaches",
    "reaching",
    "has reached",
    "can reach",
    "pushed to",
    "pushes to",
    "pushing to",
    "had pushed to",
    "arrived on",
    "arrives at",
    "retook",
    "retakes",
    "retaking",
]
TARGETS = [
    "d5",
    "g5",
    "square d3",
    "the pawn",
    "his knight",
    "her pawn",
    "your pawn",
    "their bishop",
    "the opponent's knight",
    "your opponent's pawn",
    "the white pawn",
    "an enemy knight",
    "the opposing pawn",
]


@pytest.mark.parametrize("verb", VERBS)
def test_a_move_in_words_is_refused_in_every_tense_with_any_subject_and_target(
    verb: str,
) -> None:
    for subject in SUBJECTS:
        for target in TARGETS:
            text = f"{subject} {verb} {target}."
            assert check(text, FACTS) is Reason.MOVE, text


@pytest.mark.parametrize(
    "text",
    [
        "Your knight to be placed on g5 would hurt.",
        "Your knight stays put.",
        "The knight was a good piece to keep.",
        "Your knight and your pawn were fine.",
        "Black moved on.",
        "d5 was a quick reply to d3.",
        "Your chance came to 31%.",
        "Your knight came from f3.",
        "Your knight reached its best square.",
        "The pawn push was needed.",
        "Your knight arrived late.",
    ],
)
def test_a_sentence_that_only_sounds_like_a_move_is_not_refused(text: str) -> None:
    passes(text)


@pytest.mark.parametrize(
    "text",
    [
        "Your knight on g5 was active.",
        "Your knight on f3 was fine.",
        "White's knight on g5 was active.",
        "The knight on g5 was active.",
        "Your knight was active.",
        "Their pawn on d7 stays.",
        "Your opponent's pawn on d7 stays.",
        "Black's pawn on d7 stays.",
        "Your king on e1 is safe.",
        "Your pawn on d2 stays.",
        "Your pawns are fine.",
        "Your knight is on g5.",
        "Your knight is now on g5.",
        "Your knight sat on f3.",
        "Your knight stands on g5.",
        "Your knight at g5 is active.",
        "The g5 knight is active.",
        "Your d2 pawn stays.",
        "The black pawn on d7 stays.",
        "The enemy pawn on d7 stays.",
        "Your opponent's d7 pawn stays.",
        "The white knight on g5 is active.",
        "The white knight is active.",
        "The opposing pawn on d7 stays.",
    ],
)
def test_a_piece_that_the_facts_name_and_that_is_where_it_says_passes(
    text: str,
) -> None:
    passes(text)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Ng5 loses your queen.", Reason.PIECE),
        ("Your rook is active.", Reason.PIECE),
        ("A bishop was active.", Reason.PIECE),
        ("Your bishop on g5 was active.", Reason.PIECE),
        ("Your knight on d3 was active.", Reason.PIECE_SQUARE),
        ("Your knight on d5 was active.", Reason.PIECE_SQUARE),
        ("Your pawn on g5 was active.", Reason.PIECE_SQUARE),
        ("Their knight on g5 was active.", Reason.OWNER),
        ("Your opponent's knight on f3 was active.", Reason.OWNER),
        ("Black's knight on g5 was active.", Reason.OWNER),
        ("White's pawn on d7 stays.", Reason.OWNER),
        ("Your pawn on d7 stays.", Reason.OWNER),
        ("Their king was active.", Reason.OWNER),
        ("Your knight is on d5.", Reason.PIECE_SQUARE),
        ("Your knight is now on d3.", Reason.PIECE_SQUARE),
        ("Your knight sits on d5.", Reason.PIECE_SQUARE),
        ("Your knight at d3 is loose.", Reason.PIECE_SQUARE),
        ("Your knight was standing on d3.", Reason.PIECE_SQUARE),
        ("The d3 knight is loose.", Reason.PIECE_SQUARE),
        ("Your d5 knight is active.", Reason.PIECE_SQUARE),
        ("Their pawn is on d2.", Reason.OWNER),
        ("Your king is on g1.", Reason.PIECE_SQUARE),
        ("The black knight on g5 was loose.", Reason.OWNER),
        ("The white pawn on d7 stays.", Reason.OWNER),
        ("The enemy knight on g5 is loose.", Reason.OWNER),
        ("The opposing knight on g5 is active.", Reason.OWNER),
        ("Your opponent knight on g5 is active.", Reason.OWNER),
        ("The black knight is active.", Reason.OWNER),
        ("Their d2 pawn is active.", Reason.OWNER),
        ("The black g5 knight is active.", Reason.OWNER),
    ],
)
def test_a_piece_that_is_not_named_not_there_or_not_whose_it_says_is_refused(
    text: str, reason: Reason
) -> None:
    assert check(text, FACTS) is reason, text


@pytest.mark.parametrize(
    "text",
    [
        "Your knight came to d5.",
        "Your knight reached d5.",
        "The pawn pushed to d5.",
        "It came to d5.",
        "Your knight has come to g5.",
    ],
)
def test_other_motion_verbs_are_refused_as_a_move_in_words(text: str) -> None:
    assert check(text, FACTS) is Reason.MOVE, text


@pytest.mark.parametrize(
    "text",
    [
        "Your knight was moved to d5.",
        "Your knight is going to d5.",
        "The knight has been moved to g5.",
        "The knight on f3 was moved to g5.",
    ],
)
def test_a_move_in_words_is_refused_in_the_passive_too(text: str) -> None:
    assert check(text, FACTS) is Reason.MOVE, text


@pytest.mark.parametrize(
    "text",
    [
        "Your chance fell from 62% to 31%.",
        "Your chance fell from 62 to 31.",
        "41% of players chose d3.",
        "O-O is played 22% of the time.",
    ],
)
def test_numbers_that_are_in_the_facts_pass(text: str) -> None:
    passes(text)


@pytest.mark.parametrize(
    "text",
    [
        "Your chance fell to 40%.",
        "This lets Black mate in 2.",
        "You lost 3 points.",
        "Your chance fell by 31 points to 0.",
        "It was 100% bad.",
        "2% of players chose d3.",
        "Played in 7 moves.",
        "A 6% chance.",
    ],
)
def test_a_number_that_is_not_in_the_facts_is_refused(text: str) -> None:
    assert check(text, FACTS) is Reason.NUMBER


def test_a_number_without_a_percent_sign_may_be_a_number_from_the_template() -> None:
    mate = italian_facts("missed_mate", "You had a forced checkmate in 3 moves.")

    assert check("It was checkmate in 3 moves.", mate) is None
    assert check("It was checkmate in 3%.", mate) is Reason.NUMBER
    assert check("It was checkmate in 4 moves.", mate) is Reason.NUMBER


@pytest.mark.parametrize(
    "word",
    [
        "two",
        "Three",
        "TEN",
        "twelve",
        "twenty",
        "fifty",
        "hundred",
        "half",
        "halved",
        "halves",
        "double",
        "doubled",
        "twice",
        "triple",
        "tripled",
        "thrice",
        "third",
        "quarter",
        "dozen",
        "zero",
    ],
)
def test_the_number_words_two_to_twenty_and_the_larger_ones_are_refused(
    word: str,
) -> None:
    assert check(f"d5 came {word} moves later.", FACTS) is Reason.NUMBER


@pytest.mark.parametrize("text", ["One move later.", "It twisted.", "A tenth try."])
def test_other_words_that_are_not_number_words_pass(text: str) -> None:
    passes(text)


TACTIC_FORMS = (
    "fork forks forked forking pin pins pinned pinning skewer skewers skewered "
    "skewering discovery discoveries discovered discovers discovering sacrifice "
    "sacrifices sacrificed sacrificing sac sacs trap traps trapped trapping "
    "deflect deflects deflected deflecting deflection deflections decoy decoys "
    "decoyed overload overloads overloaded overloading overworked interfere "
    "interferes interfered interfering interference battery batteries windmill "
    "windmills smother smothered smothering desperado desperados zwischenzug "
    "zugzwang xray Xray"
).split()


@pytest.mark.parametrize("word", TACTIC_FORMS)
def test_every_form_of_a_tactic_word_no_fact_backs_is_refused(word: str) -> None:
    assert check(f"d5 was a {word}.", FACTS) is Reason.WORD
    assert check(f"d5 was {word.upper()}.", FACTS) is Reason.WORD


@pytest.mark.parametrize("phrase", ["en passant", "x-ray", "X-ray", "back rank"])
def test_a_tactic_phrase_no_fact_backs_is_refused(phrase: str) -> None:
    assert check(f"d5 was an {phrase} idea.", FACTS) is Reason.WORD


@pytest.mark.parametrize(
    "text", ["This was spinning.", "A pinch of luck.", "Prefork.", "A feedback rank."]
)
def test_a_word_that_only_contains_a_tactic_word_passes(text: str) -> None:
    passes(text)


def test_check_and_mate_words_need_a_check_or_a_mate_in_the_facts() -> None:
    plain = FACTS
    gives_check = replace(FACTS, best="Bxf7+")
    mate_move = replace(FACTS, best="Ra8#")
    mate_type = replace(FACTS, type="allowed_mate")

    for word in ("check", "Checks", "checked"):
        assert check(f"d5 {word} you.", plain) is Reason.WORD
        assert check(f"d5 {word} you.", gives_check) is None
        assert check(f"d5 {word} you.", mate_move) is None
    for word in ("checkmate", "mate", "mated"):
        assert check(f"d5 was {word}.", plain) is Reason.WORD
        assert check(f"d5 was {word}.", gives_check) is Reason.WORD
        assert check(f"d5 was {word}.", mate_move) is None
        assert check(f"d5 was {word}.", mate_type) is None


def test_stalemate_castling_and_promotion_need_their_own_fact() -> None:
    stalemate = replace(FACTS, type="stalemate")
    promotion = replace(FACTS, best="a8=Q")

    assert check("d5 was stalemate.", FACTS) is Reason.WORD
    assert check("d5 was stalemate.", stalemate) is None
    assert check("Castling was common.", NO_CASTLING) is Reason.WORD
    assert check("Castling was common.", FACTS) is None
    assert check("He castled.", NO_CASTLING) is Reason.WORD
    assert check("A promotion was better.", FACTS) is Reason.WORD
    assert check("A promotion was better.", promotion) is None
    assert check("Promoting was better.", FACTS) is Reason.WORD


def test_stalemate_is_not_read_as_mate() -> None:
    stalemate = replace(FACTS, type="stalemate")

    assert check("d5 was stalemate.", stalemate) is None
    assert check("d5 was mate.", stalemate) is Reason.WORD


def test_only_the_severity_in_the_facts_may_be_named() -> None:
    blunder = replace(FACTS, severity="blunder")
    inaccuracy = replace(FACTS, severity="inaccuracy")

    assert check("It was a mistake.", FACTS) is None
    assert check("These mistakes cost you.", FACTS) is None
    assert check("It was a blunder.", FACTS) is Reason.WORD
    assert check("It was an inaccuracy.", FACTS) is Reason.WORD
    assert check("It was a blunder.", blunder) is None
    assert check("It was a mistake.", blunder) is Reason.WORD
    assert check("It was an inaccuracy.", inaccuracy) is None
    assert check("It was a mistake.", inaccuracy) is Reason.WORD


def test_the_rules_run_in_a_fixed_order_so_the_reason_is_the_first_that_fails() -> None:
    assert check("<b>Qa5</b> forks two pieces on h4.", FACTS) is Reason.CHARACTERS
    assert check("Qa5 forks two pieces on h4.", FACTS) is Reason.MOVE
    assert check("Ng5 forks two pieces on h4.", FACTS) is Reason.SQUARE


NO_CAPTURE_CLAIMS = [
    "Black takes your knight on g5.",
    "Your opponent can capture your knight on g5.",
    "Taking on g5 was bad.",
    "d5 wins your knight.",
    "Ng5 loses a piece.",
    "Ng5 loses material.",
    "d5 wins the exchange.",
    "Ng5 wins a free pawn.",
    "Your knight could be taken.",
    "It takes time to see d5.",
    "Black took the pawn.",
    "It recaptures on d5.",
    "Ng5 lost the exchange.",
    "d5 is winning material.",
    "Ng5 drops a piece.",
    "Ng5 dropped your knight.",
    "Ng5 costs you a pawn.",
    "Ng5 cost White a piece.",
    "After d5 you are down a pawn.",
    "d5 leaves your opponent up a piece.",
    "You are down material.",
    "Ng5 loses a full piece.",
    "Ng5 loses an entire pawn.",
    "Ng5 gives away a pawn.",
    "Ng5 gave up the exchange.",
    "d5 retakes the pawn.",
    "Black retakes.",
    "d5 retook the pawn.",
]


@pytest.mark.parametrize("text", NO_CAPTURE_CLAIMS)
def test_a_capture_or_material_claim_is_refused_when_the_sheet_holds_no_capture(
    text: str,
) -> None:
    assert check(text, FACTS) is Reason.WORD, text


@pytest.mark.parametrize(
    "text",
    [
        "Your chance of winning fell to 31%.",
        "That was a winning chance.",
        "You could lose the game.",
        "A mistake is easy to make.",
        "Ng5 lost ground.",
        "Your chance drops to 31%.",
        "A drop in your chance to 31%.",
        "Ng5 costs you the game.",
        "Your chance is down to 31%.",
        "Your chance is up to 62%.",
        "Ng5 gives you less time.",
        "Ng5 loses its way.",
    ],
)
def test_a_word_that_only_looks_like_a_capture_word_is_not_refused(text: str) -> None:
    passes(text)


def test_a_capture_claim_is_backed_by_any_one_capture_in_the_sheet() -> None:
    backed = {
        "took": replace(FACTS, board_facts=BoardFacts("pawn", (), ())),
        "an x move": replace(FACTS, reply="Bxf3"),
        "your loose": replace(
            FACTS, board_facts=BoardFacts(None, (Loose("knight", "g5"),), ())
        ),
        "their loose": replace(
            FACTS, board_facts=BoardFacts(None, (), (Loose("pawn", "d7"),))
        ),
        "left piece": replace(FACTS, type="left_piece"),
        "left pawn": replace(FACTS, type="left_pawn"),
        "missed piece": replace(FACTS, type="missed_piece"),
        "missed pawn": replace(FACTS, type="missed_pawn"),
    }
    unbacked = {
        "other": replace(FACTS, type="other"),
        "mate": replace(FACTS, type="missed_mate"),
        "stalemate": replace(FACTS, type="stalemate"),
    }

    wordings = [
        "It loses material.",
        "Black takes a pawn.",
        "It drops a piece.",
        "It costs you a pawn.",
        "You are down a pawn.",
        "It loses a full piece.",
        "Black retakes.",
    ]
    for name, facts in backed.items():
        for text in wordings:
            assert check(text, facts) is None, (name, text)
    for name, facts in unbacked.items():
        for text in wordings:
            assert check(text, facts) is Reason.WORD, (name, text)


@pytest.mark.parametrize(
    "text",
    [
        "Black takes on d5.",
        "Your opponent can capture on f7.",
        "Nxd5 takes a pawn.",
        "It loses material.",
        "d5 wins the exchange.",
        "A pawn on f7 would be taken.",
        "Taking on c4 was possible. Na5 was better.",
        "Your pawn on f7 is taken for free.",
        "d5 retakes the pawn.",
        "Your knight drops a piece on f7.",
    ],
)
def test_a_capture_on_a_square_a_capture_in_the_sheet_lands_on_passes(
    text: str,
) -> None:
    assert check(text, CAPTURES) is None, text


@pytest.mark.parametrize(
    "text",
    [
        "Black takes on g5.",
        "Your opponent can capture on a5.",
        "It loses material on c6.",
        "Na5 was better. Black takes on f6.",
    ],
)
def test_a_capture_on_a_square_no_capture_in_the_sheet_lands_on_is_refused(
    text: str,
) -> None:
    assert check(text, CAPTURES) is Reason.SQUARE, text


def test_a_square_in_the_fact_is_a_landing_square_on_the_four_capture_types_only() -> (
    None
):
    on_e4 = "After Ng5 your opponent takes on e4."
    on_d3 = "After Ng5 your opponent takes on d3."

    assert check(on_e4, REPLY_TAKES) is None
    assert check(on_d3, REPLY_TAKES) is Reason.SQUARE
    for kind in get_args(MistakeType):
        result = check(on_d3, replace(REPLY_TAKES, type=kind))
        assert result is (None if kind in CAPTURE_TYPES else Reason.SQUARE), kind
        assert check(on_e4, replace(REPLY_TAKES, type=kind)) is None, kind


def test_a_square_in_a_sentence_with_no_capture_word_is_not_held_to_one() -> None:
    assert check("Na5 was better. Black takes on d5.", CAPTURES) is None
    assert (
        check("Black takes on d5. Na5 was better, and g5 is empty.", CAPTURES) is None
    )


LOOSE_FORMS = [
    "hanging",
    "hangs",
    "hang",
    "hung",
    "undefended",
    "unprotected",
    "unguarded",
    "loose",
    "en prise",
]


@pytest.mark.parametrize("word", LOOSE_FORMS)
def test_a_hanging_or_loose_claim_needs_a_loose_piece_or_a_left_type(word: str) -> None:
    text = f"It leaves a piece {word}."
    your_loose = replace(
        FACTS, board_facts=BoardFacts(None, (Loose("knight", "g5"),), ())
    )
    their_loose = replace(
        FACTS, board_facts=BoardFacts(None, (), (Loose("pawn", "d7"),))
    )

    assert check(text, FACTS) is Reason.WORD
    assert check(text, replace(FACTS, type="missed_piece")) is Reason.WORD
    assert check(text, replace(FACTS, type="other")) is Reason.WORD
    assert check(text, your_loose) is None
    assert check(text, their_loose) is None
    assert check(text, replace(FACTS, type="left_piece")) is None
    assert check(text, replace(FACTS, type="left_pawn")) is None


@pytest.mark.parametrize(
    "word",
    ["draw", "Draws", "drew", "drawn", "drawing", "tie", "ties", "tied", "tying"],
)
def test_a_draw_claim_needs_the_stalemate_type(word: str) -> None:
    text = f"It was {word}."

    assert check(text, FACTS) is Reason.WORD
    assert check(text, replace(FACTS, type="allowed_mate")) is Reason.WORD
    assert check(text, replace(FACTS, type="stalemate")) is None


def test_a_tie_in_a_sentence_is_refused_unless_the_sheet_is_stalemate() -> None:
    assert check("It ends in a tie.", FACTS) is Reason.WORD
    assert check("It ends in a tie.", replace(FACTS, type="stalemate")) is None


ATTACK_FORMS = (
    "attack attacks attacked attacking defend defends defended defending protect "
    "protects protected protecting guard guards guarded guarding threaten threatens "
    "threatened threatening"
).split()


@pytest.mark.parametrize("word", ATTACK_FORMS)
def test_an_attack_or_defence_word_needs_a_loose_piece_or_a_left_type(
    word: str,
) -> None:
    text = f"d5 {word} your knight on g5."
    your_loose = replace(
        FACTS, board_facts=BoardFacts(None, (Loose("knight", "g5"),), ())
    )
    their_loose = replace(
        FACTS, board_facts=BoardFacts(None, (), (Loose("pawn", "d7"),))
    )

    assert check(text, FACTS) is Reason.WORD
    assert check(text, replace(FACTS, type="missed_piece")) is Reason.WORD
    assert check(text, replace(FACTS, type="other")) is Reason.WORD
    assert check(text, your_loose) is None
    assert check(text, their_loose) is None
    assert check(text, replace(FACTS, type="left_piece")) is None
    assert check(text, replace(FACTS, type="left_pawn")) is None


@pytest.mark.parametrize(
    "text", ["d5 attacks your knight on g5.", "Your knight is not defended."]
)
def test_the_attack_wordings_are_refused_on_a_sheet_with_no_loose_piece(
    text: str,
) -> None:
    assert check(text, FACTS) is Reason.WORD


@pytest.mark.parametrize(
    "text", ["An attacker came late.", "A guardian angel.", "Your defence was fine."]
)
def test_a_word_that_only_contains_an_attack_word_passes(text: str) -> None:
    passes(text)


@pytest.mark.parametrize(
    "text", ["It was a withdrawal.", "A hungry reply.", "Handle it."]
)
def test_a_word_that_only_contains_a_claim_word_passes(text: str) -> None:
    passes(text)
