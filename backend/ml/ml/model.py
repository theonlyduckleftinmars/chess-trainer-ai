from dataclasses import dataclass

import torch
from torch import nn

from app.judging import MAIA_BUCKETS
from app.maia_encoding import PLANES, VOCABULARY_SIZE
from ml.settings import TIME_CLASSES

HEAD_CHANNELS = 8
BOARD_SQUARES = 64


@dataclass(frozen=True)
class Architecture:
    blocks: int
    channels: int


ARCHITECTURES = {"a": Architecture(6, 64), "b": Architecture(10, 128)}


def _conv(inputs: int, outputs: int, size: int) -> nn.Conv2d:
    return nn.Conv2d(inputs, outputs, size, padding=size // 2, bias=False)


class Block(nn.Module):
    def __init__(self, channels: int) -> None:
        super().__init__()
        self.body = nn.Sequential(
            _conv(channels, channels, 3),
            nn.BatchNorm2d(channels),
            nn.ReLU(),
            _conv(channels, channels, 3),
            nn.BatchNorm2d(channels),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.relu(x + self.body(x))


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
        self.blocks = nn.Sequential(
            *(Block(channels) for _ in range(architecture.blocks))
        )
        self.head = nn.Sequential(
            _conv(channels, HEAD_CHANNELS, 1),
            nn.BatchNorm2d(HEAD_CHANNELS),
            nn.ReLU(),
            nn.Flatten(),
            nn.Linear(HEAD_CHANNELS * BOARD_SQUARES, VOCABULARY_SIZE),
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
        body = self.blocks(self.stem(torch.cat([boards, planes], dim=1)))
        logits: torch.Tensor = self.head(body)
        return logits


def parameter_count(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())
