import json
from pathlib import Path

import pytest
import torch

from ml.config import EMBEDDING_SIZE, PLANS
from ml.model import ARCHITECTURES, MoveNet, RatingGate, parameter_count
from ml.train import masked_cross_entropy

PLAN_A_PARAMETERS = 1_429_880
PLAN_B_PARAMETERS = 3_961_592
PARAMETERS = {
    "a": PLAN_A_PARAMETERS,
    "b": PLAN_B_PARAMETERS,
    "b-gate": 4_093_112,
    "b-head": 6_852_392,
    "b-both": 6_983_912,
}
GATE_PARAMETERS = 13_152
HEAD_EXTRA_PARAMETERS = 2_890_800
STATE_KEYS = json.loads(
    (Path(__file__).parent / "fixtures" / "state_keys.json").read_text()
)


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


def test_the_plans_are_six_by_64_then_ten_by_128_with_the_trial_fixes_on_b() -> None:
    assert [(a.blocks, a.channels) for a in ARCHITECTURES.values()] == [
        (6, 64),
        *[(10, 128)] * 4,
    ]
    assert list(ARCHITECTURES) == ["a", "b", "b-gate", "b-head", "b-both"]
    assert [(a.gated, a.head_channels) for a in ARCHITECTURES.values()] == [
        (False, 8),
        (False, 8),
        (True, 8),
        (False, 32),
        (True, 32),
    ]
    assert PLANS == tuple(ARCHITECTURES)


@pytest.mark.parametrize("plan", list(PARAMETERS))
def test_every_plan_has_the_parameter_count_the_design_gives(plan: str) -> None:
    assert parameter_count(build(plan)) == PARAMETERS[plan]


def test_the_gate_costs_13152_a_block_and_the_wide_head_2890800() -> None:
    assert GATE_PARAMETERS * ARCHITECTURES["b"].blocks == (
        PARAMETERS["b-gate"] - PLAN_B_PARAMETERS
    )
    assert PARAMETERS["b-head"] - PLAN_B_PARAMETERS == HEAD_EXTRA_PARAMETERS
    assert PARAMETERS["b-both"] - PLAN_B_PARAMETERS == (
        10 * GATE_PARAMETERS + HEAD_EXTRA_PARAMETERS
    )
    assert parameter_count(RatingGate(128, 3 * EMBEDDING_SIZE)) == GATE_PARAMETERS


@pytest.mark.parametrize("plan", ["a", "b"])
def test_the_ungated_plans_keep_the_state_dict_names_shapes_and_types_they_had(
    plan: str,
) -> None:
    found = {
        key: [list(value.shape), str(value.dtype)]
        for key, value in build(plan).state_dict().items()
    }

    assert found == STATE_KEYS[plan]


def test_the_gate_adds_four_tensors_to_each_block_and_renames_nothing() -> None:
    old = set(STATE_KEYS["b"])
    found = set(build("b-gate").state_dict())

    assert found > old
    assert found - old == {
        f"blocks.{n}.gate.{layer}.{kind}"
        for n in range(10)
        for layer in ("reduce", "expand")
        for kind in ("weight", "bias")
    }


def test_the_wide_head_keeps_every_name_and_changes_only_the_head_shapes() -> None:
    ours = {k: list(v.shape) for k, v in build("b-head").state_dict().items()}
    old = {k: v[0] for k, v in STATE_KEYS["b"].items()}

    assert ours.keys() == old.keys()
    assert {k for k in ours if ours[k] != old[k]} == {
        "head.0.weight",
        "head.1.weight",
        "head.1.bias",
        "head.1.running_mean",
        "head.1.running_var",
        "head.4.weight",
    }
    assert ours["head.4.weight"] == [1880, 32 * 64]


def test_the_gate_scales_the_branch_through_a_sigmoid_and_adds_a_shift() -> None:
    gate = RatingGate(8, 18)
    torch.nn.init.zeros_(gate.expand.weight)
    torch.nn.init.zeros_(gate.expand.bias)
    gate.expand.bias.data[8:] = 1.5
    branch = torch.rand(2, 8, 8, 8)

    out = gate(branch, torch.rand(2, 18))

    assert torch.allclose(out, 0.5 * branch + 1.5)


def test_the_gate_reads_the_whole_board_and_the_rating_vector() -> None:
    torch.manual_seed(0)
    gate = RatingGate(8, 18)
    torch.nn.init.constant_(gate.reduce.weight, 0.1)
    torch.nn.init.zeros_(gate.reduce.bias)
    branch = torch.rand(1, 8, 8, 8)
    vectors = torch.rand(1, 18)
    moved = branch.clone()
    moved[:, :, 0, 0] += 1.0

    assert not torch.equal(gate(branch, vectors + 1.0), gate(branch, vectors))
    assert not torch.equal(
        gate(moved, vectors)[..., 3, 3], gate(branch, vectors)[..., 3, 3]
    )


def test_the_gated_plans_gate_every_block_and_the_others_none() -> None:
    boards = torch.rand(2, 18, 8, 8)
    buckets = torch.tensor([1, 4])
    classes = torch.tensor([0, 1])

    for plan, architecture in ARCHITECTURES.items():
        model = build(plan).eval()

        assert [b.gate is not None for b in model.blocks] == [architecture.gated] * (
            architecture.blocks
        )
        assert model(boards, buckets, buckets, classes).shape == (2, 1880)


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


def test_b_both_trains_a_step_under_half_precision_autocast_through_the_gates() -> None:
    torch.manual_seed(0)
    model = build("b-both").train()
    gates = [m for m in model.modules() if isinstance(m, RatingGate)]
    seen: list[torch.dtype] = []
    for gate in gates:
        gate.register_forward_hook(lambda _m, _i, out: seen.append(out.dtype))
    buckets = torch.randint(0, 11, (4,))

    with torch.autocast("cpu", torch.float16):
        logits = model(
            torch.rand(4, 18, 8, 8), buckets, buckets.flip(0), torch.tensor([0, 1] * 2)
        )
    loss = masked_cross_entropy(
        logits, torch.ones(4, 1880, dtype=torch.bool), torch.randint(0, 1880, (4,))
    )
    torch.autograd.backward(loss)

    assert len(gates) == 10 and seen == [torch.float16] * 10
    assert logits.dtype == torch.float16 and loss.dtype == torch.float32
    grads = {name: p.grad for name, p in model.named_parameters()}
    assert all(g is not None and torch.isfinite(g).all() for g in grads.values())
    gated = [g for name, g in grads.items() if ".gate." in name]
    assert len(gated) == 40
    assert all(
        g is not None and g.dtype == torch.float32 and g.abs().sum() > 0 for g in gated
    )
