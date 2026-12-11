import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass

import chess

from app.evals import Position
from app.explain import explain
from app.explainer import Explainer
from app.explanation_check import CHECK_VERSION
from app.explanation_facts import ExplanationFacts, build_facts
from app.explanation_prompt import PROMPT_VERSION
from app.human_moves import HumanPly
from app.human_view import human_moves
from app.judging import Flag


def facts_at(
    board: chess.Board,
    played: chess.Move,
    before: Position,
    after: Position,
    flag: Flag,
    ply: HumanPly | None,
    group: int | None,
) -> ExplanationFacts:
    """The fact sheet of one flagged move, built only from the game's stored rows.
    The goal moves come from `human_moves`, which leaves out a move that is not
    legal on `board`, where `build_facts` would raise.
    """
    said = explain(board, played, before, after)
    return build_facts(
        board,
        played,
        before,
        after,
        flag,
        said.type,
        said.text,
        human_moves(board, ply, group),
    )


def cache_key(facts: ExplanationFacts, provider: str, model: str) -> str:
    """Hex SHA-256 of the sheet, the provider and model, and the prompt and check
    versions, so a change to any of them retires the stored answer.
    """
    body = json.dumps(
        {
            "prompt": PROMPT_VERSION,
            "check": CHECK_VERSION,
            "provider": provider,
            "model": model,
            "facts": asdict(facts),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(body.encode()).hexdigest()


@dataclass(frozen=True)
class Answers:
    """The stored answers of one game, by half-move, as (key, text), and the
    provider that would have to give them again.
    """

    explainer: Explainer | None
    stored: Mapping[int, tuple[str, str]]

    def text(self, half_move: int, facts: Callable[[], ExplanationFacts]) -> str | None:
        found = self.stored.get(half_move)
        if found is None or self.explainer is None:
            return None
        key, text = found
        current = cache_key(facts(), self.explainer.provider, self.explainer.model)
        return text if key == current else None
