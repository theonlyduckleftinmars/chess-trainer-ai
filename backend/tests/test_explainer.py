import logging
import re
from dataclasses import replace
from pathlib import Path
from typing import cast, get_args

import pytest

from app.explainer import (
    NO_PROVIDER,
    RATE_LIMITED,
    TIMEOUT,
    UNAVAILABLE,
    Explained,
    ExplainerError,
    FallbackReason,
    ProviderReason,
    explain_or_template,
)
from app.explanation_check import Reason
from app.explanation_prompt import (
    MAX_OUTPUT_TOKENS,
    PROMPT_VERSION,
    SYSTEM,
    TEMPERATURE,
    Prompt,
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
    assert provider.calls == [render(FACTS)]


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
        TEMPLATE, "template", cast(FallbackReason, f"check_{reason}")
    )
    assert len(provider.calls) == 1


@pytest.mark.parametrize("reason", [TIMEOUT, RATE_LIMITED, UNAVAILABLE])
def test_a_timeout_a_429_or_a_server_error_gives_the_template(
    reason: ProviderReason,
) -> None:
    provider = FakeProvider(ExplainerError(reason))

    assert explain_or_template(provider, FACTS) == Explained(
        TEMPLATE, "template", reason
    )


def test_a_provider_is_handed_the_prompt_and_never_the_sheet_or_its_squares() -> None:
    provider = FakeProvider(GOOD_ANSWERS[0])

    explain_or_template(provider, FACTS)

    (call,) = provider.calls
    assert type(call) is Prompt
    assert call._fields == ("system", "user")
    assert call == render(FACTS)
    assert not hasattr(call, "squares")
    assert "squares" not in call.user
    assert "NamedSquare" not in repr(call)


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("secret prompt text"),
        ValueError("bad"),
        TimeoutError("slow"),
        OSError("down"),
        KeyError("x"),
    ],
)
def test_any_other_error_from_a_provider_gives_the_template(error: Exception) -> None:
    provider = FakeProvider(error)

    assert explain_or_template(provider, FACTS) == Explained(
        TEMPLATE, "template", "provider_error"
    )


@pytest.mark.parametrize("answer", [None, 42, 1.5, b"Ng5 was bad.", ["Ng5"], {"a": 1}])
def test_an_answer_that_is_not_text_gives_the_template(answer: object) -> None:
    provider = FakeProvider(answer)

    assert explain_or_template(provider, FACTS) == Explained(
        TEMPLATE, "template", "bad_answer"
    )


def test_an_unexpected_error_is_logged_by_its_type_and_never_by_its_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger="app.explanations"):
        explain_or_template(FakeProvider(RuntimeError("secret prompt text")), FACTS)

    logged = " ".join(record.getMessage() for record in caplog.records)
    assert "provider_error" in logged
    assert "RuntimeError" in logged
    assert "secret" not in logged


def test_the_reasons_are_a_closed_set_that_holds_every_rule_of_the_check() -> None:
    assert set(get_args(ProviderReason)) == {TIMEOUT, RATE_LIMITED, UNAVAILABLE}
    assert set(get_args(FallbackReason)) == {
        "no_provider",
        "busy",
        "timeout",
        "rate_limited",
        "unavailable",
        "provider_error",
        "bad_answer",
        *(f"check_{reason}" for reason in Reason),
    }


def test_a_provider_cannot_fail_with_a_reason_that_is_not_in_the_set() -> None:
    with pytest.raises(ValueError, match="reason"):
        ExplainerError("the prompt was ...")  # type: ignore[arg-type]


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
