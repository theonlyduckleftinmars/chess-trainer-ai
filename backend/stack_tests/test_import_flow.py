"""A real API, a real worker and the real database, with saved answers in place of
the chess sites. The saved answers are in `stack_tests/saved/`.
"""

import re
import time
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from redis import Redis
from sqlalchemy import Engine, insert, select, text

from app.jobs import RqSyncQueue, sync_queue
from app.sync_job import sync_games
from stack_tests.api import ApiProcess, WorkerProcess
from stack_tests.data import table, valid_values
from stack_tests.people import Person, call, count, wipe
from stack_tests.review_helpers import add_game
from stack_tests.saved_answers import BUSY_USER
from stack_tests.sync_helpers import (
    add_sync,
    begin,
    forget_jobs,
    games_of,
    link,
    read_sync,
    seed_games,
    sync_row,
    sync_through,
    wait_for_rq,
    wait_for_status,
)

pytestmark = pytest.mark.usefixtures("clean_limits", "saved_worker")
CHESSCOM_USER = "rook_roller"
LICHESS_USER = "bishop_bender"
SECOND_LICHESS_USER = "second_bender"
CHESSCOM_ID = re.compile(r"(live|daily)-[0-9]{1,20}")
LICHESS_ID = re.compile(r"[A-Za-z0-9]{8}")
UCI_MOVES = re.compile(r"[a-h][1-8][a-h][1-8][qrbn]?( [a-h][1-8][a-h][1-8][qrbn]?)*")
OCTOBER = datetime(2026, 10, 1, tzinfo=UTC)
WAIT_SECONDS = 30.0
TIME_LIMIT_SECONDS = 3


@pytest.fixture(autouse=True)
def clean(
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
    gate: Path,
) -> Iterator[None]:
    def clean_up() -> None:
        gate.unlink(missing_ok=True)
        forget_jobs(admin_engine, redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    yield
    clean_up()


def wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.2)
    raise AssertionError("Timed out waiting")


def test_a_chess_com_sync_imports_the_newest_100_games_and_counts_what_it_skipped(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)

    done = sync_through(api, person_a, "chesscom")

    assert (done["status"], done["error_code"]) == ("done", None)
    assert (done["imported_count"], done["skipped_count"]) == (100, 6)
    games = games_of(admin_engine, person_a.user_id)
    assert len(games) == 100
    assert {g["site"] for g in games} == {"chesscom"}
    assert all(CHESSCOM_ID.fullmatch(g["external_id"]) for g in games)
    assert all(UCI_MOVES.fullmatch(g["moves"]) for g in games)
    assert all(100 <= g["user_rating"] <= 3500 for g in games)
    assert {g["time_class"] for g in games} <= {
        "bullet",
        "blitz",
        "rapid",
        "correspondence",
    }
    assert {g["result"] for g in games} <= {"win", "loss", "draw"}
    assert sum(g["played_at"] < OCTOBER for g in games) == 20
    assert min(g["played_at"] for g in games) >= datetime(2026, 9, 1, tzinfo=UTC)
    accounts = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    assert accounts[0]["last_synced_at"] is not None
    latest = call(api, "GET", "/syncs/latest", person_a.token).json()["data"]
    assert latest == done


def test_the_worker_log_names_each_sync_but_never_the_user(
    admin_engine: Engine, api: ApiProcess, saved_worker: WorkerProcess, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)

    done = sync_through(api, person_a, "lichess")

    assert done["status"] == "done"
    assert done["id"] in saved_worker.output()
    assert str(person_a.user_id) not in saved_worker.output()


def test_a_second_sync_adds_no_duplicates(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    sync_through(api, person_a, "chesscom")
    before = {g["id"] for g in games_of(admin_engine, person_a.user_id)}

    second = sync_through(api, person_a, "chesscom")

    assert (second["status"], second["imported_count"]) == ("done", 0)
    assert second["skipped_count"] == 6
    after = games_of(admin_engine, person_a.user_id)
    assert {g["id"] for g in after} == before
    assert len(after) == 100


def test_a_sync_labels_the_users_old_games_on_both_sites_and_no_one_elses(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    seed_games(admin_engine, person_a.user_id, "lichess", 3, OCTOBER, "old")
    add_game(admin_engine, person_b.user_id)

    done = sync_through(api, person_a, "chesscom")

    assert done["status"] == "done"
    mine = games_of(admin_engine, person_a.user_id)
    assert len(mine) == 103
    assert all(g["opening_name"] is not None for g in mine)
    assert [g["opening_name"] for g in games_of(admin_engine, person_b.user_id)] == [
        None
    ]


def test_a_stored_game_that_cannot_be_replayed_does_not_fail_the_sync(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    seed_games(admin_engine, person_a.user_id, "chesscom", 2, OCTOBER, "old")
    bad = table("games")
    with admin_engine.begin() as connection:
        connection.execute(
            bad.update()
            .where(bad.c.user_id == person_a.user_id, bad.c.external_id == "old-0")
            .values(moves="a1a1")
        )

    done = sync_through(api, person_a, "chesscom")
    again = sync_through(api, person_a, "chesscom")

    assert (done["status"], done["error_code"]) == ("done", None)
    assert (again["status"], again["error_code"]) == ("done", None)
    stored = {g["external_id"]: g for g in games_of(admin_engine, person_a.user_id)}
    assert stored["old-0"]["opening_name"] is None
    assert stored["old-1"]["opening_name"] is not None
    assert sum(g["opening_name"] is None for g in stored.values()) == 1


def test_a_lichess_sync_imports_every_game_that_qualifies(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)

    done = sync_through(api, person_a, "lichess")

    assert (done["status"], done["error_code"]) == ("done", None)
    assert (done["imported_count"], done["skipped_count"]) == (60, 5)
    games = games_of(admin_engine, person_a.user_id)
    assert len(games) == 60
    assert {g["site"] for g in games} == {"lichess"}
    assert all(LICHESS_ID.fullmatch(g["external_id"]) for g in games)
    assert all(UCI_MOVES.fullmatch(g["moves"]) for g in games)
    assert {g["time_class"] for g in games} <= {
        "bullet",
        "blitz",
        "rapid",
        "classical",
    }
    again = sync_through(api, person_a, "lichess")
    assert (again["imported_count"], again["skipped_count"]) == (0, 5)
    assert len(games_of(admin_engine, person_a.user_id)) == 60


def test_both_sites_can_be_synced_one_after_the_other(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)

    sync_through(api, person_a, "chesscom")
    sync_through(api, person_a, "lichess")

    sites = Counter(g["site"] for g in games_of(admin_engine, person_a.user_id))
    assert sites == {"chesscom": 100, "lichess": 60}


def test_a_running_sync_shows_no_counts_until_a_page_is_saved(
    api: ApiProcess, gate: Path, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    gate.touch()
    started = begin(api, person_a, "chesscom").json()["data"]["id"]

    running = wait_for_status(api, person_a, started, ("running",))
    assert (running["imported_count"], running["skipped_count"]) == (0, 0)
    gate.unlink()

    done = wait_for_status(api, person_a, started, ("done", "failed"))
    assert done["status"] == "done"
    assert datetime.fromisoformat(done["updated_at"]) > datetime.fromisoformat(
        running["updated_at"]
    )
    assert done["imported_count"] == 100


def test_only_500_games_are_kept_and_the_oldest_are_dropped(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    seed_games(
        admin_engine,
        person_a.user_id,
        "chesscom",
        450,
        datetime(2025, 1, 1, tzinfo=UTC),
    )

    done = sync_through(api, person_a, "chesscom")

    assert (done["status"], done["imported_count"]) == ("done", 100)
    games = games_of(admin_engine, person_a.user_id)
    assert len(games) == 500
    assert sum(g["external_id"].startswith("seed-") for g in games) == 400
    assert {"seed-0", "seed-49"}.isdisjoint({g["external_id"] for g in games})
    assert "seed-50" in {g["external_id"] for g in games}


def test_games_older_than_the_500_kept_are_not_counted_as_imported(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    seed_games(
        admin_engine,
        person_a.user_id,
        "chesscom",
        500,
        datetime(2027, 1, 1, tzinfo=UTC),
    )

    done = sync_through(api, person_a, "chesscom")

    assert (done["status"], done["imported_count"]) == ("done", 0)
    games = games_of(admin_engine, person_a.user_id)
    assert len(games) == 500
    assert all(g["external_id"].startswith("seed-") for g in games)


def test_unlinking_the_account_in_the_middle_of_a_sync_fails_it_and_keeps_nothing(
    api: ApiProcess,
    admin_engine: Engine,
    gate: Path,
    person_a: Person,
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    gate.touch()
    started = begin(api, person_a, "chesscom").json()["data"]["id"]
    wait_for_status(api, person_a, started, ("running",))
    accounts = table("chess_accounts")
    with admin_engine.begin() as connection:
        connection.execute(
            accounts.delete().where(accounts.c.user_id == person_a.user_id)
        )
    gate.unlink()

    over = wait_for_status(api, person_a, started, ("done", "failed"))

    assert (over["status"], over["error_code"]) == ("failed", "account_not_linked")
    assert (over["imported_count"], over["skipped_count"]) == (0, 0)
    assert games_of(admin_engine, person_a.user_id) == []


def test_deleting_the_account_in_the_middle_of_a_sync_stops_quietly(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    saved_worker: WorkerProcess,
    gate: Path,
    new_person: Callable[[], Person],
) -> None:
    leaving = new_person()
    link(api, leaving, "chesscom", CHESSCOM_USER)
    gate.touch()
    started = begin(api, leaving, "chesscom").json()["data"]["id"]
    wait_for_status(api, leaving, started, ("running",))
    with admin_engine.begin() as connection:
        connection.execute(
            text("delete from auth.users where id = :id"), {"id": leaving.user_id}
        )
    gate.unlink()

    wait_until(lambda: redis_client.exists(f"rq:job:{started}") == 0)

    assert redis_client.zscore("rq:failed:sync", started) is None
    assert sync_row(admin_engine, started) is None
    assert games_of(admin_engine, leaving.user_id) == []
    assert "Traceback" not in saved_worker.output()
    assert call(api, "GET", f"/syncs/{started}", leaving.token).status_code == 404


def test_two_syncs_started_at_once_run_one(
    api: ApiProcess, admin_engine: Engine, gate: Path, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    gate.touch()

    with ThreadPoolExecutor(max_workers=5) as pool:
        sent = list(pool.map(lambda _: begin(api, person_a, "chesscom"), range(5)))
    gate.unlink()

    assert Counter(r.status_code for r in sent) == {202: 1, 409: 4}
    [started] = [r.json()["data"]["id"] for r in sent if r.status_code == 202]
    done = wait_for_status(api, person_a, started, ("done", "failed"))
    assert done["status"] == "done"
    assert count(admin_engine, "sync_jobs", person_a.user_id) == 1
    assert len(games_of(admin_engine, person_a.user_id)) == 100


def test_a_second_copy_of_a_job_changes_nothing(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    gate: Path,
    person_a: Person,
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    gate.touch()
    started = begin(api, person_a, "chesscom").json()["data"]["id"]
    wait_for_status(api, person_a, started, ("running",))
    copy = sync_queue(redis_client).enqueue(
        sync_games,
        started,
        str(person_a.user_id),
        job_id=f"copy-{started}",
        result_ttl=0,
    )
    gate.unlink()

    done = wait_for_status(api, person_a, started, ("done", "failed"))
    wait_until(lambda: redis_client.exists(f"rq:job:{copy.id}") == 0)

    assert done["status"] == "done"
    assert read_sync(api, person_a, started) == done
    assert done["imported_count"] == 100
    assert len(games_of(admin_engine, person_a.user_id)) == 100
    assert redis_client.zscore("rq:failed:sync", copy.id) is None


def test_a_job_that_runs_past_its_time_limit_fails_its_row_and_is_not_a_failed_job(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    saved_worker: WorkerProcess,
    gate: Path,
    person_a: Person,
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    sync_id = add_sync(admin_engine, person_a.user_id, "chesscom", "queued")
    gate.touch()

    sync_queue(redis_client).enqueue(
        sync_games,
        str(sync_id),
        str(person_a.user_id),
        job_id=str(sync_id),
        job_timeout=TIME_LIMIT_SECONDS,
        result_ttl=0,
    )

    wait_until(lambda: sync_row(admin_engine, sync_id)["status"] == "failed")
    row = sync_row(admin_engine, sync_id)
    assert row["error_code"] == "sync_timed_out"
    assert (row["imported_count"], row["skipped_count"]) == (0, 0)
    assert games_of(admin_engine, person_a.user_id) == []
    wait_until(lambda: redis_client.exists(f"rq:job:{sync_id}") == 0)
    assert redis_client.zscore("rq:failed:sync", str(sync_id)) is None
    assert str(person_a.user_id) not in saved_worker.output()


def test_a_dead_row_does_not_stop_a_new_sync_and_is_marked_failed(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    dead = add_sync(admin_engine, person_a.user_id, "lichess", "running", 20)
    assert read_sync(api, person_a, str(dead))["status"] == "failed"

    done = sync_through(api, person_a, "lichess")

    assert done["status"] == "done"
    row = sync_row(admin_engine, dead)
    assert (row["status"], row["error_code"]) == ("failed", "sync_timed_out")


def test_a_job_that_waited_in_the_queue_past_the_dead_line_does_not_revive_its_row(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    saved_worker: WorkerProcess,
    person_a: Person,
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    dead = add_sync(admin_engine, person_a.user_id, "lichess", "queued", 16)
    before = sync_row(admin_engine, dead)

    RqSyncQueue(sync_queue(redis_client)).enqueue(dead, person_a.user_id)
    wait_until(lambda: redis_client.exists(f"rq:job:{dead}") == 0)

    after = sync_row(admin_engine, dead)
    assert (after["status"], after["updated_at"]) == ("queued", before["updated_at"])
    assert (after["imported_count"], after["skipped_count"]) == (0, 0)
    assert games_of(admin_engine, person_a.user_id) == []
    assert redis_client.zscore("rq:failed:sync", str(dead)) is None
    shown = read_sync(api, person_a, str(dead))
    assert (shown["status"], shown["error_code"]) == ("failed", "sync_timed_out")
    assert "Traceback" not in saved_worker.output()


def test_a_sync_failed_meanwhile_stops_without_storing_anything(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    gate: Path,
    person_a: Person,
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    gate.touch()
    started = begin(api, person_a, "chesscom").json()["data"]["id"]
    wait_for_status(api, person_a, started, ("running",))
    sync_jobs = table("sync_jobs")
    with admin_engine.begin() as connection:
        connection.execute(
            sync_jobs.update()
            .where(sync_jobs.c.id == started)
            .values(status="failed", error_code="sync_timed_out")
        )
    gate.unlink()

    wait_until(lambda: redis_client.exists(f"rq:job:{started}") == 0)

    row = sync_row(admin_engine, started)
    assert (row["status"], row["error_code"]) == ("failed", "sync_timed_out")
    assert (row["imported_count"], row["skipped_count"]) == (0, 0)
    assert games_of(admin_engine, person_a.user_id) == []


@pytest.mark.parametrize(
    ("site", "username"),
    [
        ("chesscom", "nobody_saved"),
        ("lichess", "nobody_saved"),
        ("chesscom", "ab"),
        ("lichess", "a_"),
    ],
)
def test_a_username_the_site_does_not_know_fails_the_sync_with_its_own_code(
    api: ApiProcess, admin_engine: Engine, person_a: Person, site: str, username: str
) -> None:
    link(api, person_a, site, username, admin_engine)

    over = sync_through(api, person_a, site)

    assert (over["status"], over["error_code"]) == ("failed", "unknown_username")
    assert games_of(admin_engine, person_a.user_id) == []
    accounts = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    assert accounts[0]["last_synced_at"] is None


def test_while_a_site_rests_a_sync_for_it_fails_at_once_and_the_rest_is_not_extended(
    admin_engine: Engine, api: ApiProcess, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    redis_client.set("rl:site:chesscom:busy", 1, ex=40)

    resting = sync_through(api, person_a, "chesscom")
    lichess = sync_through(api, person_a, "lichess")

    assert (resting["status"], resting["error_code"]) == ("failed", "site_busy")
    assert resting["imported_count"] == 0
    assert 0 < redis_client.ttl("rl:site:chesscom:busy") <= 40
    assert lichess["status"] == "done"


def test_a_site_that_says_too_many_requests_fails_the_sync_and_rests_for_a_minute(
    api: ApiProcess, redis_client: Redis, person_a: Person
) -> None:
    link(api, person_a, "chesscom", BUSY_USER)

    first = sync_through(api, person_a, "chesscom")
    rest = redis_client.pttl("rl:site:chesscom:busy")
    second = sync_through(api, person_a, "chesscom")

    assert (first["status"], first["error_code"]) == ("failed", "site_busy")
    assert 50_000 < rest <= 60_000
    assert (second["status"], second["error_code"]) == ("failed", "site_busy")
    assert 0 < redis_client.pttl("rl:site:chesscom:busy") < rest


def test_user_b_sees_nothing_of_user_as_import(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    mine = sync_through(api, person_a, "lichess")

    assert call(api, "GET", f"/syncs/{mine['id']}", person_b.token).status_code == 404
    assert call(api, "GET", "/syncs/latest", person_b.token).json()["data"] is None
    assert games_of(admin_engine, person_b.user_id) == []
    link(api, person_b, "lichess", SECOND_LICHESS_USER, admin_engine)
    theirs = sync_through(api, person_b, "lichess")
    assert theirs["id"] != mine["id"]
    assert theirs["imported_count"] == 60
    assert len(games_of(admin_engine, person_a.user_id)) == 60
    own_ids = {g["id"] for g in games_of(admin_engine, person_a.user_id)}
    assert own_ids.isdisjoint(
        {g["id"] for g in games_of(admin_engine, person_b.user_id)}
    )


def ratings_of(
    admin_engine: Engine, user_id: UUID
) -> dict[tuple[str, str], tuple[int, bool]]:
    ratings = table("account_ratings")
    with admin_engine.connect() as connection:
        return {
            (row.site, row.time_class): (row.rating, row.provisional)
            for row in connection.execute(
                select(ratings).where(ratings.c.user_id == user_id)
            )
        }


def goal_rating(api: ApiProcess, person: Person, time_class: str) -> dict[str, object]:
    goals = call(api, "GET", "/goals", person.token).json()["data"]
    [goal] = [g for g in goals if g["time_class"] == time_class]
    found: dict[str, object] = goal
    return found


def test_a_chess_com_sync_stores_the_ratings_and_updates_the_matching_goal_only(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "chesscom", CHESSCOM_USER)
    for time_class in ("rapid", "classical"):
        goal = {"current_rating": 700, "goal_rating": 2000}
        path = f"/goals/chesscom/{time_class}"
        assert call(api, "PUT", path, person_a.token, json=goal).status_code == 200

    done = sync_through(api, person_a, "chesscom")

    assert done["status"] == "done"
    wait_until(lambda: len(ratings_of(admin_engine, person_a.user_id)) == 4)
    assert ratings_of(admin_engine, person_a.user_id) == {
        ("chesscom", "bullet"): (1511, False),
        ("chesscom", "blitz"): (1604, False),
        ("chesscom", "rapid"): (1688, False),
        ("chesscom", "correspondence"): (1456, False),
    }
    rapid = goal_rating(api, person_a, "rapid")
    assert (rapid["current_rating"], rapid["goal_rating"]) == (1688, 2000)
    assert rapid["rating_synced_at"] is not None
    classical = goal_rating(api, person_a, "classical")
    assert (classical["current_rating"], classical["rating_synced_at"]) == (700, None)


def test_a_lichess_sync_stores_the_ratings_with_the_provisional_flag(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)

    done = sync_through(api, person_a, "lichess")

    assert done["status"] == "done"
    wait_until(lambda: len(ratings_of(admin_engine, person_a.user_id)) == 4)
    assert ratings_of(admin_engine, person_a.user_id) == {
        ("lichess", "bullet"): (2431, False),
        ("lichess", "blitz"): (2287, False),
        ("lichess", "rapid"): (1802, True),
        ("lichess", "correspondence"): (1650, True),
    }


def test_each_users_ratings_are_their_own_even_for_the_same_site(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> None:
    link(api, person_a, "lichess", LICHESS_USER, admin_engine)
    link(api, person_b, "lichess", SECOND_LICHESS_USER, admin_engine)

    sync_through(api, person_a, "lichess")
    wait_until(lambda: len(ratings_of(admin_engine, person_a.user_id)) == 4)
    second = sync_through(api, person_b, "lichess")

    assert second["status"] == "done"
    wait_for_rq(redis_client, second["id"])
    assert ratings_of(admin_engine, person_b.user_id) == {}
    assert len(ratings_of(admin_engine, person_a.user_id)) == 4


def test_a_refresh_that_fails_leaves_the_old_ratings_the_sync_done_and_the_log_clean(
    api: ApiProcess,
    admin_engine: Engine,
    redis_client: Redis,
    saved_worker: WorkerProcess,
    person_b: Person,
) -> None:
    link(api, person_b, "lichess", SECOND_LICHESS_USER, admin_engine)
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("account_ratings")).values(
                **valid_values(
                    "account_ratings",
                    person_b.user_id,
                    site="lichess",
                    time_class="blitz",
                    rating=1111,
                )
            )
        )

    done = sync_through(api, person_b, "lichess")

    assert (done["status"], done["error_code"]) == ("done", None)
    wait_for_rq(redis_client, done["id"])
    assert ratings_of(admin_engine, person_b.user_id) == {
        ("lichess", "blitz"): (1111, False)
    }
    output = saved_worker.output()
    assert "ratings refresh failed site=lichess error=site_bad_response" in output
    assert SECOND_LICHESS_USER not in output
    assert str(person_b.user_id) not in output
