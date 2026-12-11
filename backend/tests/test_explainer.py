import logging
import re
from dataclasses import replace
from pathlib import Path

import pytest

from app.explainer import (
    NO_PROVIDER,
    RATE_LIMITED,
    TIMEOUT,
    UNAVAILABLE,
    Explained,
    ExplainerError,
    explain_or_template,
)
from app.explanation_check import Reason
from app.explanation_prompt import (
    MAX_OUTPUT_TOKENS,
    PROMPT_VERSION,
    SYSTEM,
    TEMPERATURE,
    render,
)
from tests.fake_provider import GOOD_ANSWERS, FakeProvider, bad_answers, italian_facts

FACTS = italian_facts()
TEMPLATE = FACTS.fact
APP = Path(__file__).resolve().parents[1] / "app"


@pytest.mark.parametrize("answer", GOOD_ANSWERS)
def test_an_answer_that_passes_the_check_is_the_llm_text(answer: str) -> None:
    provider = FakeProvider(answer)

    assert explain_or_template(provider, FACTS) == Explained(answer, "llm", None)
    assert provider.calls == [FACTS]


def test_blanks_around_an_answer_are_trimmed_before_it_is_checked() -> None:
    answer = f"  \n{GOOD_ANSWERS[0]}\n "

    assert explain_or_template(FakeProvider(answer), FACTS).text == GOOD_ANSWERS[0]


@pytest.mark.parametrize("name", sorted(bad_answers(FACTS)))
def test_every_bad_answer_gives_the_template_and_the_rule_that_failed(
    name: str,
) -> None:
    text, reason = bad_answers(FACTS)[name]
    provider = FakeProvider(text)

    assert explain_or_template(provider, FACTS) == Explained(
        TEMPLATE, "template", f"check_{reason}"
    )
    assert len(provider.calls) == 1


@pytest.mark.parametrize("reason", [TIMEOUT, RATE_LIMITED, UNAVAILABLE])
def test_a_timeout_a_429_or_a_server_error_gives_the_template(reason: str) -> None:
    provider = FakeProvider(ExplainerError(reason))

    assert explain_or_template(provider, FACTS) == Explained(
        TEMPLATE, "template", reason
    )


def test_without_a_provider_the_template_is_shown_and_nothing_is_called() -> None:
    assert explain_or_template(None, FACTS) == Explained(
        TEMPLATE, "template", NO_PROVIDER
    )


def test_a_failure_is_logged_as_a_code_and_never_with_the_text_or_the_facts(
    caplog: pytest.LogCaptureFixture,
) -> None:
    text = bad_answers(FACTS)["illegal_move"].text

    with caplog.at_level(logging.INFO, logger="app.explanations"):
        explain_or_template(FakeProvider(text), FACTS)
        explain_or_template(FakeProvider(ExplainerError(TIMEOUT)), FACTS)

    logged = " ".join(record.getMessage() for record in caplog.records)
    assert f"check_{Reason.MOVE}" in logged
    assert TIMEOUT in logged
    for secret in (text, TEMPLATE, "Ng5", "62"):
        assert secret not in logged


def test_a_good_answer_is_not_logged_as_a_fallback(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="app.explanations"):
        explain_or_template(FakeProvider(GOOD_ANSWERS[0]), FACTS)

    assert caplog.records == []


def test_the_prompt_is_version_one_with_the_settings_the_ruling_fixed() -> None:
    assert (PROMPT_VERSION, TEMPERATURE, MAX_OUTPUT_TOKENS) == (1, 0.2, 120)
    for phrase in ("ALLOWED_MOVES", "digits", "at most 60 words", "plain text"):
        assert phrase in SYSTEM


def test_the_prompt_lists_the_facts_as_key_value_lines_and_then_the_allowed_moves() -> (
    None
):
    lines = render(FACTS).user.split("\n")

    assert [line.split(":")[0] for line in lines] == [
        "side",
        "played",
        "best",
        "reply",
        "chance_before",
        "chance_after",
        "severity",
        "type",
        "fact",
        "took",
        "your_attacked_undefended_after_played",
        "their_attacked_undefended_after_best",
        "goal_moves",
        "ALLOWED_MOVES",
    ]
    assert "chance_before: 62%" in lines
    assert "goal_moves: d3 41%, O-O 22%" in lines
    assert lines[-1] == "ALLOWED_MOVES: Ng5, d3, d5, O-O"
    assert render(FACTS).system == SYSTEM


def test_the_prompt_holds_no_position_move_number_or_squares_that_are_not_facts() -> (
    None
):
    prompt = render(FACTS).user

    assert "/" not in prompt
    assert "r1bqkb1r" not in prompt
    assert "d2d3" not in prompt
    assert "g1" not in prompt


def test_a_missing_move_or_list_is_written_as_none() -> None:
    bare = replace(FACTS, best=None, reply=None, goal_moves=())
    lines = render(bare).user.split("\n")

    assert {"best: none", "reply: none", "goal_moves: none"} <= set(lines)
    assert "took: none" in lines


def test_nothing_in_app_holds_a_fake_provider_or_a_label_that_says_and_checked() -> (
    None
):
    for path in APP.rglob("*.py"):
        text = path.read_text()
        assert "and checked" not in text, path
        assert not re.search(r"fake", text, re.IGNORECASE), path
