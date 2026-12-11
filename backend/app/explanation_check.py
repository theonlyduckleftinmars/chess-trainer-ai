import re
from collections.abc import Callable
from enum import StrEnum

from app.explanation_facts import SQUARE_NAME, ExplanationFacts
from app.vocab import Color

CHECK_VERSION = 1
CAPTURE_TYPES = ("left_piece", "left_pawn", "missed_piece", "missed_pawn")
MAX_CHARS = 400
MAX_SENTENCES = 4


class Reason(StrEnum):
    SIZE = "size"
    SENTENCES = "sentences"
    PARAGRAPH = "paragraph"
    CHARACTERS = "characters"
    LINK = "link"
    MOVE = "move"
    SQUARE = "square"
    PIECE = "piece"
    OWNER = "owner"
    PIECE_SQUARE = "piece_square"
    NUMBER = "number"
    WORD = "word"


REFUSED_CHARACTERS = frozenset('<>`*#[]{}|\\/_=~^"')
PIECES = "pawn|knight|bishop|rook|queen|king"
NUMBER_WORDS = (
    "two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty "
    "seventy eighty ninety hundred thousand zero half halves halved double doubled "
    "doubles twice triple tripled triples thrice third thirds quarter quarters "
    "dozen dozens"
).split()
REFUSED_WORD = re.compile(
    "fork(?:s|ed|ing)?|pin(?:s|ned|ning)?|skewer(?:s|ed|ing)?|"
    "discover(?:y|ies|s|ed|ing)?|sacrific(?:e|es|ed|ing)|sacs?|trap(?:s|ped|ping)?|"
    "deflect(?:s|ed|ing|ion|ions)?|decoy(?:s|ed|ing)?|overload(?:s|ed|ing)?|"
    "overwork(?:s|ed|ing)?|interfer(?:e|es|ed|ing|ence)|batter(?:y|ies)|windmills?|"
    "smother(?:s|ed|ing)?|desperados?|zwischenzugs?|zugzwangs?|xrays?"
)
REFUSED_PHRASES = ("en passant", "x ray", "back rank")
CLAIM_PHRASES = {"en prise": "loose"}
CLAIM_FORMS = {
    "mate": "checkmate checkmates checkmated checkmating mate mates mated mating",
    "check": "check checks checked checking",
    "stalemate": "stalemate stalemated",
    "castling": "castle castles castled castling",
    "promotion": "promote promotes promoted promoting promotion",
    "inaccuracy": "inaccuracy inaccuracies",
    "mistake": "mistake mistakes",
    "blunder": "blunder blunders blundered blundering",
    "loose": (
        "hang hangs hanging hung hanged undefended unprotected unguarded loose "
        "attack attacks attacked attacking defend defends defended defending "
        "protect protects protected protecting guard guards guarded guarding "
        "threaten threatens threatened threatening"
    ),
    "draw": "draw draws drew drawn drawing tie ties tied tying",
}
CLAIMS = {word: claim for claim, forms in CLAIM_FORMS.items() for word in forms.split()}

RUN = re.compile(r"[A-Za-z0-9=-]+")
MARKED_RUN = re.compile(r"([A-Za-z0-9=-]+)([+#]*)")
SQUARE_IN_RUN = re.compile(r"[a-h][1-8]", re.IGNORECASE)
CASTLING = re.compile(r"[O0](?:-[O0]){1,2}", re.IGNORECASE)
BARE_SQUARE = re.compile(r"[a-h][1-8]")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
WORDS = re.compile(r"[a-z]+")
NUMBER = re.compile(r"(\d+)(%?)")
SQUARE = "[a-h][1-8]"
PIECE = rf"(?:{PIECES})s?"
OWNED = (
    "your|their|his|her|its|the|a|an|enemy|opposing|opponent|opponent's|"
    "white|white's|black|black's"
)
TARGET = rf"(?:(?:{OWNED})\s+)*(?:(?:square\s+)?{SQUARE}|{PIECE})\b"
HELPERS = (
    "can|could|would|should|will|shall|may|might|must|cannot|have|has|had|not|never|"
    "also|then|just|now|still|simply"
)
MOTION = (
    "mov(?:e|es|ed|ing)|go|goes|went|gone|going|jump(?:s|ed|ing)?|slid(?:e|es|ing)?|"
    "land(?:s|ed|ing)?|retreat(?:s|ed|ing)?|advanc(?:e|es|ed|ing)|came|com(?:e|es|ing)|"
    "reach(?:es|ed|ing)?|push(?:es|ed|ing)?|arriv(?:e|es|ed|ing)"
)
SEIZING = "(?:re)?tak(?:e|es|ing|en)|(?:re)?took|(?:re)?captur(?:e|es|ed|ing)"
MOVE_IN_WORDS = re.compile(
    rf"\b{PIECE}(?:\s+(?:on|at)\s+{SQUARE})?\s+(?:(?:{HELPERS})\s+)*"
    rf"(?:{MOTION}|{SEIZING})\s+(?:(?:to|on|onto|into|at)\s+)?{TARGET}"
    rf"|\b{PIECE}\s+to\s+{TARGET}"
    rf"|\b(?:{MOTION})\s+(?:to|onto|into)\s+{TARGET}",
    re.IGNORECASE,
)
GAINING_OR_LOSING = (
    "win|wins|won|winning|lose|loses|lost|losing|drop|drops|dropped|dropping|"
    r"cost|costs|costing|(?:give|gives|gave|giving|given)\s+(?:up|away)|up|down"
)
CAPTURE_WORDS = re.compile(
    rf"\b(?:{SEIZING})\b|\b(?:{GAINING_OR_LOSING})\s+"
    rf"(?:(?:{OWNED}|you|him|them|us|me|it|free|full|whole|entire|another|extra)\s+)*"
    rf"(?:{PIECE}|pieces?|material|exchange)\b",
    re.IGNORECASE,
)
CAPTURE_SQUARE = re.compile(rf"x({SQUARE})")
SQUARES_IN_TEXT = re.compile(rf"(?<![A-Za-z0-9]){SQUARE}(?![A-Za-z0-9])")
OWNERS = (
    "your|their|opponent's|opponent|enemy's|enemy|opposing|white's|white|black's|black"
)
BETWEEN = (
    "is|was|are|were|now|still|just|also|already|currently|then|sits|sat|sitting|"
    "stands|stood|standing|stays|stayed|staying|remains|remained|placed|located"
)
PIECE_ON_SQUARE = re.compile(
    rf"(?:\b(?P<owner>{OWNERS})\s+)?\b(?P<kind>{PIECES})s?\b"
    rf"(?:(?:\s+(?:{BETWEEN}))*\s+(?:on|at)\s+(?P<square>{SQUARE})\b)?",
    re.IGNORECASE,
)
SQUARE_THEN_PIECE = re.compile(
    rf"(?:\b(?P<owner>{OWNERS})\s+)?(?:\bthe\s+)?\b(?P<square>{SQUARE})\s+"
    rf"(?P<kind>{PIECES})s?\b",
    re.IGNORECASE,
)

Rule = Callable[[str, ExplanationFacts], Reason | None]


def _is_move(run: str) -> bool:
    return bool(SQUARE_IN_RUN.search(run) or CASTLING.fullmatch(run))


def _plain(text: str) -> str:
    """The text with every move and square blanked out."""
    return RUN.sub(lambda m: " " if _is_move(m[0].strip("=-")) else m[0], text)


def _numbers(text: str) -> list[tuple[int, bool]]:
    return [(int(n), bool(pct)) for n, pct in NUMBER.findall(_plain(text))]


def _without_moves(text: str, moves: tuple[str, ...]) -> str:
    for move in sorted(moves, key=len, reverse=True):
        text = text.replace(move, " ")
    return text


def _size(text: str, facts: ExplanationFacts) -> Reason | None:
    if not text.strip() or len(text) > MAX_CHARS:
        return Reason.SIZE
    if "\n" in text or "\r" in text:
        return Reason.PARAGRAPH
    if len(SENTENCE_END.split(text.strip())) > MAX_SENTENCES:
        return Reason.SENTENCES
    return None


def _characters(text: str, facts: ExplanationFacts) -> Reason | None:
    if any(not 0x20 <= ord(char) <= 0x7E for char in text):
        return Reason.CHARACTERS
    plain = _without_moves(text, facts.allowed_moves)
    if REFUSED_CHARACTERS & set(plain):
        return Reason.CHARACTERS
    lowered = plain.lower()
    if "http" in lowered or "www." in lowered or "@" in lowered:
        return Reason.LINK
    return None


def _moves(text: str, facts: ExplanationFacts) -> Reason | None:
    marks = {
        move.rstrip("+#"): move[len(move.rstrip("+#")) :]
        for move in facts.allowed_moves
    }
    squares = {square.name for square in facts.squares}
    for found in MARKED_RUN.finditer(text):
        run, mark = found[1].strip("=-"), found[2]
        if not _is_move(run):
            continue
        if run in marks:
            if mark not in ("", marks[run]):
                return Reason.MOVE
        elif BARE_SQUARE.fullmatch(run) and not mark:
            if run not in squares:
                return Reason.SQUARE
        else:
            return Reason.MOVE
    return Reason.MOVE if MOVE_IN_WORDS.search(text) else None


def _owner_color(owner: str | None, side: Color) -> Color | None:
    if owner is None:
        return None
    owner = owner.lower()
    if owner.startswith(("white", "black")):
        return "white" if owner.startswith("white") else "black"
    other: Color = "black" if side == "white" else "white"
    return side if owner == "your" else other


def _pieces(text: str, facts: ExplanationFacts) -> Reason | None:
    seen = {
        (piece.color, piece.kind, square.name)
        for square in facts.squares
        for piece in (square.before, square.after)
        if piece is not None
    }
    for found in (
        *PIECE_ON_SQUARE.finditer(text),
        *SQUARE_THEN_PIECE.finditer(text),
    ):
        kind, square = found["kind"].lower(), found["square"]
        here = {(c, k) for c, k, name in seen if square in (None, name)}
        if kind not in {k for _, k, _ in seen}:
            return Reason.PIECE
        if kind not in {k for _, k in here}:
            return Reason.PIECE_SQUARE
        color = _owner_color(found["owner"], facts.side)
        if color is not None and (color, kind) not in here:
            return Reason.OWNER
    return None


def _numbers_rule(text: str, facts: ExplanationFacts) -> Reason | None:
    percents = {
        facts.chance_before,
        facts.chance_after,
        *(move.pct for move in facts.goal_moves),
    }
    sheet = percents | {number for number, _ in _numbers(facts.fact)}
    for number, percent in _numbers(text):
        if number not in (percents if percent else sheet):
            return Reason.NUMBER
    return None


def _backed(facts: ExplanationFacts) -> set[str]:
    moves = facts.allowed_moves
    backed: set[str] = {facts.severity}
    if facts.type in ("missed_mate", "allowed_mate") or any(
        move.endswith("#") for move in moves
    ):
        backed |= {"mate", "check"}
    if any(move.endswith("+") for move in moves):
        backed.add("check")
    if facts.type == "stalemate":
        backed |= {"stalemate", "draw"}
    if facts.type in ("left_piece", "left_pawn") or (
        facts.board_facts.your_loose or facts.board_facts.their_loose
    ):
        backed.add("loose")
    if any(move.startswith("O-O") for move in moves):
        backed.add("castling")
    if any("=" in move for move in moves):
        backed.add("promotion")
    return backed


def _words(text: str, facts: ExplanationFacts) -> Reason | None:
    words = WORDS.findall(_plain(text).lower())
    if any(word in NUMBER_WORDS for word in words):
        return Reason.NUMBER
    if any(REFUSED_WORD.fullmatch(word) for word in words):
        return Reason.WORD
    spaced = f" {' '.join(words)} "
    if any(f" {phrase} " in spaced for phrase in REFUSED_PHRASES):
        return Reason.WORD
    claimed = {CLAIMS[word] for word in words if word in CLAIMS} | {
        claim for phrase, claim in CLAIM_PHRASES.items() if f" {phrase} " in spaced
    }
    return Reason.WORD if claimed - _backed(facts) else None


def _holds_capture(facts: ExplanationFacts) -> bool:
    board = facts.board_facts
    return bool(
        board.took is not None
        or board.your_loose
        or board.their_loose
        or any("x" in move for move in facts.allowed_moves)
        or facts.type in CAPTURE_TYPES
    )


def _landing_squares(facts: ExplanationFacts) -> set[str]:
    board = facts.board_facts
    captured = {
        found[1]
        for move in facts.allowed_moves
        if (found := CAPTURE_SQUARE.search(move))
    }
    loose = {piece.square for piece in (*board.your_loose, *board.their_loose)}
    named = (
        set(SQUARE_NAME.findall(facts.fact)) if facts.type in CAPTURE_TYPES else set()
    )
    return captured | loose | named


def _captures(text: str, facts: ExplanationFacts) -> Reason | None:
    claims = [
        sentence
        for sentence in SENTENCE_END.split(text.strip())
        if CAPTURE_WORDS.search(sentence)
    ]
    if not claims:
        return None
    if not _holds_capture(facts):
        return Reason.WORD
    landing = _landing_squares(facts)
    named = (name for sentence in claims for name in SQUARES_IN_TEXT.findall(sentence))
    return Reason.SQUARE if any(name not in landing for name in named) else None


RULES: tuple[Rule, ...] = (
    _size,
    _characters,
    _moves,
    _pieces,
    _numbers_rule,
    _words,
    _captures,
)


def check(text: str, facts: ExplanationFacts) -> Reason | None:
    """Why `text` may not be shown as the explanation of `facts`, or None when every
    move, square, piece, number and claim in it is one the fact sheet backs. It
    checks what the text says about the board, never what it means.
    """
    for rule in RULES:
        reason = rule(text, facts)
        if reason is not None:
            return reason
    return None
