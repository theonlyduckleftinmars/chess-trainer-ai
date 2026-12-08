"""Fixtures for the tests that run against the real local Supabase stack.

These are not part of the default `pytest` run (`testpaths` lists only `tests/`).
Run them with `uv run pytest stack_tests` once the stack is up. If it is not,
the run stops with an error that says so. It never skips.

The whole suite signs up one user and sends one email, so the local email rate
limits cannot get in the way. Every address is new, so reruns work too.
"""

import secrets
import string

import pytest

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
    )


@pytest.fixture(scope="session")
def session(stack: Stack, sign_up: SignUp) -> Reply:
    """The sign-in answer for a user who confirmed through the local mail server."""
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
