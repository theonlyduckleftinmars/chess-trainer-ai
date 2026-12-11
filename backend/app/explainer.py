import logging
from dataclasses import dataclass
from typing import Literal, Protocol

from app.explanation_check import check
from app.explanation_facts import ExplanationFacts

FALLBACKS = logging.getLogger("app.explanations")

TIMEOUT = "timeout"
RATE_LIMITED = "rate_limited"
UNAVAILABLE = "unavailable"
NO_PROVIDER = "no_provider"
CHECK_FAILED = "check_"


class ExplainerError(Exception):
    """A provider could not answer. `reason` is a short code, never text from the
    provider or the prompt.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class Explainer(Protocol):
    def explain(self, facts: ExplanationFacts) -> str: ...


@dataclass(frozen=True)
class Explained:
    text: str
    source: Literal["llm", "template"]
    reason: str | None = None


def explain_or_template(
    explainer: Explainer | None, facts: ExplanationFacts
) -> Explained:
    """The provider's answer when it passes the check, and the template sentence in
    `facts` when there is no provider, it fails, or the answer does not pass. The
    reason is logged as a code, never the answer.
    """
    if explainer is None:
        return _template(facts, NO_PROVIDER)
    try:
        text = explainer.explain(facts).strip()
    except ExplainerError as error:
        return _template(facts, error.reason)
    failed = check(text, facts)
    if failed is not None:
        return _template(facts, f"{CHECK_FAILED}{failed}")
    return Explained(text, "llm")


def _template(facts: ExplanationFacts, reason: str) -> Explained:
    FALLBACKS.info("explanation fell back to the template: %s", reason)
    return Explained(facts.fact, "template", reason)
