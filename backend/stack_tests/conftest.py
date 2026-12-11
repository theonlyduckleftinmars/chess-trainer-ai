"""The whole suite signs up one user to test with, plus one probe address that checks
the stack's email templates. Each kind of email is sent to that user once, to stay
inside the local per-address limit of one email a minute for each kind. Keep it that
way when adding tests.
"""

import os
import secrets
import string
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from redis import Redis
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.db import DRIVER, Database, connect_args
from stack_tests.api import ApiProcess, WorkerProcess
from stack_tests.data import FIRST_SITE, SECOND_SITE, World, seed
from stack_tests.journey import Journey, walk
from stack_tests.people import Person, wipe
from stack_tests.sched_helpers import Users
from stack_tests.stack import (
    Reply,
    SignUp,
    Stack,
    StackUnavailableError,
    decode_jwt,
    new_email,
    read_stack,
)

# The D10 minimum, in lowercase letters only: this also shows that no character
# types are forced.
PASSWORD_LENGTH = 12


@pytest.fixture(scope="session")
def stack() -> Stack:
    try:
        stack = read_stack()
    except StackUnavailableError as error:
        pytest.exit(
            f"The local Supabase stack is not usable: {error}\n"
            "Start it from the repo root with `npx supabase@3.5.0 start`, "
            "or see the Supabase section of the README.",
            returncode=1,
        )
    stack.wait_for_our_templates()
    return stack


@pytest.fixture(scope="session")
def sign_up(stack: Stack) -> SignUp:
    email = new_email()
    password = "".join(
        secrets.choice(string.ascii_lowercase) for _ in range(PASSWORD_LENGTH)
    )
    return SignUp(
        email=email,
        password=password,
        response=stack.sign_up(email, password),
        sign_in_before_confirming=stack.sign_in(email, password),
        resend_right_away=stack.resend_confirmation(email),
    )


@pytest.fixture(scope="session")
def session(stack: Stack, sign_up: SignUp) -> Reply:
    if sign_up.response.status != 200:
        pytest.fail(
            f"Cannot confirm: sign-up failed: {sign_up.response}", pytrace=False
        )
    stack.confirm_email(sign_up.email)
    reply = stack.sign_in(sign_up.email, sign_up.password)
    if reply.status != 200 or "access_token" not in reply.body:
        pytest.fail(
            f"Sign-in after confirming failed: {reply}",
            pytrace=False,
        )
    return reply


@pytest.fixture(scope="session")
def admin_engine(stack: Stack) -> Iterator[Engine]:
    url = make_url(stack.db_url).set(drivername=DRIVER)
    engine = create_engine(url, connect_args=connect_args(url), hide_parameters=True)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def database_url(stack: Stack) -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.exit(
            "DATABASE_URL is not set. Give the app_api role a password and run the "
            "tests with the env file, as the Supabase section of the README says.",
            returncode=1,
        )
    return url


@pytest.fixture(scope="session")
def database(database_url: str) -> Iterator[Database]:
    database = Database(database_url)
    yield database
    database.dispose()


@pytest.fixture(scope="session")
def new_user(admin_engine: Engine) -> Iterator[Callable[[], UUID]]:
    created: list[UUID] = []

    def create() -> UUID:
        user_id = uuid4()
        with admin_engine.begin() as connection:
            connection.execute(
                text(
                    "insert into auth.users (id, aud, role, email) "
                    "values (:id, 'authenticated', 'authenticated', :email)"
                ),
                {"id": user_id, "email": f"{user_id.hex}@example.com"},
            )
        created.append(user_id)
        return user_id

    yield create
    with admin_engine.begin() as connection:
        for user_id in created:
            connection.execute(
                text("delete from auth.users where id = :id"), {"id": user_id}
            )


@pytest.fixture
def users(admin_engine: Engine, new_user: Callable[[], UUID]) -> Iterator[Users]:
    made: list[UUID] = []

    def make(count: int) -> list[UUID]:
        fresh = [new_user() for _ in range(count)]
        made.extend(fresh)
        return fresh

    yield make
    wipe(admin_engine, *made)


@pytest.fixture(scope="session")
def world(database: Database, new_user: Callable[[], UUID]) -> World:
    return World(
        a=seed(database, new_user(), FIRST_SITE),
        b=seed(database, new_user(), SECOND_SITE),
    )


@pytest.fixture(scope="session")
def new_person(stack: Stack, admin_engine: Engine) -> Iterator[Callable[[], Person]]:
    """A confirmed user with a real session. No email is sent, and each one costs one
    password sign-in, of the 30 Auth allows every 5 minutes.
    """
    created: list[UUID] = []

    def create() -> Person:
        email = new_email()
        password = "".join(
            secrets.choice(string.ascii_lowercase) for _ in range(PASSWORD_LENGTH)
        )
        made = stack.create_confirmed_user(email, password)
        if made.status != 200 or "id" not in made.body:
            pytest.fail(f"Could not create a test user: {made}", pytrace=False)
        user_id = UUID(str(made.body["id"]))
        created.append(user_id)
        signed_in = stack.sign_in(email, password)
        if signed_in.status != 200:
            pytest.fail(f"Could not sign the test user in: {signed_in}", pytrace=False)
        return Person(user_id, email, password, str(signed_in.body["access_token"]))

    yield create
    with admin_engine.begin() as connection:
        for user_id in created:
            connection.execute(
                text("delete from auth.users where id = :id"), {"id": user_id}
            )


@pytest.fixture(scope="session")
def new_journey(stack: Stack, admin_engine: Engine) -> Iterator[Callable[[], Journey]]:
    """A user who signed up, confirmed, reset the password and signed in with the web
    app's PKCE requests. Each costs 3 password sign-ins, 1 sign-up and 1 password reset
    request, and gets one email of each kind.
    """
    walked: list[UUID] = []

    def create() -> Journey:
        journey = walk(stack)
        walked.append(journey.person.user_id)
        return journey

    yield create
    with admin_engine.begin() as connection:
        for user_id in walked:
            connection.execute(
                text(
                    "delete from auth.flow_state "
                    "where user_id = :id or linking_target_id = :id"
                ),
                {"id": user_id},
            )
            connection.execute(
                text("delete from auth.users where id = :id"), {"id": user_id}
            )


@pytest.fixture(scope="module")
def person_a(new_person: Callable[[], Person]) -> Person:
    return new_person()


@pytest.fixture(scope="module")
def person_b(new_person: Callable[[], Person]) -> Person:
    return new_person()


WEB_ORIGIN = "http://localhost:5173"
LIMIT_KEYS = "rl:*"


@pytest.fixture(scope="session")
def redis_url() -> str:
    url = os.environ.get("REDIS_URL")
    if not url:
        pytest.exit(
            "REDIS_URL is not set. Start Redis and add it to the env file, as the "
            "Supabase section of the README says.",
            returncode=1,
        )
    return url


def api_env(stack: Stack, database_url: str, redis_url: str) -> dict[str, str]:
    return {
        "ENVIRONMENT": "development",
        "DATABASE_URL": database_url,
        "SUPABASE_URL": stack.api_url,
        "SUPABASE_PUBLISHABLE_KEY": stack.publishable_key,
        "WEB_ORIGIN": WEB_ORIGIN,
        "REDIS_URL": redis_url,
    }


def worker_env(database_url: str, redis_url: str) -> dict[str, str]:
    return {
        "ENVIRONMENT": "development",
        "DATABASE_URL": database_url,
        "SUPABASE_URL": "http://127.0.0.1:1",
        "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
        "WEB_ORIGIN": WEB_ORIGIN,
        "REDIS_URL": redis_url,
    }


@pytest.fixture(scope="module")
def api(stack: Stack, database_url: str, redis_url: str) -> Iterator[ApiProcess]:
    with ApiProcess(api_env(stack, database_url, redis_url)) as process:
        yield process


@pytest.fixture(scope="module")
def gate(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("gate") / "closed"


@pytest.fixture(scope="module")
def saved_worker(
    database_url: str, redis_url: str, gate: Path
) -> Iterator[WorkerProcess]:
    env = {**worker_env(database_url, redis_url), "SAVED_ANSWERS_GATE": str(gate)}
    with WorkerProcess(env, "stack_tests.saved_worker") as process:
        yield process


@pytest.fixture(scope="session")
def redis_client(redis_url: str) -> Iterator[Redis]:
    client = Redis.from_url(redis_url)
    yield client
    client.close()


@pytest.fixture
def clean_limits(redis_client: Redis) -> Iterator[None]:
    def clear() -> None:
        keys = list(redis_client.scan_iter(LIMIT_KEYS))
        if keys:
            redis_client.delete(*keys)

    clear()
    yield
    clear()


@pytest.fixture(scope="session")
def access_token(session: Reply) -> str:
    return str(session.body["access_token"])


@pytest.fixture(scope="session")
def signed_in_user(access_token: str) -> UUID:
    _header, claims = decode_jwt(access_token)
    return UUID(claims["sub"])
