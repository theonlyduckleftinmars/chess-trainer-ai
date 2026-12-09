"""A real API, a real analysis worker and the real database, with a stand-in engine
that a test can hold in the middle of a search by creating the gate file. Reviews that
are cut short must stop quietly, keep nothing and leave no engine running.
"""

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import UUID

import pytest
from redis import Redis
from sqlalchemy import Engine, text

from app.jobs import RqAnalysisQueue, analysis_queue
from stack_tests.api import ApiProcess, WorkerProcess
from stack_tests.conftest import worker_env
from stack_tests.leftovers import holders
from stack_tests.people import Person, call, count, wipe
from stack_tests.review_helpers import (
    FOOLS_MATE,
    add_game,
    descendants,
    game_row,
    is_alive,
    read_game,
    reviews_of,
    set_game,
    start_review,
    wait_for_review,
)
from stack_tests.sync_helpers import forget_reviews
from tests.fake_install import LOGS, Installed, install_fake

pytestmark = pytest.mark.usefixtures("clean_limits")
WAIT_SECONDS = 30.0


@pytest.fixture(scope="module")
def engine_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("stand-in-engine")


@pytest.fixture(scope="module")
def analysis_worker(
    database_url: str, redis_url: str, engine_dir: Path, gate: Path
) -> Iterator[WorkerProcess]:
    env = {
        **worker_env(database_url, redis_url),
        "STOCKFISH_PATH": str(install_fake(engine_dir, gate=str(gate)).path),
    }
    with WorkerProcess(env, queue="analysis") as worker:
        yield worker


@pytest.fixture(autouse=True)
def clean(
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
    analysis_worker: WorkerProcess,
    engine_dir: Path,
    gate: Path,
) -> Iterator[None]:
    def clean_up() -> None:
        gate.unlink(missing_ok=True)
        forget_reviews(redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    for log in LOGS:
        (engine_dir / f"{log}.log").unlink(missing_ok=True)
    install_fake(engine_dir, gate=str(gate))
    yield
    clean_up()
    wait_until_idle(analysis_worker, redis_client)


@pytest.fixture
def stand_in(engine_dir: Path) -> Installed:
    return Installed(engine_dir, engine_dir / "stockfish")


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.2)
    raise AssertionError("Timed out waiting")


def searching(stand_in: Installed) -> bool:
    return any(line.startswith("go") for line in stand_in.lines("commands"))


def idle(worker: WorkerProcess, redis_client: Redis) -> bool:
    queue = analysis_queue(redis_client)
    return (
        not descendants(worker.pid)
        and queue.count == 0
        and queue.started_job_registry.count == 0
    )


def wait_until_idle(worker: WorkerProcess, redis_client: Redis) -> None:
    # A job leaves the queue a moment before its process starts, so look twice
    wait_until(lambda: idle(worker, redis_client))
    time.sleep(0.5)
    assert idle(worker, redis_client)


def hold_a_review(
    api: ApiProcess,
    admin_engine: Engine,
    person: Person,
    gate: Path,
    stand_in: Installed,
) -> str:
    game_id = str(add_game(admin_engine, person.user_id))
    gate.touch()
    assert start_review(api, person, game_id).status_code == 202
    wait_until(lambda: searching(stand_in))
    assert game_row(admin_engine, game_id)["analysis_status"] == "running"
    return game_id


def failed_jobs(redis_client: Redis) -> int:
    return int(redis_client.zcard("rq:failed:analysis"))


def test_a_review_through_the_stand_in_engine_is_saved_and_the_engine_is_gone(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    analysis_worker: WorkerProcess,
    redis_client: Redis,
    stand_in: Installed,
) -> None:
    game_id = add_game(admin_engine, person_a.user_id)

    start_review(api, person_a, game_id)
    done = wait_for_review(api, person_a, game_id)

    assert done["analysis_status"] == "done"
    assert len(done["win_chances"]) == len(FOOLS_MATE.split()) + 1
    [review] = reviews_of(admin_engine, game_id)
    assert (review["engine"], review["node_limit"]) == ("Stockfish 19", 250_000)
    wait_until_idle(analysis_worker, redis_client)
    assert len(stand_in.pids()) == 1
    assert not is_alive(stand_in.pids()[0])


def test_no_database_transaction_is_open_while_the_engine_runs(
    api: ApiProcess,
    admin_engine: Engine,
    gate: Path,
    person_a: Person,
    stand_in: Installed,
) -> None:
    hold_a_review(api, admin_engine, person_a, gate, stand_in)

    with admin_engine.connect() as connection:
        open_transactions = connection.execute(
            text(
                "select count(*) from pg_stat_activity "
                "where usename = 'app_api' and state like 'idle in transaction%'"
            )
        ).scalar_one()

    assert open_transactions == 0


def test_unlinking_the_account_in_the_middle_of_a_review_stops_quietly(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    gate: Path,
    person_a: Person,
    stand_in: Installed,
) -> None:
    before = failed_jobs(redis_client)
    game_id = hold_a_review(api, admin_engine, person_a, gate, stand_in)

    unlinked = call(api, "DELETE", "/chess-accounts/chesscom", person_a.token)
    gate.unlink()
    wait_until_idle(analysis_worker, redis_client)

    assert unlinked.status_code == 200
    assert game_row(admin_engine, game_id) is None
    assert reviews_of(admin_engine, game_id) == []
    assert count(admin_engine, "analyses", person_a.user_id) == 0
    assert failed_jobs(redis_client) == before
    assert "Traceback" not in analysis_worker.output()
    assert not is_alive(stand_in.pids()[0])


def test_deleting_the_account_in_the_middle_of_a_review_stops_quietly(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    gate: Path,
    new_person: Callable[[], Person],
    stand_in: Installed,
) -> None:
    leaving = new_person()
    before = failed_jobs(redis_client)
    game_id = hold_a_review(api, admin_engine, leaving, gate, stand_in)

    with admin_engine.begin() as connection:
        connection.execute(
            text("delete from auth.users where id = :id"), {"id": leaving.user_id}
        )
    gate.unlink()
    wait_until_idle(analysis_worker, redis_client)

    assert game_row(admin_engine, game_id) is None
    assert reviews_of(admin_engine, game_id) == []
    assert failed_jobs(redis_client) == before
    assert "Traceback" not in analysis_worker.output()
    assert not is_alive(stand_in.pids()[0])
    assert call(api, "GET", f"/games/{game_id}", leaving.token).status_code in {
        401,
        404,
    }


def test_deleting_the_account_through_the_api_in_the_middle_of_a_review_leaves_nothing(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    gate: Path,
    new_person: Callable[[], Person],
    stand_in: Installed,
) -> None:
    leaving = new_person()
    before = failed_jobs(redis_client)
    game_id = hold_a_review(api, admin_engine, leaving, gate, stand_in)

    deleted = call(api, "DELETE", "/account", leaving.token)
    gate.unlink()
    wait_until_idle(analysis_worker, redis_client)

    assert deleted.status_code == 200
    assert game_row(admin_engine, game_id) is None
    assert reviews_of(admin_engine, game_id) == []
    assert holders(admin_engine, leaving.user_id, leaving.email) == set()
    assert failed_jobs(redis_client) == before
    assert "Traceback" not in analysis_worker.output()
    assert not is_alive(stand_in.pids()[0])


def test_a_review_failed_meanwhile_stores_nothing_and_keeps_its_row(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    gate: Path,
    person_a: Person,
    stand_in: Installed,
) -> None:
    game_id = hold_a_review(api, admin_engine, person_a, gate, stand_in)
    set_game(
        admin_engine,
        game_id,
        analysis_status="failed",
        analysis_error="analysis_timed_out",
    )

    gate.unlink()
    wait_until_idle(analysis_worker, redis_client)

    row = game_row(admin_engine, game_id)
    assert (row["analysis_status"], row["analysis_error"]) == (
        "failed",
        "analysis_timed_out",
    )
    assert reviews_of(admin_engine, game_id) == []
    assert "Traceback" not in analysis_worker.output()


def test_two_jobs_for_one_game_run_one_engine_and_save_one_review(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    gate: Path,
    person_a: Person,
    stand_in: Installed,
) -> None:
    game_id = hold_a_review(api, admin_engine, person_a, gate, stand_in)
    RqAnalysisQueue(analysis_queue(redis_client)).enqueue(
        UUID(game_id), person_a.user_id
    )

    gate.unlink()
    done = wait_for_review(api, person_a, game_id)
    wait_until_idle(analysis_worker, redis_client)

    assert done["analysis_status"] == "done"
    assert len(reviews_of(admin_engine, game_id)) == 1
    assert len(stand_in.pids()) == 1
    assert game_row(admin_engine, game_id)["analysis_status"] == "done"
    assert "Traceback" not in analysis_worker.output()


def test_a_job_that_waited_past_the_dead_line_does_not_revive_its_game(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    person_a: Person,
    stand_in: Installed,
) -> None:
    dead = add_game(admin_engine, person_a.user_id, status="queued", age_minutes=361)
    before = game_row(admin_engine, dead)

    RqAnalysisQueue(analysis_queue(redis_client)).enqueue(dead, person_a.user_id)
    wait_until_idle(analysis_worker, redis_client)

    after = game_row(admin_engine, dead)
    assert after["analysis_status"] == "queued"
    assert after["analysis_started_at"] == before["analysis_started_at"]
    assert reviews_of(admin_engine, dead) == []
    assert stand_in.pids() == []
    shown = read_game(api, person_a, dead)
    assert (shown["analysis_status"], shown["analysis_error"]) == (
        "failed",
        "analysis_timed_out",
    )


def test_an_engine_that_dies_in_the_middle_fails_the_review_and_the_worker_goes_on(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    engine_dir: Path,
    gate: Path,
    person_a: Person,
    stand_in: Installed,
) -> None:
    install_fake(engine_dir, gate=str(gate), die_on_search=2)
    game_id = add_game(admin_engine, person_a.user_id)

    start_review(api, person_a, game_id)
    failed = wait_for_review(api, person_a, game_id)

    assert (failed["analysis_status"], failed["analysis_error"]) == (
        "failed",
        "engine_failed",
    )
    assert reviews_of(admin_engine, game_id) == []
    wait_until_idle(analysis_worker, redis_client)
    assert not is_alive(stand_in.pids()[0])
    install_fake(engine_dir, gate=str(gate))
    assert start_review(api, person_a, game_id).status_code == 202
    assert wait_for_review(api, person_a, game_id)["analysis_status"] == "done"


def test_an_engine_of_another_version_fails_the_review_with_its_own_code(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    engine_dir: Path,
    gate: Path,
    person_a: Person,
    stand_in: Installed,
) -> None:
    install_fake(engine_dir, gate=str(gate), name="Stockfish 18")
    game_id = add_game(admin_engine, person_a.user_id)

    start_review(api, person_a, game_id)
    failed = wait_for_review(api, person_a, game_id)

    assert (failed["analysis_status"], failed["analysis_error"]) == (
        "failed",
        "engine_unavailable",
    )
    assert reviews_of(admin_engine, game_id) == []
    wait_until_idle(analysis_worker, redis_client)
    assert not is_alive(stand_in.pids()[0])


def test_a_review_still_waiting_when_its_game_is_unlinked_leaves_no_trace(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    analysis_worker: WorkerProcess,
    person_a: Person,
    stand_in: Installed,
    gate: Path,
) -> None:
    gate.touch()
    first = add_game(admin_engine, person_a.user_id, number=1)
    start_review(api, person_a, first)
    wait_until(lambda: searching(stand_in))
    second = add_game(admin_engine, person_a.user_id, number=2)
    assert start_review(api, person_a, second).status_code == 202

    call(api, "DELETE", "/chess-accounts/chesscom", person_a.token)
    gate.unlink()
    wait_until_idle(analysis_worker, redis_client)

    assert count(admin_engine, "games", person_a.user_id) == 0
    assert count(admin_engine, "analyses", person_a.user_id) == 0
    assert len(stand_in.pids()) == 1
    assert "Traceback" not in analysis_worker.output()
