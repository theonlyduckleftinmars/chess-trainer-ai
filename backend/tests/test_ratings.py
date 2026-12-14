import json
import re
from pathlib import Path
from typing import Any

import pytest

from app.limits import MAX_RATING, MIN_RATING
from app.ratings import SiteRating, chesscom_ratings, lichess_ratings
from app.site_http import BadResponse

FIXTURES = Path(__file__).parent / "fixtures"
MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "supabase"
    / "migrations"
    / "20261211130000_account_ratings.sql"
)


def fixture(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((FIXTURES / name).read_text())
    return loaded


def lichess(**perfs: object) -> dict[str, Any]:
    return {"id": "someone", "perfs": perfs}


def chesscom(**modes: object) -> dict[str, Any]:
    return dict(modes)


def test_a_lichess_user_gives_the_five_time_controls_and_never_ultra_bullet() -> None:
    found = lichess_ratings(fixture("lichess_user.json"))

    assert found == [
        SiteRating("bullet", 2431, False),
        SiteRating("blitz", 2287, False),
        SiteRating("rapid", 1802, True),
        SiteRating("correspondence", 1650, True),
    ]


def test_a_lichess_time_control_with_no_games_is_skipped_whatever_its_rating() -> None:
    zero = {"games": 0, "rating": 1500, "rd": 500, "prog": 0, "prov": True}

    assert lichess_ratings(lichess(blitz=zero, rapid={**zero, "games": 1})) == [
        SiteRating("rapid", 1500, True)
    ]


def test_a_lichess_perf_without_a_games_count_is_not_trusted() -> None:
    assert lichess_ratings(lichess(blitz={"rating": 1500})) == []


def test_a_lichess_rating_that_is_not_provisional_says_nothing_about_it() -> None:
    assert lichess_ratings(lichess(blitz={"games": 5, "rating": 1500})) == [
        SiteRating("blitz", 1500, False)
    ]


@pytest.mark.parametrize("rating", [99, 0, -1, 3501, 10**9])
def test_a_lichess_rating_out_of_range_is_dropped_and_the_others_kept(
    rating: int,
) -> None:
    good = {"games": 5, "rating": 1500}

    found = lichess_ratings(
        lichess(blitz={"games": 5, "rating": rating}, rapid=good, bullet=good)
    )

    assert found == [
        SiteRating("bullet", 1500, False),
        SiteRating("rapid", 1500, False),
    ]


@pytest.mark.parametrize("rating", [100, 3500])
def test_the_limits_themselves_are_kept(rating: int) -> None:
    assert lichess_ratings(lichess(blitz={"games": 1, "rating": rating})) == [
        SiteRating("blitz", rating, False)
    ]
    assert chesscom_ratings(chesscom(chess_blitz={"last": {"rating": rating}})) == [
        SiteRating("blitz", rating, False)
    ]


@pytest.mark.parametrize(
    "perf",
    [
        None,
        5,
        "1500",
        [],
        {},
        {"games": 5},
        {"games": 5, "rating": "1500"},
        {"games": 5, "rating": 1500.5},
        {"games": 5, "rating": 1500.0},
        {"games": 5, "rating": True},
        {"games": 5, "rating": None},
        {"games": "5", "rating": 1500},
        {"games": True, "rating": 1500},
        {"games": -1, "rating": 1500},
        {"games": 5, "rating": 1500, "prov": "yes"},
        {"games": 5, "rating": 1500, "prov": 1},
    ],
)
def test_a_lichess_perf_of_the_wrong_shape_is_dropped(perf: object) -> None:
    assert lichess_ratings(lichess(blitz=perf, rapid={"games": 5, "rating": 1400})) == [
        SiteRating("rapid", 1400, False)
    ]


@pytest.mark.parametrize(
    "payload",
    [None, [], "text", 5, {}, {"perfs": None}, {"perfs": []}, {"perfs": "x"}],
)
def test_a_lichess_payload_of_the_wrong_shape_is_a_bad_response(
    payload: object,
) -> None:
    with pytest.raises(BadResponse):
        lichess_ratings(payload)


def test_chess_com_stats_give_four_time_controls_and_daily_is_correspondence() -> None:
    found = chesscom_ratings(fixture("chesscom_stats.json"))

    assert found == [
        SiteRating("bullet", 1511, False),
        SiteRating("blitz", 1604, False),
        SiteRating("rapid", 1688, False),
        SiteRating("correspondence", 1456, False),
    ]


def test_chess_com_960_and_every_other_entry_are_ignored() -> None:
    other = {"last": {"rating": 1300}}

    assert chesscom_ratings(chesscom(chess960_daily=other, tactics=other, fide=1)) == []


def test_chess_com_gives_the_last_rating_and_not_the_best() -> None:
    mode = {"last": {"rating": 1200}, "best": {"rating": 1900}}

    assert chesscom_ratings(chesscom(chess_rapid=mode)) == [
        SiteRating("rapid", 1200, False)
    ]


@pytest.mark.parametrize("rating", [99, 0, -5, 3501, 10**9])
def test_a_chess_com_rating_out_of_range_is_dropped_and_the_others_kept(
    rating: int,
) -> None:
    found = chesscom_ratings(
        chesscom(
            chess_blitz={"last": {"rating": rating}},
            chess_rapid={"last": {"rating": 1400}},
        )
    )

    assert found == [SiteRating("rapid", 1400, False)]


@pytest.mark.parametrize(
    "mode",
    [
        None,
        5,
        [],
        {},
        {"best": {"rating": 1500}},
        {"last": None},
        {"last": []},
        {"last": {}},
        {"last": {"rating": "1500"}},
        {"last": {"rating": 1500.5}},
        {"last": {"rating": True}},
        {"last": {"rating": None}},
    ],
)
def test_a_chess_com_mode_of_the_wrong_shape_is_dropped(mode: object) -> None:
    found = chesscom_ratings(
        chesscom(chess_blitz=mode, chess_rapid={"last": {"rating": 1400}})
    )

    assert found == [SiteRating("rapid", 1400, False)]


@pytest.mark.parametrize("payload", [None, [], "text", 5])
def test_a_chess_com_payload_that_is_not_an_object_is_a_bad_response(
    payload: object,
) -> None:
    with pytest.raises(BadResponse):
        chesscom_ratings(payload)


def test_a_chess_com_player_with_no_rated_games_has_no_ratings() -> None:
    assert chesscom_ratings({}) == []


def test_the_rating_bounds_are_the_databases() -> None:
    [(low, high)] = re.findall(
        r"check \(rating between (\d+) and (\d+)\)", MIGRATION.read_text()
    )

    assert (int(low), int(high)) == (MIN_RATING, MAX_RATING)
