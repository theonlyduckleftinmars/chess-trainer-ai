import numpy as np

from ml.subsample import SEED, STOCKFISH_PER_CELL, cells_of, pick

CLASSES = ["blitz", "rapid"] * 30
RATINGS = [1050, 1050, 1250, 1250, 2600, 2600] * 10


def test_a_cell_is_the_time_class_and_the_movers_rating_group() -> None:
    cells = cells_of(["blitz", "rapid", "rapid", "blitz"], [800, 800, 2600, 1250])

    assert cells.tolist() == [0, 11, 21, 2]


def test_the_same_data_gives_the_same_rows_whatever_ran_in_between() -> None:
    cells = cells_of(CLASSES, RATINGS)

    first = pick(cells, 5, 2)
    np.random.default_rng(0).random(10)
    second = pick(cells.copy(), 5, 2)

    assert first.rows.tolist() == second.rows.tolist()
    assert first.stockfish.tolist() == second.stockfish.tolist()
    assert SEED == 20_261_210


def test_every_cell_gets_its_own_share_and_small_cells_give_all_they_have() -> None:
    cells = cells_of(["blitz"] * 7 + ["rapid"] * 2, [1050] * 9)

    picks = pick(cells, 3, 2)

    assert np.bincount(cells[picks.rows]).nonzero()[0].tolist() == [0, 11]
    assert (cells[picks.rows] == 0).sum() == 3
    assert (cells[picks.rows] == 11).sum() == 2


def test_a_smaller_subsample_is_a_prefix_of_a_larger_one() -> None:
    cells = cells_of(CLASSES, RATINGS)

    small = pick(cells, 2, 1).rows
    large = pick(cells, 4, 1).rows

    assert set(small.tolist()) <= set(large.tolist())


def test_the_stockfish_rows_are_among_the_scored_ones_and_limited_per_cell() -> None:
    cells = cells_of(CLASSES, RATINGS)

    picks = pick(cells, 5, 2)

    assert picks.rows.tolist() == sorted(picks.rows.tolist())
    for cell in np.unique(cells):
        assert (picks.stockfish & (cells[picks.rows] == cell)).sum() == 2


def test_with_fewer_rows_than_the_stockfish_share_it_plays_every_scored_row() -> None:
    cells = cells_of(["blitz"] * 4, [1050] * 4)

    picks = pick(cells, 3, 10)

    assert picks.stockfish.all() and len(picks.rows) == 3


def test_no_limit_means_every_row_and_no_rows_means_no_picks() -> None:
    cells = cells_of(CLASSES, RATINGS)

    assert pick(cells, None, 1).rows.tolist() == list(range(60))
    empty = pick(np.zeros(0, np.int64), 5, 2)
    assert len(empty.rows) == 0 and len(empty.stockfish) == 0


def test_stockfish_plays_500_positions_in_each_of_the_22_cells() -> None:
    assert STOCKFISH_PER_CELL == 500
    assert STOCKFISH_PER_CELL * 2 * 11 == 11_000
