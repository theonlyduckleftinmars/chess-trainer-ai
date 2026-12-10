from dataclasses import dataclass

import torch
from torch import nn

from app.judging import MAIA_BUCKETS
from app.maia_encoding import PLANES, VOCABULARY_SIZE
from ml.settings import TIME_CLASSES

HEAD_CHANNELS = 8
WIDE_HEAD_CHANNELS = 32
GATE_REDUCTION = 4
BOARD_SQUARES = 64


@dataclass(frozen=True)
class Architecture:
    blocks: int
    channels: int
    gated: bool = False
    head_channels: int = HEAD_CHANNELS


ARCHITECTURES = {
    "a": Architecture(6, 64),
    "b": Architecture(10, 128),
    "b-gate": Architecture(10, 128, gated=True),
    "b-head": Architecture(10, 128, head_channels=WIDE_HEAD_CHANNELS),
    "b-both": Architecture(10, 128, gated=True, head_channels=WIDE_HEAD_CHANNELS),
}


def _conv(inputs: int, outputs: int, size: int) -> nn.Conv2d:
    return nn.Conv2d(inputs, outputs, size, padding=size // 2, bias=False)


class RatingGate(nn.Module):
    """Squeeze-and-excitation (Hu et al., 2018) on a block's residual branch. The
    squeezed channels are joined with the rating and time class vector, and the small
    net gives each channel a scale through a sigmoid and a shift.
    """

    def __init__(self, channels: int, vector_size: int) -> None:
        super().__init__()
        self.reduce = nn.Linear(channels + vector_size, channels // GATE_REDUCTION)
        self.expand = nn.Linear(channels // GATE_REDUCTION, 2 * channels)

    def forward(self, branch: torch.Tensor, vectors: torch.Tensor) -> torch.Tensor:
        squeezed = torch.cat([branch.mean(dim=(2, 3)), vectors], dim=1)
        excited: torch.Tensor = self.expand(torch.relu(self.reduce(squeezed)))
        scale, shift = excited.chunk(2, dim=1)
        return torch.sigmoid(scale)[:, :, None, None] * branch + shift[:, :, None, None]


class Block(nn.Module):
    def __init__(self, channels: int, vector_size: int, gated: bool) -> None:
        super().__init__()
        self.body = nn.Sequential(
            _conv(channels, channels, 3),
            nn.BatchNorm2d(channels),
            nn.ReLU(),
            _conv(channels, channels, 3),
            nn.BatchNorm2d(channels),
        )
        self.gate = RatingGate(channels, vector_size) if gated else None

    def forward(self, x: torch.Tensor, vectors: torch.Tensor) -> torch.Tensor:
        branch = self.body(x)
        if self.gate is not None:
            branch = self.gate(branch, vectors)
        return torch.relu(x + branch)


class MoveNet(nn.Module):
    """Maia-2's input and output: 18 planes seen from the side to move, and one logit
    for each of the 1,880 moves. The mover's bucket, the opponent's bucket and the time
    class enter as learned vectors, spread over the board as extra planes.
    """

    def __init__(self, architecture: Architecture, embedding_size: int) -> None:
        super().__init__()
        channels = architecture.channels
        self.elo_self = nn.Embedding(MAIA_BUCKETS, embedding_size)
        self.elo_oppo = nn.Embedding(MAIA_BUCKETS, embedding_size)
        self.time_class = nn.Embedding(len(TIME_CLASSES), embedding_size)
        self.stem = nn.Sequential(
            _conv(PLANES + 3 * embedding_size, channels, 3),
            nn.BatchNorm2d(channels),
            nn.ReLU(),
        )
        self.blocks = nn.ModuleList(
            Block(channels, 3 * embedding_size, architecture.gated)
            for _ in range(architecture.blocks)
        )
        squeezed = architecture.head_channels
        self.head = nn.Sequential(
            _conv(channels, squeezed, 1),
            nn.BatchNorm2d(squeezed),
            nn.ReLU(),
            nn.Flatten(),
            nn.Linear(squeezed * BOARD_SQUARES, VOCABULARY_SIZE),
        )

    def forward(
        self,
        boards: torch.Tensor,
        elo_self: torch.Tensor,
        elo_oppo: torch.Tensor,
        time_class: torch.Tensor,
    ) -> torch.Tensor:
        vectors = torch.cat(
            [
                self.elo_self(elo_self),
                self.elo_oppo(elo_oppo),
                self.time_class(time_class),
            ],
            dim=1,
        )
        planes = vectors[:, :, None, None].expand(-1, -1, *boards.shape[2:])
        body = self.stem(torch.cat([boards, planes], dim=1))
        for block in self.blocks:
            body = block(body, vectors)
        logits: torch.Tensor = self.head(body)
        return logits


def parameter_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())
