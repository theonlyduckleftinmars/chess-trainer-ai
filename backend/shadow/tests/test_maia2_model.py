import hashlib
import inspect
import json
import re
from pathlib import Path
from typing import Any

import pytest
import torch
from safetensors.torch import save_file

from app.maia_encoding import PLANES, VOCABULARY_SIZE
from shadow import maia2
from shadow.maia2 import build_model, load_model
from shadow.maia2_model import EloAwareAttention
from tests.shadow_support import FIXTURES, TINY, tiny_model

ROOT = Path(__file__).resolve().parents[1]
VENDORED = ROOT / "shadow" / "maia2_model.py"
COMMIT = "230d982b1d5dece7d6c94945a5b9a09b3f4246c9"
LICENSE_SHA256 = "dad60c955a91b9d9dfdf998a975adddd5dbb273671788293841a259558219610"
PARAMETERS = 23_297_486


def test_the_full_model_has_the_state_dict_of_the_released_weights() -> None:
    model = build_model()
    listed = {k: [list(v.shape), str(v.dtype)] for k, v in model.state_dict().items()}

    assert listed == json.loads((FIXTURES / "state_keys.json").read_text())
    assert sum(p.numel() for p in model.parameters()) == PARAMETERS


def test_a_forward_pass_gives_a_logit_for_every_move() -> None:
    boards = torch.zeros(2, PLANES, 8, 8)
    groups = torch.tensor([0, 10])

    logits, side_info, value = tiny_model()(boards, groups, groups)

    assert logits.shape == (2, VOCABULARY_SIZE)
    assert side_info.shape[0] == value.shape[0] == 2


def test_the_attention_splits_and_joins_its_heads_as_einops_did() -> None:
    torch.manual_seed(0)
    attention: Any = next(
        m for m in tiny_model().modules() if isinstance(m, EloAwareAttention)
    )
    x, elo = torch.randn(2, 5, TINY.dim_vit), torch.randn(2, TINY.elo_dim * 2)

    normed = attention.norm(x)
    q, k, v = attention.to_qkv(normed).chunk(3, dim=-1)
    offset = attention.elo_query(elo)
    heads = []
    for h in range(16):
        part = slice(h * 64, (h + 1) * 64)
        query = q[..., part] + offset[:, None, part]
        weights = torch.softmax(query @ k[..., part].transpose(-1, -2) * 64**-0.5, -1)
        heads.append(weights @ v[..., part])
    expected = attention.to_out(torch.cat(heads, dim=-1))

    assert torch.allclose(attention(x, elo), expected, atol=1e-5)


def test_the_vendored_file_names_the_commit_and_keeps_the_mit_notice() -> None:
    text = VENDORED.read_text()
    notice = "\n".join(re.findall(r"^# ?(.*)$", text, re.M))
    licence = (ROOT / "LICENSE-maia2").read_text()

    assert COMMIT in text
    assert len(COMMIT) == 40
    assert licence.strip() in notice
    assert hashlib.sha256(licence.encode()).hexdigest() == LICENSE_SHA256
    assert licence.startswith("MIT License\n\nCopyright (c) 2024 CSSLab\n")
    assert "rearrange" not in text.split("class BasicBlock")[1]
    assert "einops" not in re.sub(r"^#.*$", "", text, flags=re.M)


def test_weights_load_with_strict_true() -> None:
    assert "strict=True" in inspect.getsource(maia2.load_model)


def test_a_state_dict_that_matches_loads_and_gives_the_same_answers(
    tmp_path: Path,
) -> None:
    source = tiny_model(1)
    path = tmp_path / "tiny.safetensors"
    save_file(source.state_dict(), path)
    boards = torch.rand(1, PLANES, 8, 8)
    group = torch.tensor([3])

    loaded = load_model(path, TINY)

    assert not loaded.training
    assert torch.equal(loaded(boards, group, group)[0], source(boards, group, group)[0])


@pytest.mark.parametrize("damage", ["missing", "extra", "wrong shape", "prefixed"])
def test_a_state_dict_that_does_not_match_is_refused(
    tmp_path: Path, damage: str
) -> None:
    state = dict(tiny_model().state_dict())
    if damage == "missing":
        del state["fc_1.bias"]
    elif damage == "extra":
        state["stray"] = torch.zeros(1)
    elif damage == "wrong shape":
        state["fc_1.bias"] = torch.zeros(3)
    else:
        state = {f"module.{k}": v for k, v in state.items()}
    path = tmp_path / "bad.safetensors"
    save_file(state, path)

    with pytest.raises(RuntimeError):
        load_model(path, TINY)
