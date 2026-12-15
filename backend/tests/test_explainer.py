import hashlib
import json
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
    Reply,
    Verdict,
    explain_or_template,
)
from app.explanation_check import Reason
from app.explanation_prompt import (
    MAX_OUTPUT_TOKENS,
    PROMPT_VERSION,
    SYSTEM,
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


def test_a_good_answer_is_told_ok_and_a_refused_one_is_told_the_rule() -> None:
    good = FakeProvider(GOOD_ANSWERS[0])
    explain_or_template(good, FACTS)

    assert good.verdicts == [(Reply(GOOD_ANSWERS[0]), "ok")]
    for name, (text, reason) in bad_answers(FACTS).items():
        refused = FakeProvider(text)
        explain_or_template(refused, FACTS)

        assert refused.verdicts == [(Reply(text), str(reason))], name


def test_a_verdict_that_raises_never_loses_an_answer_that_passed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Failing(FakeProvider):
        def verdict(self, reply: Reply, verdict: Verdict) -> None:
            raise RuntimeError("canary")

    with caplog.at_level(logging.INFO, logger="app.explanations"):
        explained = explain_or_template(Failing(GOOD_ANSWERS[0]), FACTS)

    assert explained == Explained(GOOD_ANSWERS[0], "llm")
    assert "RuntimeError" in caplog.text
    assert "canary" not in caplog.text


def test_a_verdict_that_raises_does_not_stop_the_ask_again() -> None:
    text = bad_answers(FACTS)["tactic"].text

    class Failing(FakeProvider):
        def verdict(self, reply: Reply, verdict: Verdict) -> None:
            raise RuntimeError("down")

    provider = Failing(Reply(text, "a", "haiku"), Reply(GOOD_ANSWERS[0], "b", "x"))

    assert explain_or_template(provider, FACTS) == Explained(GOOD_ANSWERS[0], "llm")
    assert provider.excluded == [(), ("haiku",)]


def test_a_refusal_from_a_provider_that_names_no_giver_is_not_asked_again() -> None:
    text = bad_answers(FACTS)["tactic"].text
    provider = FakeProvider(text, GOOD_ANSWERS[0])

    assert explain_or_template(provider, FACTS).source == "template"
    assert len(provider.calls) == 1


def test_a_refusal_from_a_named_giver_is_asked_again_once_without_that_giver() -> None:
    text = bad_answers(FACTS)["tactic"].text
    refused, accepted = Reply(text, "a" * 32, "haiku"), Reply(GOOD_ANSWERS[0], "b", "x")
    provider = FakeProvider(refused, accepted)

    assert explain_or_template(provider, FACTS) == Explained(GOOD_ANSWERS[0], "llm")
    assert provider.calls == [render(FACTS)] * 2
    assert provider.excluded == [(), ("haiku",)]
    assert provider.verdicts == [(refused, "word"), (accepted, "ok")]


def test_a_second_refusal_gives_the_first_rule_and_no_third_ask(
    caplog: pytest.LogCaptureFixture,
) -> None:
    first = bad_answers(FACTS)["tactic"]
    second = bad_answers(FACTS)["illegal_move"]
    provider = FakeProvider(
        Reply(first.text, "a", "haiku"),
        Reply(second.text, "b", "other"),
        Reply(GOOD_ANSWERS[0], "c", "third"),
    )

    with caplog.at_level(logging.INFO, logger="app.explanations"):
        explained = explain_or_template(provider, FACTS)

    assert explained == Explained(
        TEMPLATE, "template", cast(FallbackReason, f"check_{first.reason}")
    )
    assert provider.excluded == [(), ("haiku",)]
    assert [verdict for _, verdict in provider.verdicts] == [
        first.reason,
        second.reason,
    ]
    assert [r.getMessage() for r in caplog.records] == [
        f"explanation fell back to the template: check_{first.reason}, "
        f"ask again: check_{second.reason}"
    ]


@pytest.mark.parametrize(
    ("again", "code"),
    [
        (ExplainerError(UNAVAILABLE), "unavailable"),
        (ExplainerError(TIMEOUT), "timeout"),
        (ExplainerError(RATE_LIMITED), "rate_limited"),
        (RuntimeError("canary"), "provider_error (RuntimeError)"),
        (None, "bad_answer (NoneType)"),
    ],
)
def test_a_failed_second_ask_gives_the_first_rule_and_is_logged_beside_it(
    again: object, code: str, caplog: pytest.LogCaptureFixture
) -> None:
    first = bad_answers(FACTS)["tactic"]
    provider = FakeProvider(Reply(first.text, "a", "haiku"), again)

    with caplog.at_level(logging.INFO, logger="app.explanations"):
        explained = explain_or_template(provider, FACTS)

    assert explained == Explained(
        TEMPLATE, "template", cast(FallbackReason, f"check_{first.reason}")
    )
    assert len(provider.verdicts) == 1
    assert [r.getMessage() for r in caplog.records] == [
        f"explanation fell back to the template: check_{first.reason}, "
        f"ask again: {code}"
    ]
    assert "canary" not in caplog.text


@pytest.mark.parametrize(
    "error", [ExplainerError(TIMEOUT), RuntimeError("x"), None, 42]
)
def test_an_error_on_the_first_ask_is_never_asked_again_and_gets_no_verdict(
    error: object,
) -> None:
    provider = FakeProvider(error, Reply(GOOD_ANSWERS[0], "a", "haiku"))

    assert explain_or_template(provider, FACTS).source == "template"
    assert len(provider.calls) == 1
    assert provider.verdicts == []


def test_an_error_while_rendering_the_prompt_gives_the_template_and_calls_nobody(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(facts: object) -> Prompt:
        raise RuntimeError("canary")

    monkeypatch.setattr("app.explainer.render", broken)
    provider = FakeProvider(GOOD_ANSWERS[0])

    with caplog.at_level(logging.INFO, logger="app.explanations"):
        explained = explain_or_template(provider, FACTS)

    assert explained == Explained(TEMPLATE, "template", "provider_error")
    assert provider.calls == []
    assert "RuntimeError" in caplog.text
    assert "canary" not in caplog.text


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
    assert (PROMPT_VERSION, MAX_OUTPUT_TOKENS) == (1, 120)
    for phrase in ("ALLOWED_MOVES", "digits", "at most 60 words", "plain text"):
        assert phrase in SYSTEM


PINNED_PROMPTS = {
    1: "060854865874ac531508df46a72de727ba02b048097d6c9b5fec8cd11be88e81",
}


def test_a_change_to_the_prompt_needs_a_new_prompt_version_and_a_new_pin() -> None:
    material = json.dumps([SYSTEM, render(FACTS).user, MAX_OUTPUT_TOKENS])

    assert (
        PINNED_PROMPTS.get(PROMPT_VERSION)
        == hashlib.sha256(material.encode()).hexdigest()
    )


def test_the_rules_of_the_check_are_the_verdicts_the_gateway_takes_for_explain() -> (
    None
):
    assert [reason.value for reason in Reason] == [
        "size",
        "sentences",
        "paragraph",
        "characters",
        "link",
        "move",
        "square",
        "piece",
        "owner",
        "piece_square",
        "number",
        "word",
    ]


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
