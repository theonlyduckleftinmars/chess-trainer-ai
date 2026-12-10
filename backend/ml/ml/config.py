from dataclasses import dataclass

EMBEDDING_SIZE = 6
LEARNING_RATE = 1e-3
WEIGHT_DECAY = 1e-2
WARMUP_STEPS = 1_000
SEED = 20_261_209
EMA_DECAY = 0.9999
BATCH_SIZE = 1_024
EPOCHS = 3
CHECKPOINT_SECONDS = 30 * 60
PLANS = ("a", "b", "b-gate", "b-head", "b-both")


@dataclass(frozen=True)
class Settings:
    plan: str = "a"
    epochs: int = EPOCHS
    batch_size: int = BATCH_SIZE
    embedding_size: int = EMBEDDING_SIZE
    learning_rate: float = LEARNING_RATE
    weight_decay: float = WEIGHT_DECAY
    warmup_steps: int = WARMUP_STEPS
    seed: int = SEED
    ema_decay: float = EMA_DECAY

    def __post_init__(self) -> None:
        if self.plan not in PLANS:
            raise ValueError(f"The plan must be one of {PLANS}")
        counts = (self.epochs, self.batch_size, self.embedding_size, self.warmup_steps)
        if min(counts) < 1 or self.learning_rate <= 0 or self.weight_decay < 0:
            raise ValueError("The training settings must be positive")
        if not 0 <= self.ema_decay < 1:
            raise ValueError("The averaging decay must be at least 0 and under 1")
