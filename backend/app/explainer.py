import logging
from dataclasses import dataclass
from typing import Literal, Protocol, cast, get_args

from app.explanation_check import Reason, check
from app.explanation_facts import ExplanationFacts
from app.explanation_prompt import Prompt, render

FALLBACKS = logging.getLogger("app.explanations")

ProviderReason = Literal["timeout", "rate_limited", "unavailable"]
FallbackReason = Literal[
    "no_provider",
    "busy",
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
BUSY: FallbackReason = "busy"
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


Verdict = Literal["ok"] | Reason


@dataclass(frozen=True)
class Reply:
    text: str
    attempt_id: str | None = None
    target: str | None = None


class Explainer(Protocol):
    provider: str
    model: str

    def explain(self, prompt: Prompt, exclude: tuple[str, ...] = ()) -> Reply: ...

    def verdict(self, reply: Reply, verdict: Verdict) -> None: ...


@dataclass(frozen=True)
class Explained:
    text: str
    source: Literal["llm", "template"]
    reason: FallbackReason | None = None


@dataclass(frozen=True)
class _Refused:
    reason: FallbackReason
    kind: str | None = None
    target: str | None = None

    @property
    def code(self) -> str:
        return self.reason if self.kind is None else f"{self.reason} ({self.kind})"


def explain_or_template(
    explainer: Explainer | None, facts: ExplanationFacts
) -> Explained:
    """The provider's answer when it passes the check, and the template sentence in
    `facts` when there is no provider, it fails or answers with something that is
    not text, or the answer does not pass. The provider is handed only the rendered
    prompt, and told whether each answer passed. An answer that fails the check from
    a provider that names who gave it is asked for once more, without that giver.
    When that does not give a passing answer either, the reason is the first
    answer's rule, and the second outcome is logged beside it. The reason is logged
    as a code, never the answer.
    """
    if explainer is None:
        return template(facts, NO_PROVIDER)
    prompt = render(facts)
    outcome = _attempt(explainer, prompt, facts)
    if not isinstance(outcome, _Refused):
        return outcome
    if not outcome.target:
        return template(facts, outcome.reason, outcome.kind)
    again = _attempt(explainer, prompt, facts, (outcome.target,))
    if not isinstance(again, _Refused):
        return again
    return template(facts, outcome.reason, again=again.code)


def _attempt(
    explainer: Explainer,
    prompt: Prompt,
    facts: ExplanationFacts,
    exclude: tuple[str, ...] = (),
) -> Explained | _Refused:
    try:
        reply = explainer.explain(prompt, exclude)
    except ExplainerError as error:
        return _Refused(error.reason)
    except Exception as error:
        return _Refused(PROVIDER_ERROR, type(error).__name__)
    if not isinstance(reply, Reply) or not isinstance(reply.text, str):
        return _Refused(BAD_ANSWER, type(reply).__name__)
    text = reply.text.strip()
    failed = check(text, facts)
    _tell(explainer, reply, "ok" if failed is None else failed)
    if failed is None:
        return Explained(text, "llm")
    return _Refused(cast(FallbackReason, f"check_{failed}"), None, reply.target)


def _tell(explainer: Explainer, reply: Reply, verdict: Verdict) -> None:
    try:
        explainer.verdict(reply, verdict)
    except Exception as error:
        FALLBACKS.warning("verdict not sent: %s", type(error).__name__)


def template(
    facts: ExplanationFacts,
    reason: FallbackReason,
    kind: str | None = None,
    again: str | None = None,
) -> Explained:
    FALLBACKS.info(
        "explanation fell back to the template: %s%s%s",
        reason,
        "" if kind is None else f" ({kind})",
        "" if again is None else f", ask again: {again}",
    )
    return Explained(facts.fact, "template", reason)
