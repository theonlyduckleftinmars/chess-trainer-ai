import threading
from typing import Any

from app.explainer import ExplainerError, ProviderReason, Reply
from app.explanation_prompt import Prompt
from tests.fake_provider import FakeProvider

HOLD_SECONDS = 30


class StackExplainer(FakeProvider):
    """The provider the stack's API process is given when a test asks for one. It
    answers from a script, counts the calls, and while held keeps each call waiting
    until `release`, so a test can look at the database during a provider call.
    """

    provider = "stack"
    model = "stack-1"

    def __init__(self, answers: list[str | dict[str, str]], hold: bool) -> None:
        super().__init__(*answers)
        self.released = threading.Event()
        self.waiting = 0
        self._lock = threading.Lock()
        if not hold:
            self.released.set()

    def explain(self, prompt: Prompt, exclude: tuple[str, ...] = ()) -> Reply:
        with self._lock:
            self.waiting += 1
        try:
            self.released.wait(HOLD_SECONDS)
            return super().explain(prompt, exclude)
        finally:
            with self._lock:
                self.waiting -= 1


def decode(answer: Any) -> Any:
    if isinstance(answer, dict):
        reason: ProviderReason = answer["error"]
        return ExplainerError(reason)
    return answer
