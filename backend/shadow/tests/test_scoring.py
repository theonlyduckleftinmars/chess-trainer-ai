import math

import chess
import pytest
import torch

from app.maia_encoding import encode, mirror_move, top_moves, vocabulary
from shadow.export import FIRST_TRAINED, Game, parse_game
from shadow.maia2 import move_logits
from shadow.positions import build_positions, tower
from shadow.scoring import BATCH, evaluate, head
from tests.shadow_support import game_row, tiny_model


def games_of(*rows: dict[str, object]) -> list[Game]:
    parsed = [parse_game(row) for row in rows]
    assert all(game is not None for game in parsed)
    return [game for game in parsed if game is not None]


def test_the_tower_and_the_head_together_are_maia_2s_forward_pass() -> None:
    model = tiny_model()
    boards = torch.stack(
        [torch.from_numpy(encode(chess.Board()).planes) for _ in range(3)]
    )
    mine, theirs = torch.tensor([0, 5, 10]), torch.tensor([3, 3, 9])

    expected, _, _ = model(boards, mine, theirs)
    found = head(
        model,
        tower(model, boards),
        model.elo_embedding(mine),
        model.elo_embedding(theirs),
    )

    assert torch.allclose(found, expected, atol=1e-6)


def test_positions_are_the_users_moves_from_the_wanted_half_move() -> None:
    white, black = games_of(
        game_row(0, color="white", plies=30), game_row(1, color="black", plies=30)
    )

    mine = build_positions(tiny_model(), [white, black], FIRST_TRAINED)

    assert mine.half_move.tolist() == [*range(11, 31, 2), *range(12, 31, 2)]
    assert mine.game.tolist() == [0] * 10 + [1] * 10
    assert mine.self_bucket[0] == white.self_bucket
    assert mine.oppo_bucket[-1] == black.oppo_bucket
    assert mine.embs.shape[0] == mine.legal.shape[0] == len(mine) == 20
    assert len(build_positions(tiny_model(), [white], 1)) == 15


def test_the_played_move_is_a_legal_one_in_the_mirrored_view_for_black() -> None:
    (game,) = games_of(game_row(2, color="black", plies=30))
    positions = build_positions(tiny_model(), [game], FIRST_TRAINED)

    board, found = chess.Board(), []
    for half_move, uci in enumerate(game.moves, start=1):
        if half_move >= FIRST_TRAINED and half_move % 2 == 0:
            found.append(mirror_move(uci))
        board.push_uci(uci)
    names = [vocabulary()[n] for n in positions.played.tolist()]

    assert names == found
    assert positions.legal.gather(1, positions.played[:, None]).all()


@pytest.mark.parametrize("color", ["white", "black"])
def test_scores_are_the_apps_softmax_over_legal_moves_for_each_position(
    color: str,
) -> None:
    model = tiny_model()
    (game,) = games_of(game_row(3, color=color, plies=40))
    positions = build_positions(model, [game], FIRST_TRAINED)
    scores = evaluate(model, positions, model.elo_embedding(positions.self_bucket))

    board, number = chess.Board(), 0
    for half_move, uci in enumerate(game.moves, start=1):
        if half_move >= FIRST_TRAINED and half_move % 2 == (color == "white"):
            encoded = encode(board)
            logits = move_logits(
                model, encoded.planes, game.self_bucket, game.oppo_bucket
            )
            ranked = top_moves(encoded, logits, len(encoded.legal))
            assert scores.top1[number] == (ranked[0][0] == uci)
            assert scores.top3[number] == (uci in [m for m, _ in ranked[:3]])
            expected = -math.log(dict(ranked)[uci])
            assert scores.nll[number].item() == pytest.approx(expected, abs=1e-4)
            number += 1
        board.push_uci(uci)
    assert number == len(positions)


def test_more_positions_than_one_batch_are_scored_in_pieces() -> None:
    model = tiny_model()
    games = games_of(*(game_row(n, plies=70) for n in range(9)))
    positions = build_positions(model, games, FIRST_TRAINED)
    assert len(positions) > BATCH

    whole = evaluate(model, positions, model.elo_embedding(positions.self_bucket))
    first = evaluate(
        model,
        positions.take(slice(0, 10)),
        model.elo_embedding(positions.self_bucket[:10]),
    )

    assert torch.allclose(whole.nll[:10], first.nll, atol=1e-6)
    assert len(whole.nll) == len(positions)
