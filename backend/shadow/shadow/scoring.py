from dataclasses import dataclass

import torch
from torch import Tensor

from shadow.maia2_model import MAIA2Model
from shadow.positions import Positions

BATCH = 256
TOP = 3


@dataclass(frozen=True)
class Scores:
    nll: Tensor
    top1: Tensor
    top3: Tensor


def head(model: MAIA2Model, embs: Tensor, self_emb: Tensor, oppo_emb: Tensor) -> Tensor:
    """Everything of Maia-2's forward pass after the tower, with the self rating
    embedding passed in so it can be a learned vector instead of a group's row.
    """
    x = model.to_patch_embedding(embs) + model.pos_embedding
    x = model.transformer(x, torch.cat((self_emb, oppo_emb), dim=1)).mean(dim=1)
    return model.fc_1(model.last_ln(x))  # type: ignore[no-any-return]


def log_probs(model: MAIA2Model, batch: Positions, self_emb: Tensor) -> Tensor:
    logits = head(model, batch.embs, self_emb, model.elo_embedding(batch.oppo_bucket))
    return logits.masked_fill(~batch.legal, -torch.inf).log_softmax(dim=-1)


def nll_of(log_prob: Tensor, played: Tensor) -> Tensor:
    return -log_prob.gather(1, played[:, None]).squeeze(1)


@torch.no_grad()
def evaluate(model: MAIA2Model, positions: Positions, self_emb: Tensor) -> Scores:
    parts = []
    for start in range(0, len(positions), BATCH):
        batch = positions.take(slice(start, start + BATCH))
        log_prob = log_probs(model, batch, self_emb[start : start + BATCH])
        hits = log_prob.topk(TOP, dim=-1).indices == batch.played[:, None]
        parts.append(
            (
                nll_of(log_prob, batch.played),
                hits[:, 0].float(),
                hits.any(dim=-1).float(),
            )
        )
    return Scores(*(torch.cat(column) for column in zip(*parts, strict=True)))
