import logging
from dataclasses import dataclass
from typing import Literal, Protocol, cast, get_args

from app.explanation_check import check
from app.explanation_facts import ExplanationFacts
from app.explanation_prompt import Prompt, render

FALLBACKS = logging.getLogger("app.explanations")

ProviderReason = Literal["timeout", "rate_limited", "unavailable"]
FallbackReason = Literal[
    "no_provider",
    "timeout",
    "rate_limited",
    "unavailable",
    "provider_error",
    "bad_answer",
    "check_size",
    "check_sentences",
    "check_paragraph",
    "check_characters",
    "check_link",
    "check_move",
    "check_square",
    "check_piece",
    "check_owner",
    "check_piece_square",
    "check_number",
    "check_word",
]

TIMEOUT: ProviderReason = "timeout"
RATE_LIMITED: ProviderReason = "rate_limited"
UNAVAILABLE: ProviderReason = "unavailable"
NO_PROVIDER: FallbackReason = "no_provider"
PROVIDER_ERROR: FallbackReason = "provider_error"
BAD_ANSWER: FallbackReason = "bad_answer"


class ExplainerError(Exception):
    """A provider could not answer. `reason` is one of a closed set of codes, never
    text from the provider or the prompt.
    """

    def __init__(self, reason: ProviderReason) -> None:
        if reason not in get_args(ProviderReason):
            raise ValueError("reason is not one of the provider reasons")
        super().__init__(reason)
        self.reason = reason


class Explainer(Protocol):
    def explain(self, prompt: Prompt) -> str: ...


@dataclass(frozen=True)
class Explained:
    text: str
    source: Literal["llm", "template"]
    reason: FallbackReason | None = None


def explain_or_template(
    explainer: Explainer | None, facts: ExplanationFacts
) -> Explained:
    """The provider's answer when it passes the check, and the template sentence in
    `facts` when there is no provider, it fails or answers with something that is
    not text, or the answer does not pass. The provider is handed only the rendered
    prompt. The reason is logged as a code, never the answer.
    """
    if explainer is None:
        return _template(facts, NO_PROVIDER)
    try:
        answer = explainer.explain(render(facts))
    except ExplainerError as error:
        return _template(facts, error.reason)
    except Exception as error:
        return _template(facts, PROVIDER_ERROR, type(error).__name__)
    if not isinstance(answer, str):
        return _template(facts, BAD_ANSWER, type(answer).__name__)
    text = answer.strip()
    failed = check(text, facts)
    if failed is not None:
        return _template(facts, cast(FallbackReason, f"check_{failed}"))
    return Explained(text, "llm")


def _template(
    facts: ExplanationFacts, reason: FallbackReason, kind: str | None = None
) -> Explained:
    FALLBACKS.info(
        "explanation fell back to the template: %s%s",
        reason,
        "" if kind is None else f" ({kind})",
    )
    return Explained(facts.fact, "template", reason)
