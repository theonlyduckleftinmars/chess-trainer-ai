from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from numpy.typing import NDArray
from safetensors.torch import load_file

from app.judging import MAIA_BUCKETS
from app.maia_encoding import PLANES, VOCABULARY_SIZE
from shadow.maia2_model import MAIA2Model


@dataclass(frozen=True)
class Maia2Config:
    input_channels: int = PLANES
    dim_cnn: int = 256
    dim_vit: int = 1024
    num_blocks_cnn: int = 5
    num_blocks_vit: int = 2
    vit_length: int = 8
    elo_dim: int = 128


FULL = Maia2Config()


def build_model(config: Maia2Config = FULL) -> MAIA2Model:
    groups = dict.fromkeys(range(MAIA_BUCKETS))
    return MAIA2Model(VOCABULARY_SIZE, groups, config)  # type: ignore[no-untyped-call]


def load_model(path: Path, config: Maia2Config = FULL) -> MAIA2Model:
    model = build_model(config)
    model.load_state_dict(load_file(path), strict=True)
    model.eval()
    return model


@torch.no_grad()
def move_logits(
    model: MAIA2Model,
    planes: NDArray[np.float32],
    self_bucket: int,
    oppo_bucket: int,
) -> NDArray[np.float32]:
    boards = torch.from_numpy(planes)[None]
    out = model(boards, torch.tensor([self_bucket]), torch.tensor([oppo_bucket]))
    logits: NDArray[np.float32] = out[0][0].numpy()
    return logits
