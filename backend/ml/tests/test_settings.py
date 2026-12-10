from dataclasses import replace
from typing import Any

import pytest

from ml.config import Settings


@pytest.mark.parametrize(
    "change",
    [
        {"plan": "c"},
        {"epochs": 0},
        {"batch_size": 0},
        {"embedding_size": 0},
        {"warmup_steps": 0},
        {"learning_rate": 0.0},
        {"weight_decay": -0.1},
    ],
)
def test_settings_that_cannot_train_are_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="plan|positive"):
        replace(Settings(), **change)


def test_the_defaults_are_the_named_constants() -> None:
    settings = Settings()

    assert settings.plan == "a" and settings.batch_size == 1024
    assert (settings.epochs, settings.seed) == (3, 20_261_209)


@pytest.mark.parametrize("plan", ["a", "b", "b-gate", "b-head", "b-both"])
def test_the_plans_and_the_three_trial_plans_are_accepted(plan: str) -> None:
    assert Settings(plan=plan).plan == plan
