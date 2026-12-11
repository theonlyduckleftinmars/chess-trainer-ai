import dataclasses
import math

import chess
import pytest
import torch

from app.maia_encoding import encode, top_moves
from shadow import fit
from shadow.export import FIRST_TRAINED, parse_game
from shadow.maia2 import move_logits
from shadow.maia2_model import MAIA2Model
from shadow.positions import Positions, build_positions
from shadow.scoring import log_probs
from tests.shadow_support import game_row, sensitive_model


def positions_of(model: MAIA2Model, first: int, count: int) -> Positions:
    games = [
        parse_game(game_row(n, plies=50, color="white" if n % 2 else "black"))
        for n in range(first, first + count)
    ]
    return build_positions(model, [g for g in games if g], FIRST_TRAINED)


def relabelled(
    model: MAIA2Model, positions: Positions, vector: torch.Tensor
) -> Positions:
    with torch.no_grad():
        best = log_probs(model, positions, vector.expand(len(positions), -1))
    return dataclasses.replace(positions, played=best.argmax(dim=-1))


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fit, "E_MIN_UPDATES", 20)
    monkeypatch.setattr(fit, "E_MAX_UPDATES", 60)
    monkeypatch.setattr(fit, "E_CHECK_EVERY", 10)
    monkeypatch.setattr(fit, "E_PATIENCE", 20)


def test_r_is_the_group_that_maias_own_forward_pass_scores_lowest() -> None:
    model = sensitive_model()
    games = [parse_game(game_row(n, plies=36, color="white")) for n in range(3)]
    train = build_positions(model, [g for g in games if g], FIRST_TRAINED)

    losses = []
    for group in range(11):
        total = 0.0
        for game in games:
            assert game is not None
            board = chess.Board()
            for half_move, uci in enumerate(game.moves, start=1):
                if half_move >= FIRST_TRAINED and half_move % 2 == 1:
                    encoded = encode(board)
                    logits = move_logits(model, encoded.planes, group, game.oppo_bucket)
                    chances = dict(top_moves(encoded, logits, len(encoded.legal)))
                    total -= math.log(chances[uci])
                board.push_uci(uci)
        losses.append(total / len(train))

    assert fit.pick_group(model, train) == losses.index(min(losses))
    assert len(set(round(x, 3) for x in losses)) > 1


def test_r_takes_the_lowest_group_when_every_group_ties() -> None:
    model = sensitive_model()
    with torch.no_grad():
        model.elo_embedding.weight[:] = model.elo_embedding.weight[7].clone()

    assert fit.pick_group(model, positions_of(model, 0, 3)) == 0


def test_e_learns_a_vector_that_predicts_better_on_inner_validation(
    quick: None,
) -> None:
    model = sensitive_model()
    start = fit.group_rows(model)[5]
    target = start + torch.randn_like(start)
    train = relabelled(model, positions_of(model, 0, 30), target)
    inner = relabelled(model, positions_of(model, 30, 10), target)

    learned = fit.learn_embedding(model, train, inner, start)

    before = fit.mean_nll(model, inner, start.expand(len(inner), -1))
    assert learned.inner_nll < before - 0.005
    assert fit.mean_nll(
        model, inner, learned.vector.expand(len(inner), -1)
    ) == pytest.approx(learned.inner_nll)
    assert not torch.equal(learned.vector, start)
    assert 0 < learned.best_update <= learned.updates <= 60


def test_e_keeps_the_start_when_nothing_beats_it_and_stops_after_the_patience(
    quick: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit, "E_LEARNING_RATE", 0.0)
    model = sensitive_model()
    start = fit.group_rows(model)[2]

    learned = fit.learn_embedding(
        model, positions_of(model, 0, 8), positions_of(model, 8, 4), start
    )

    assert torch.equal(learned.vector, start)
    assert (learned.best_update, learned.updates) == (0, 20)


def test_e_never_stops_before_the_minimum_and_never_runs_past_the_maximum(
    quick: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fit, "E_LEARNING_RATE", 0.0)
    monkeypatch.setattr(fit, "E_PATIENCE", 10)
    monkeypatch.setattr(fit, "E_MIN_UPDATES", 40)
    model = sensitive_model()
    train, inner = positions_of(model, 0, 8), positions_of(model, 8, 4)

    assert (
        fit.learn_embedding(model, train, inner, fit.group_rows(model)[0]).updates == 40
    )

    monkeypatch.setattr(fit, "E_PATIENCE", 1000)
    assert (
        fit.learn_embedding(model, train, inner, fit.group_rows(model)[0]).updates == 60
    )


def test_e_is_the_same_on_every_run(quick: None) -> None:
    model = sensitive_model()
    train, inner = positions_of(model, 0, 12), positions_of(model, 12, 4)
    start = fit.group_rows(model)[3]

    first = fit.learn_embedding(model, train, inner, start)
    second = fit.learn_embedding(model, train, inner, start)

    assert torch.equal(first.vector, second.vector)


def test_a_stronger_pull_keeps_the_vector_nearer_its_start(
    quick: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = sensitive_model()
    start = fit.group_rows(model)[5]
    target = start + torch.randn_like(start)
    train = relabelled(model, positions_of(model, 0, 30), target)
    inner = relabelled(model, positions_of(model, 30, 10), target)

    free = fit.learn_embedding(model, train, inner, start)
    monkeypatch.setattr(fit, "E_PULL", 5.0)
    pulled = fit.learn_embedding(model, train, inner, start)

    assert (pulled.vector - start).norm() < (free.vector - start).norm()
