"""The whole suite signs up one user and sends one email, to stay inside the local
email rate limits. Keep it that way when adding tests.
"""

import os
import secrets
import string
from collections.abc import Callable, Iterator
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.db import DRIVER, Database, connect_args
from stack_tests.data import FIRST_SITE, SECOND_SITE, World, seed
from stack_tests.stack import (
    Reply,
    SignUp,
    Stack,
    StackUnavailableError,
    new_email,
    read_stack,
)

# The D10 minimum, in lowercase letters only: this also shows that no character
# types are forced.
PASSWORD_LENGTH = 12


@pytest.fixture(scope="session")
def stack() -> Stack:
    try:
        return read_stack()
    except StackUnavailableError as error:
        pytest.exit(
            f"The local Supabase stack is not usable: {error}\n"
            "Start it from the repo root with `npx supabase@3.5.0 start`, "
            "or see the Supabase section of the README.",
            returncode=1,
        )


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


@pytest.fixture(scope="session")
def world(database: Database, new_user: Callable[[], UUID]) -> World:
    return World(
        a=seed(database, new_user(), FIRST_SITE),
        b=seed(database, new_user(), SECOND_SITE),
    )
