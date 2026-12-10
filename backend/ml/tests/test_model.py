import pytest
import torch

from ml.config import EMBEDDING_SIZE
from ml.model import ARCHITECTURES, MoveNet, parameter_count

PLAN_A_PARAMETERS = 1_429_880
PLAN_B_PARAMETERS = 3_961_592


def build(plan: str) -> MoveNet:
    return MoveNet(ARCHITECTURES[plan], EMBEDDING_SIZE)


def test_plan_a_has_about_one_point_four_three_million_parameters() -> None:
    count = parameter_count(build("a"))

    assert count == PLAN_A_PARAMETERS
    assert round(count / 1e6, 2) == 1.43


def test_plan_b_has_about_three_point_nine_six_million_parameters() -> None:
    count = parameter_count(build("b"))

    assert count == PLAN_B_PARAMETERS
    assert round(count / 1e6, 2) == 3.96


def test_the_plans_are_six_by_64_and_ten_by_128() -> None:
    assert [(a.blocks, a.channels) for a in ARCHITECTURES.values()] == [
        (6, 64),
        (10, 128),
    ]
    assert list(ARCHITECTURES) == ["a", "b"]


def test_the_body_has_two_3x3_convs_per_block_and_the_head_squeezes_to_8_channels() -> (
    None
):
    model = build("a")
    convs = {
        name: m.kernel_size
        for name, m in model.named_modules()
        if isinstance(m, torch.nn.Conv2d)
    }

    assert len([n for n in convs if n.startswith("blocks.")]) == 12
    assert all(convs[n] == (3, 3) for n in convs if n.startswith("blocks."))
    assert convs["head.0"] == (1, 1)
    assert model.head[0].out_channels == 8
    assert model.head[-1].in_features == 8 * 64
    assert model.head[-1].out_features == 1880


def test_the_model_gives_one_logit_per_move_for_every_position() -> None:
    model = build("a").eval()
    boards = torch.zeros(3, 18, 8, 8)
    buckets = torch.tensor([0, 5, 10])

    logits = model(boards, buckets, buckets, torch.tensor([0, 1, 0]))

    assert logits.shape == (3, 1880)
    assert logits.dtype == torch.float32


@pytest.mark.parametrize("which", ["elo_self", "elo_oppo", "time_class"])
def test_each_of_the_three_embeddings_changes_the_answer(which: str) -> None:
    torch.manual_seed(0)
    model = build("a").eval()
    boards = torch.rand(1, 18, 8, 8)
    given = {
        "elo_self": torch.tensor([2]),
        "elo_oppo": torch.tensor([3]),
        "time_class": torch.tensor([0]),
    }
    other = {**given, which: torch.tensor([1])}

    first = model(boards, given["elo_self"], given["elo_oppo"], given["time_class"])
    second = model(boards, other["elo_self"], other["elo_oppo"], other["time_class"])

    assert not torch.equal(first, second)


def test_the_same_seed_builds_the_same_weights() -> None:
    torch.manual_seed(7)
    first = build("a").state_dict()
    torch.manual_seed(7)
    second = build("a").state_dict()

    assert all(torch.equal(first[k], second[k]) for k in first)
