from collections.abc import Iterable
from typing import NamedTuple

from app.explanation_facts import ExplanationFacts, Loose

PROMPT_VERSION = 1
TEMPERATURE = 0.2
MAX_OUTPUT_TOKENS = 120

SYSTEM = (
    "You explain one chess mistake to a club player, in plain English. "
    "Use only the facts given. "
    "chance_before and chance_after are the player's chance of winning, before and "
    "after the move played. "
    "Name moves only exactly as written in ALLOWED_MOVES, and no other moves or lines. "
    "Do not name tactics. Do not guess what anyone was thinking. "
    "Write numbers as digits. "
    "Write two or three sentences, at most 60 words, as plain text: "
    "no lists, no markdown, no quotation marks."
)


class Prompt(NamedTuple):
    system: str
    user: str


def _join(items: Iterable[str]) -> str:
    return ", ".join(items) or "none"


def _pieces(loose: Iterable[Loose]) -> str:
    return _join(f"{piece.kind} on {piece.square}" for piece in loose)


def render(facts: ExplanationFacts) -> Prompt:
    board = facts.board_facts
    lines = [
        f"side: {facts.side}",
        f"played: {facts.played}",
        f"best: {facts.best or 'none'}",
        f"reply: {facts.reply or 'none'}",
        f"chance_before: {facts.chance_before}%",
        f"chance_after: {facts.chance_after}%",
        f"severity: {facts.severity}",
        f"type: {facts.type}",
        f"fact: {facts.fact}",
        f"took: {board.took or 'none'}",
        f"your_attacked_undefended_after_played: {_pieces(board.your_loose)}",
        f"their_attacked_undefended_after_best: {_pieces(board.their_loose)}",
        f"goal_moves: {_join(f'{m.san} {m.pct}%' for m in facts.goal_moves)}",
        f"ALLOWED_MOVES: {_join(facts.allowed_moves)}",
    ]
    return Prompt(SYSTEM, "\n".join(lines))
