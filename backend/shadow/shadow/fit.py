from dataclasses import dataclass

import numpy as np
import torch
from torch import Tensor

from shadow.maia2_model import MAIA2Model
from shadow.positions import Positions
from shadow.scoring import evaluate, log_probs, nll_of

E_LEARNING_RATE = 0.01
E_PULL = 0.001
E_BATCH = 256
E_MIN_UPDATES = 100
E_MAX_UPDATES = 400
E_CHECK_EVERY = 20
E_PATIENCE = 60
E_SEED = 0


@dataclass(frozen=True)
class Learned:
    vector: Tensor
    inner_nll: float
    updates: int
    best_update: int


def mean_nll(model: MAIA2Model, positions: Positions, self_emb: Tensor) -> float:
    return float(evaluate(model, positions, self_emb).nll.mean())


def group_rows(model: MAIA2Model) -> Tensor:
    rows: Tensor = model.elo_embedding.weight.detach()
    return rows


def pick_group(model: MAIA2Model, train: Positions) -> int:
    """R: the rating group whose rows give the user's training moves the lowest
    log-loss, the lowest group on a tie.
    """
    rows = group_rows(model)
    losses = [mean_nll(model, train, row.expand(len(train), -1)) for row in rows]
    return losses.index(min(losses))


def learn_embedding(
    model: MAIA2Model, train: Positions, inner: Positions, start: Tensor
) -> Learned:
    """E: Adam on one vector in place of the self rating embedding, everything else
    frozen, pulled toward `start` by an L2 term. The vector that gave the lowest
    inner validation log-loss is kept, `start` itself included. It stops once no
    check has improved for E_PATIENCE updates, but not before E_MIN_UPDATES.
    """
    vector = start.clone().requires_grad_(True)
    optimiser = torch.optim.Adam([vector], lr=E_LEARNING_RATE)
    rng = np.random.default_rng(E_SEED)
    best, best_loss, best_update = (
        start,
        mean_nll(model, inner, start.expand(len(inner), -1)),
        0,
    )
    updates = 0
    while updates < E_MAX_UPDATES:
        updates += 1
        batch = train.take(
            torch.from_numpy(
                rng.choice(len(train), min(E_BATCH, len(train)), replace=False)
            )
        )
        log_prob = log_probs(model, batch, vector.expand(len(batch), -1))
        loss = (
            nll_of(log_prob, batch.played).mean()
            + E_PULL * (vector - start).pow(2).sum()
        )
        optimiser.zero_grad()
        loss.backward()  # type: ignore[no-untyped-call]
        optimiser.step()
        if updates % E_CHECK_EVERY:
            continue
        found = mean_nll(model, inner, vector.detach().expand(len(inner), -1))
        if found < best_loss:
            best, best_loss, best_update = vector.detach().clone(), found, updates
        elif updates >= E_MIN_UPDATES and updates - best_update >= E_PATIENCE:
            break
    return Learned(best, best_loss, updates, best_update)
