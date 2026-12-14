"""Nothing here reaches Lichess: every finish uses a state the API refuses before
any outbound call. The full flow runs against a fake Lichess in `tests/`.
"""

from collections.abc import Iterator
from datetime import datetime
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest
from redis import Redis
from sqlalchemy import Engine, func, update

from stack_tests.api import ApiProcess
from stack_tests.data import table
from stack_tests.people import Person, call, wipe
from stack_tests.sync_helpers import begin, forget_jobs, link

pytestmark = pytest.mark.usefixtures("clean_limits")
START = "/chess-accounts/lichess/verify/start"
FINISH = "/chess-accounts/lichess/verify/finish"
STATE_KEYS = "lichess-verify:*"
CODE = "liu_authorizationcode456"
UNKNOWN_STATE = "Z" * 43


@pytest.fixture(autouse=True)
def clean_rows(
    admin_engine: Engine,
    redis_client: Redis,
    person_a: Person,
    person_b: Person,
) -> Iterator[None]:
    def clean() -> None:
        forget_jobs(admin_engine, redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)
        for key in list(redis_client.scan_iter(STATE_KEYS)):
            redis_client.delete(key)

    clean()
    yield
    clean()


def start(api: ApiProcess, person: Person) -> tuple[str, str]:
    response = call(api, "POST", START, person.token)
    assert response.status_code == 200, response.text
    url = urlsplit(response.json()["data"]["authorize_url"])
    return url.geturl(), parse_qs(url.query)["state"][0]


def finish(api: ApiProcess, person: Person, state: str) -> tuple[int, str, str]:
    response = call(
        api, "POST", FINISH, person.token, json={"code": CODE, "state": state}
    )
    error = response.json()["error"]
    return response.status_code, error["code"], error["message"]


def verified_at(admin_engine: Engine, person: Person, site: str) -> datetime | None:
    accounts = table("chess_accounts")
    with admin_engine.connect() as connection:
        found: datetime | None = connection.execute(
            accounts.select()
            .with_only_columns(accounts.c.verified_at)
            .where(accounts.c.user_id == person.user_id, accounts.c.site == site)
        ).scalar_one()
    return found


def mark_verified(admin_engine: Engine, user_id: UUID, site: str) -> None:
    accounts = table("chess_accounts")
    with admin_engine.begin() as connection:
        connection.execute(
            update(accounts)
            .where(accounts.c.user_id == user_id, accounts.c.site == site)
            .values(verified_at=func.now())
        )


def test_start_needs_a_linked_lichess_account(
    api: ApiProcess, person_a: Person, redis_client: Redis
) -> None:
    response = call(api, "POST", START, person_a.token)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "account_not_linked"
    assert list(redis_client.scan_iter(STATE_KEYS)) == []


def test_start_keeps_a_ten_minute_state_for_the_caller_only(
    api: ApiProcess, person_a: Person, redis_client: Redis
) -> None:
    link(api, person_a, "lichess", "alice_one")

    url, state = start(api, person_a)

    assert url.startswith("https://lichess.org/oauth?")
    assert "scope" not in parse_qs(urlsplit(url).query)
    key = f"lichess-verify:{state}"
    stored = redis_client.get(key)
    assert isinstance(stored, bytes)
    assert stored.decode().startswith(f"{person_a.user_id}:")
    assert "alice_one" not in stored.decode()
    ttl = redis_client.ttl(key)
    assert 0 < ttl <= 600


def test_user_b_cannot_use_user_as_state_and_it_is_spent(
    api: ApiProcess,
    admin_engine: Engine,
    person_a: Person,
    person_b: Person,
    redis_client: Redis,
) -> None:
    link(api, person_a, "lichess", "alice_one")
    link(api, person_b, "lichess", "bobby_one")
    _, state = start(api, person_a)

    theirs = finish(api, person_b, state)
    unknown = finish(api, person_b, UNKNOWN_STATE)
    again = finish(api, person_a, state)

    assert theirs == unknown == again
    assert theirs[:2] == (400, "lichess_state_invalid")
    assert redis_client.exists(f"lichess-verify:{state}") == 0
    assert verified_at(admin_engine, person_a, "lichess") is None
    assert verified_at(admin_engine, person_b, "lichess") is None


def test_a_signed_out_caller_is_refused(api: ApiProcess) -> None:
    assert call(api, "POST", START).status_code == 401
    assert (
        call(
            api, "POST", FINISH, json={"code": CODE, "state": UNKNOWN_STATE}
        ).status_code
        == 401
    )


def test_an_unverified_lichess_account_cannot_sync_but_chesscom_can(
    api: ApiProcess, person_a: Person
) -> None:
    link(api, person_a, "lichess", "alice_one")
    link(api, person_a, "chesscom", "alice_two")

    lichess = begin(api, person_a, "lichess")
    chesscom = begin(api, person_a, "chesscom")

    assert lichess.status_code == 409
    assert lichess.json()["error"]["code"] == "account_not_verified"
    assert chesscom.status_code == 202


def test_a_verified_lichess_account_syncs_and_the_listing_says_so(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    link(api, person_a, "lichess", "alice_one")
    before = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    mark_verified(admin_engine, person_a.user_id, "lichess")

    after = call(api, "GET", "/chess-accounts", person_a.token).json()["data"]
    started = begin(api, person_a, "lichess")

    assert before[0]["verified_at"] is None
    assert after[0]["verified_at"] is not None
    assert started.status_code == 202
