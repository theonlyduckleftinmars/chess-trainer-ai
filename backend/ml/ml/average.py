import torch
from torch import nn
from torch.optim.swa_utils import PARAM_LIST, AveragedModel, get_ema_multi_avg_fn


def averaged_copy(model: nn.Module, decay: float) -> AveragedModel:
    """An exponential moving average of the weights, from torch's `AveragedModel`.
    Batch norm's running mean and variance are averaged with the weights, so no
    recalibration pass is needed. Torch's EMA function would also average the integer
    step counters, which cuts them down to 1, so those are copied instead.
    """
    average = get_ema_multi_avg_fn(decay)  # type: ignore[no-untyped-call]

    def update(
        averaged: PARAM_LIST, current: PARAM_LIST, count: torch.Tensor | int
    ) -> None:
        if torch.is_floating_point(averaged[0]):
            average(averaged, current, count)
            return
        for old, new in zip(averaged, current, strict=True):
            old.copy_(new)

    return AveragedModel(model, multi_avg_fn=update, use_buffers=True)
