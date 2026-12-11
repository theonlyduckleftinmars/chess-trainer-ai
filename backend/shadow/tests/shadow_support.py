import json
from pathlib import Path
from typing import Any

import torch

from shadow import BACKEND
from shadow.maia2 import Maia2Config, build_model
from shadow.maia2_model import MAIA2Model

FIXTURES = Path(__file__).parent / "fixtures"
REFERENCE: dict[str, Any] = json.loads(
    (BACKEND / "tests" / "fixtures" / "maia2_reference.json").read_text()
)
TINY = Maia2Config(
    dim_cnn=8, dim_vit=16, num_blocks_cnn=1, num_blocks_vit=1, vit_length=8, elo_dim=4
)


def tiny_model(seed: int = 0) -> MAIA2Model:
    torch.manual_seed(seed)
    return build_model(TINY).eval()
