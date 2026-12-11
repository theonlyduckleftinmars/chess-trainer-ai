import json
from dataclasses import asdict, replace
from typing import Any

import chess
import pytest

from app import explanation_cache
from app.evals import Position
from app.explanation_cache import Answers, cache_key, facts_at
from app.explanation_check import CHECK_VERSION
from app.explanation_facts import GoalMove
from app.explanation_prompt import PROMPT_VERSION
from app.human_moves import HumanPly
from app.judging import Flag
from tests.fake_provider import ITALIAN_FACT, FakeProvider, italian_facts

FACTS = italian_facts()
KEY = cache_key(FACTS, "fake", "fake-1")


def test_the_key_is_a_sha256_in_hex_and_the_same_facts_give_the_same_key() -> None:
    assert len(KEY) == 64
    assert set(KEY) <= set("0123456789abcdef")
    assert cache_key(italian_facts(), "fake", "fake-1") == KEY


@pytest.mark.parametrize(
    "other",
    [
        cache_key(FACTS, "other", "fake-1"),
        cache_key(FACTS, "fake", "fake-2"),
        cache_key(replace(FACTS, chance_after=30), "fake", "fake-1"),
        cache_key(replace(FACTS, fact=FACTS.fact + " "), "fake", "fake-1"),
        cache_key(replace(FACTS, goal_moves=()), "fake", "fake-1"),
        cache_key(
            replace(FACTS, goal_moves=(GoalMove("d3", 40), GoalMove("O-O", 22))),
            "fake",
            "fake-1",
        ),
        cache_key(replace(FACTS, severity="blunder"), "fake", "fake-1"),
    ],
)
def test_a_change_to_the_provider_the_model_or_any_fact_changes_the_key(
    other: str,
) -> None:
    assert other != KEY


def test_a_new_prompt_version_or_check_version_retires_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(explanation_cache, "PROMPT_VERSION", PROMPT_VERSION + 1)
    assert cache_key(FACTS, "fake", "fake-1") != KEY
    monkeypatch.setattr(explanation_cache, "PROMPT_VERSION", PROMPT_VERSION)
    monkeypatch.setattr(explanation_cache, "CHECK_VERSION", CHECK_VERSION + 1)
    assert cache_key(FACTS, "fake", "fake-1") != KEY


def test_the_key_hashes_the_facts_as_canonical_json_with_the_versions() -> None:
    import hashlib

    body = json.dumps(
        {
            "prompt": PROMPT_VERSION,
            "check": CHECK_VERSION,
            "provider": "fake",
            "model": "fake-1",
            "facts": asdict(FACTS),
        },
        sort_keys=True,
        separators=(",", ":"),
    )

    assert hashlib.sha256(body.encode()).hexdigest() == KEY


def italian_position() -> tuple[chess.Board, chess.Move]:
    board = chess.Board()
    for san in "e4 e5 Nf3 Nc6 Bc4 Nf6".split():
        board.push_san(san)
    return board, board.parse_san("Ng5")


def ply(*moves: tuple[str, int]) -> HumanPly:
    return HumanPly.model_validate(
        {"ply": 7, "buckets": [[list(m) for m in moves]] * 11}
    )


def test_a_goal_move_that_is_not_legal_is_dropped_where_build_facts_would_raise() -> (
    None
):
    board, played = italian_position()

    facts = facts_at(
        board,
        played,
        Position(cp=40, best="d2d3"),
        Position(cp=-60, best="d7d5"),
        Flag(7, "mistake", 61.8, 31.2),
        ply(("d2d3", 41), ("e2e5", 30), ("e1g1", 22)),
        3,
    )

    assert [(m.san, m.pct) for m in facts.goal_moves] == [("d3", 41), ("O-O", 22)]


def test_the_template_sentence_and_type_in_the_sheet_come_from_explain() -> None:
    board, played = italian_position()

    facts = facts_at(
        board,
        played,
        Position(cp=40, best="d2d3"),
        Position(cp=-60, best="d7d5"),
        Flag(7, "mistake", 61.8, 31.2),
        None,
        None,
    )

    assert (facts.type, facts.fact) == ("other", ITALIAN_FACT)
    assert facts.goal_moves == ()


def stored(**by_half_move: str) -> dict[int, tuple[str, str]]:
    return {int(n.removeprefix("m")): (KEY, text) for n, text in by_half_move.items()}


def test_a_stored_answer_is_given_when_its_key_is_the_current_one() -> None:
    answers = Answers(FakeProvider(), stored(m7="Better was d3."))

    assert answers.text(7, lambda: FACTS) == "Better was d3."


@pytest.mark.parametrize("half_move", [6, 8])
def test_no_answer_is_given_for_a_move_with_none_stored_and_the_sheet_is_not_built(
    half_move: int,
) -> None:
    def never() -> Any:
        raise AssertionError("the sheet was built")

    answers = Answers(FakeProvider(), stored(m7="Better was d3."))

    assert answers.text(half_move, never) is None


def test_no_answer_is_given_when_there_is_no_provider() -> None:
    answers = Answers(None, stored(m7="Better was d3."))

    assert answers.text(7, lambda: FACTS) is None


def test_no_answer_is_given_when_the_facts_or_the_model_have_changed() -> None:
    other_model = FakeProvider()
    other_model.model = "fake-2"
    answers = Answers(FakeProvider(), stored(m7="Better was d3."))

    assert answers.text(7, lambda: replace(FACTS, chance_after=30)) is None
    assert Answers(other_model, answers.stored).text(7, lambda: FACTS) is None
