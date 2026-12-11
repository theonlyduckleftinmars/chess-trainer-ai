import functools
from collections.abc import Sequence
from dataclasses import dataclass, fields

import chess
import numpy as np
import torch
from torch import Tensor

from app.maia_encoding import VOCABULARY_SIZE, encode, mirror_move, vocabulary
from shadow.export import Game
from shadow.maia2_model import MAIA2Model

TOWER_BATCH = 128


@dataclass(frozen=True)
class Positions:
    """The user's moves, each with what the rating-blind tower made of the board, so
    the rest of Maia-2 can be run again for any rating without redoing the tower.
    """

    embs: Tensor
    legal: Tensor
    played: Tensor
    self_bucket: Tensor
    oppo_bucket: Tensor
    game: Tensor
    half_move: Tensor

    def __len__(self) -> int:
        return len(self.played)

    def take(self, index: Tensor | slice) -> "Positions":
        return Positions(**{f.name: getattr(self, f.name)[index] for f in fields(self)})


@functools.cache
def _move_numbers() -> dict[str, int]:
    return {move: number for number, move in enumerate(vocabulary())}


@torch.no_grad()
def tower(model: MAIA2Model, planes: Tensor) -> Tensor:
    embs = model.chess_cnn(planes.view(len(planes), model.cfg.input_channels, 8, 8))
    return embs.view(len(planes), embs.size(1), 64)  # type: ignore[no-any-return]


def build_positions(
    model: MAIA2Model, games: Sequence[Game], first_half_move: int
) -> Positions:
    planes, legal, played, meta = [], [], [], []
    numbers = _move_numbers()
    for number, game in enumerate(games):
        board, mine = chess.Board(), set(game.user_half_moves(first_half_move))
        for half_move, uci in enumerate(game.moves, start=1):
            if half_move in mine:
                encoded = encode(board)
                mask = np.zeros(VOCABULARY_SIZE, dtype=np.bool_)
                mask[encoded.legal] = True
                planes.append(encoded.planes)
                legal.append(mask)
                played.append(numbers[mirror_move(uci) if encoded.mirrored else uci])
                meta.append((game.self_bucket, game.oppo_bucket, number, half_move))
            board.push_uci(uci)
    boards = torch.from_numpy(np.stack(planes))
    columns = torch.tensor(meta, dtype=torch.long).unbind(dim=1)
    return Positions(
        torch.cat(
            [
                tower(model, boards[i : i + TOWER_BATCH])
                for i in range(0, len(boards), TOWER_BATCH)
            ]
        ),
        torch.from_numpy(np.stack(legal)),
        torch.tensor(played, dtype=torch.long),
        *columns,
    )
