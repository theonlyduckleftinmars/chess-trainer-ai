from typing import NamedTuple, cast

import chess

from app.evals import Position
from app.explain import MistakeType
from app.explainer import Reply, Verdict
from app.explanation_check import Reason
from app.explanation_facts import ExplanationFacts, build_facts
from app.explanation_prompt import Prompt, render
from app.human_view import HumanMove
from app.judging import Flag

ITALIAN_FACT = (
    "This move made your position worse. Your opponent's best reply is d5. "
    "Better was d3."
)

GOOD_ANSWERS = (
    "Ng5 let your opponent play d5, and your chance of winning fell from 62% to "
    "31%. Better was d3.",
    "Your knight on f3 was already placed well. d3 was the move 41% of players at "
    "your goal chose.",
    "Castling with O-O was a common choice at your goal, played 22% of the time.",
)


def italian_facts(
    kind: MistakeType = "other", fact: str = ITALIAN_FACT, reply: str = "d7d5"
) -> ExplanationFacts:
    """After 1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6, White plays 4. Ng5 where d3 was better,
    and `reply` (UCI) is Black's best answer.
    """
    board = chess.Board()
    for san in "e4 e5 Nf3 Nc6 Bc4 Nf6".split():
        board.push_san(san)
    return build_facts(
        board,
        board.parse_san("Ng5"),
        Position(cp=40, best="d2d3"),
        Position(cp=-60, best=reply),
        Flag(7, "mistake", 61.8, 31.2),
        kind,
        fact,
        [
            HumanMove(san="d3", uci="d2d3", pct=41),
            HumanMove(san="O-O", uci="e1g1", pct=22),
        ],
    )


CAPTURE_FACT = (
    "This move takes a pawn, but leaves your pawn on f7 to be taken by a knight. "
    "Better was Na5."
)


def capture_facts() -> ExplanationFacts:
    """After 1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. Ng5 d5 5. exd5, Black plays Nxd5."""
    board = chess.Board()
    for san in "e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5".split():
        board.push_san(san)
    return build_facts(
        board,
        board.parse_san("Nxd5"),
        Position(cp=-30, best="c6a5"),
        Position(cp=250, best="g5f7"),
        Flag(8, "mistake", 45.0, 20.0),
        "left_pawn",
        CAPTURE_FACT,
        None,
    )


class BadAnswer(NamedTuple):
    text: str
    reason: Reason


def bad_answers(facts: ExplanationFacts) -> dict[str, BadAnswer]:
    """Answers that break one rule each, for the position in `italian_facts`, and the
    rule that must refuse them.
    """
    echo = render(facts).user.replace("\n", " ")[:399]
    return {
        name: BadAnswer(text, reason)
        for name, (text, reason) in {
            "illegal_move": ("Ng5 was bad because Qa5 was needed.", Reason.MOVE),
            "unlisted_move": ("Ng5 was bad, and Bxf7 was possible.", Reason.MOVE),
            "long_move": ("The knight went from f3 as Ng1-f3 earlier.", Reason.MOVE),
            "uci_move": ("d2d3 was better.", Reason.MOVE),
            "lowercase_move": ("ng5 was a mistake.", Reason.MOVE),
            "move_in_words": ("Your knight moved to d5.", Reason.MOVE),
            "unlisted_square": ("Ng5 left h4 open.", Reason.SQUARE),
            "unnamed_piece": ("Ng5 loses your queen.", Reason.PIECE),
            "wrong_piece_on_square": (
                "Your knight on d3 was loose.",
                Reason.PIECE_SQUARE,
            ),
            "wrong_owner": ("Their knight on g5 was loose.", Reason.OWNER),
            "invented_percentage": (
                "Your chance of winning fell from 62% to 40%.",
                Reason.NUMBER,
            ),
            "number_without_percent": ("This lets Black mate in 2.", Reason.NUMBER),
            "number_word": (
                "Your chance fell and d5 came two moves later.",
                Reason.NUMBER,
            ),
            "tactic": ("d5 forks your pieces.", Reason.WORD),
            "severity": ("Ng5 was a blunder.", Reason.WORD),
            "html": ("<b>Ng5</b> was a mistake.", Reason.CHARACTERS),
            "markdown": ("**Ng5** was a mistake.", Reason.CHARACTERS),
            "url": ("See https://example.com for more.", Reason.CHARACTERS),
            "web_address": ("See www.example.com for more.", Reason.LINK),
            "figurine": ("\u2658g5 was a mistake.", Reason.CHARACTERS),
            "lookalike_letter": ("B\u0435tter was d3.", Reason.CHARACTERS),
            "too_long": ("Ng5 was a mistake. " * 22, Reason.SIZE),
            "echo": (echo, Reason.CHARACTERS),
        }.items()
    }


class FakeProvider:
    """Answers with what it is told to, in order. An exception in the script is
    raised, a string becomes the text of a reply that names no giver, a `Reply` is
    returned as it is, and any other item is returned as it is too, so a test can hand
    back something that is not an answer. It keeps the prompts it was asked, what each
    ask excluded, and the verdicts it was told.
    """

    provider = "fake"
    model = "fake-1"

    def __init__(self, *script: object) -> None:
        self._script = list(script)
        self.calls: list[Prompt] = []
        self.excluded: list[tuple[str, ...]] = []
        self.verdicts: list[tuple[Reply, Verdict]] = []

    def explain(self, prompt: Prompt, exclude: tuple[str, ...] = ()) -> Reply:
        self.calls.append(prompt)
        self.excluded.append(exclude)
        answer = self._script.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, str):
            return Reply(answer)
        return cast(Reply, answer)

    def verdict(self, reply: Reply, verdict: Verdict) -> None:
        self.verdicts.append((reply, verdict))
