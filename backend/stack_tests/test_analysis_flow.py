"""A real API, a real analysis worker, the real Stockfish and the real database."""

import time
from collections.abc import Iterator

import pytest
from redis import Redis
from sqlalchemy import Engine

from app.engine import evaluate_game
from app.evals import EVALS
from app.human_moves import HUMAN_MOVES
from app.judging import HIGH, judge
from app.maia import UNTRAINED_HALF_MOVES
from app.maia_files import NAMES, model_path
from stack_tests.api import ApiProcess, WorkerProcess
from stack_tests.conftest import worker_env
from stack_tests.people import Person, call, wipe
from stack_tests.review_helpers import (
    FOOLS_EVALS,
    FOOLS_MATE,
    add_game,
    descendants,
    list_games,
    read_game,
    reviews_of,
    start_review,
    wait_for_review,
    wait_for_status,
)
from stack_tests.sync_helpers import forget_reviews
from tests.benchmark import games

pytestmark = pytest.mark.usefixtures("clean_limits")
THREEFOLD = " ".join(["g1f3 g8f6 f3g1 f6g8"] * 2)


@pytest.fixture(scope="module")
def analysis_worker(database_url: str, redis_url: str) -> Iterator[WorkerProcess]:
    with WorkerProcess(worker_env(database_url, redis_url), queue="analysis") as worker:
        yield worker


@pytest.fixture(autouse=True)
def clean(
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
    analysis_worker: WorkerProcess,
) -> Iterator[None]:
    def clean_up() -> None:
        forget_reviews(redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    yield
    clean_up()


def wait_until_idle(worker: WorkerProcess) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if not descendants(worker.pid):
            return
        time.sleep(0.2)
    raise AssertionError("The worker still has a job or an engine running")


def test_a_real_review_of_a_short_game_is_saved_judged_and_explained(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    analysis_worker: WorkerProcess,
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)

    started = start_review(api, person_a, game_id)
    done = wait_for_review(api, person_a, game_id)

    assert started.status_code == 202
    assert (done["analysis_status"], done["analysis_error"]) == ("done", None)
    assert done["win_chances"] == [52.6, 43.5, 43.8, 2.5, 2.5]
    [flagged] = done["flagged"]
    assert (flagged["half_move"], flagged["move"], flagged["best_move"]) == (
        3,
        "g2g4",
        "b1c3",
    )
    assert flagged["severity"] == "blunder"
    assert flagged["explanation"] == (
        "This move lets your opponent give checkmate next move. Better was Nc3."
    )
    [review] = reviews_of(admin_engine, game_id)
    assert (review["engine"], review["node_limit"]) == ("Stockfish 19", 250_000)
    assert review["evals"] == FOOLS_EVALS
    assert review["evals"] == [
        p.model_dump(exclude_none=True)
        for p in evaluate_game(FOOLS_MATE.split(), drawn=False)
    ]
    assert "Traceback" not in analysis_worker.output()
    assert str(person_a.user_id) not in analysis_worker.output()


@pytest.mark.parametrize(
    ("result", "ending"), [("draw", {"end": "draw"}), ("win", None)]
)
def test_a_game_ending_on_a_threefold_repetition_is_a_draw_only_if_the_site_said_so(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    analysis_worker: WorkerProcess,
    result: str,
    ending: dict[str, str] | None,
) -> None:
    game_id = add_game(admin_engine, person_a.user_id, moves=THREEFOLD, result=result)

    start_review(api, person_a, game_id)
    wait_for_review(api, person_a, game_id)

    [review] = reviews_of(admin_engine, game_id)
    assert len(review["evals"]) == len(THREEFOLD.split()) + 1
    assert not any("end" in position for position in review["evals"][:-1])
    if ending is None:
        assert "end" not in review["evals"][-1]
    else:
        assert review["evals"][-1] == ending


def test_no_engine_or_job_process_is_left_after_a_review(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    analysis_worker: WorkerProcess,
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)

    start_review(api, person_a, game_id)
    wait_for_review(api, person_a, game_id)

    wait_until_idle(analysis_worker)


def test_the_list_shows_the_counts_and_a_done_game_cannot_be_reviewed_again(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)
    start_review(api, person_a, game_id)
    wait_for_review(api, person_a, game_id)

    [listed] = list_games(api, person_a).json()["data"]
    again = start_review(api, person_a, game_id)

    assert listed["counts"] == {"inaccuracy": 0, "mistake": 0, "blunder": 1}
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "already_reviewed"


def test_a_game_played_as_black_is_judged_from_blacks_side(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    game_id = add_game(admin_engine, person_a.user_id, user_color="black")

    start_review(api, person_a, game_id)
    done = wait_for_review(api, person_a, game_id)

    assert done["analysis_status"] == "done"
    assert done["flagged"] == []
    assert done["win_chances"] == [47.4, 56.5, 56.2, 97.5, 97.5]


def test_each_user_gets_a_review_of_their_own_game_and_never_sees_the_others(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
) -> None:
    mine = add_game(admin_engine, person_a.user_id)
    theirs = add_game(admin_engine, person_b.user_id)

    start_review(api, person_a, mine)
    start_review(api, person_b, theirs)
    wait_for_review(api, person_a, mine)
    wait_for_review(api, person_b, theirs)

    assert reviews_of(admin_engine, mine)[0]["user_id"] == person_a.user_id
    assert reviews_of(admin_engine, theirs)[0]["user_id"] == person_b.user_id
    assert call(api, "GET", f"/games/{theirs}", person_a.token).status_code == 404
    assert call(api, "GET", f"/games/{mine}", person_b.token).status_code == 404
    assert read_game(api, person_a, mine)["id"] == str(mine)


@pytest.mark.skipif(
    not all(model_path(name).is_file() for name in NAMES),
    reason="needs the Maia-2 models in backend/models",
)
def test_a_real_review_stores_maias_lines_for_the_flagged_moves_after_the_tenth(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    analysis_worker: WorkerProcess,
) -> None:
    game = max(games(), key=lambda g: len(judge(g.evals, g.moves, "white", HIGH)))
    game_id = add_game(
        admin_engine,
        person_a.user_id,
        moves=" ".join(game.moves),
        time_class="blitz",
        user_color="white",
    )

    start_review(api, person_a, game_id)
    assert wait_for_status(admin_engine, game_id, seconds=240) == "done"

    [review] = reviews_of(admin_engine, game_id)
    evals = EVALS.validate_python(review["evals"])
    flagged = [f.half_move for f in judge(evals, game.moves, "white", HIGH)]
    expected = [ply for ply in flagged if ply > UNTRAINED_HALF_MOVES]
    lines = HUMAN_MOVES.validate_python(review["human_moves"])
    assert [line.ply for line in lines] == expected
    assert expected
    assert all(len(line.buckets) == 11 for line in lines)
    assert "Traceback" not in analysis_worker.output()


def test_a_real_review_always_stores_a_list_of_lines_never_null(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    analysis_worker: WorkerProcess,
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)

    start_review(api, person_a, game_id)
    wait_for_review(api, person_a, game_id)

    [review] = reviews_of(admin_engine, game_id)
    assert review["human_moves"] == []
    assert read_game(api, person_a, game_id)["review_outdated"] is False
