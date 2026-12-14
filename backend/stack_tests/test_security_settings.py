import re
import secrets
import time
from typing import Any

import pytest

from stack_tests.stack import Reply, SignUp, Stack, decode_jwt, new_email

TOKEN_LIFETIME_SECONDS = 900
EMAIL_WAIT_SECONDS = 60
SECONDS_TO_WAIT = re.compile(r"after (\d+) seconds")
GRAPHQL_PING = {"query": "{ __typename }"}
MAIL_SETTLE_SECONDS = 3
EMAIL_CODE_LENGTH = 10
VERIFICATION_CODE_SUBJECT = re.compile(r"(\d+) is your verification code")


def test_a_password_of_12_lowercase_letters_is_accepted(sign_up: SignUp) -> None:
    assert len(sign_up.password) == 12
    assert sign_up.response.status == 200, f"Sign-up was refused: {sign_up.response}"


def test_signing_up_gives_no_session_until_the_email_is_confirmed(
    sign_up: SignUp,
) -> None:
    assert sign_up.response.status == 200, (
        f"Sign-up was not accepted: {sign_up.response}"
    )
    assert not sign_up.response.has_session(), (
        f"Sign-up returned a session: {sign_up.response}"
    )


def test_signing_in_before_confirming_the_email_is_refused(sign_up: SignUp) -> None:
    reply = sign_up.sign_in_before_confirming
    assert reply.status == 400, f"Expected a refusal, got {reply}"
    assert reply.body.get("error_code") == "email_not_confirmed", reply
    assert not reply.has_session(), reply


def test_a_second_email_to_the_same_address_is_told_to_wait_about_60_seconds(
    sign_up: SignUp,
) -> None:
    reply = sign_up.resend_right_away
    assert reply.status == 429, f"The second email was not refused: {reply}"
    assert reply.body.get("error_code") == "over_email_send_rate_limit", reply
    found = SECONDS_TO_WAIT.search(str(reply.body.get("msg")))
    assert found, f"The refusal does not say how long to wait: {reply}"
    assert EMAIL_WAIT_SECONDS - 10 <= int(found.group(1)) <= EMAIL_WAIT_SECONDS, reply


@pytest.mark.usefixtures("session")
def test_signing_up_again_with_a_confirmed_address_answers_200_and_changes_nothing(
    stack: Stack, sign_up: SignUp
) -> None:
    other_password = secrets.token_hex(8)
    emails_before = stack.email_count(sign_up.email)
    assert emails_before >= 1, "The confirmation email is not in the mailbox"

    reply = stack.sign_up(sign_up.email, other_password)

    assert reply.status == 200, f"Expected a normal answer, got {reply}"
    assert reply.body.get("error_code") != "user_already_exists", reply
    assert not reply.has_session(), reply
    time.sleep(MAIL_SETTLE_SECONDS)
    assert stack.email_count(sign_up.email) == emails_before
    kept = stack.sign_in(sign_up.email, sign_up.password)
    assert kept.status == 200, f"The existing password stopped working: {kept}"
    replaced = stack.sign_in(sign_up.email, other_password)
    assert replaced.status == 400, f"The second password was accepted: {replaced}"
    assert replaced.body.get("error_code") == "invalid_credentials", replaced


def test_a_session_from_a_password_sign_in_cannot_change_the_password(
    stack: Stack, session: Reply
) -> None:
    reply = stack.request(
        "PUT",
        "/auth/v1/user",
        body={"password": "a-different-password"},
        token=session.body["access_token"],
    )

    assert reply.status == 400, f"The password change was not refused: {reply}"
    assert reply.body.get("error_code") == "current_password_required", reply


def test_the_code_in_an_email_has_10_digits(
    stack: Stack, sign_up: SignUp, session: Reply
) -> None:
    reply = stack.request(
        "GET", "/auth/v1/reauthenticate", token=session.body["access_token"]
    )
    assert reply.status == 200, f"The code was not sent: {reply}"

    mail = stack.wait_for_email(sign_up.email, VERIFICATION_CODE_SUBJECT)

    found = VERIFICATION_CODE_SUBJECT.fullmatch(mail.subject)
    assert found is not None
    assert len(found.group(1)) == EMAIL_CODE_LENGTH, mail.subject


def test_a_password_of_11_characters_is_refused(stack: Stack) -> None:
    reply = stack.sign_up(new_email(), "a" * 11)
    assert reply.status == 422, f"Expected a refusal, got {reply}"
    assert reply.body.get("error_code") == "weak_password", reply


def test_anonymous_sign_in_is_refused(stack: Stack) -> None:
    reply = stack.request("POST", "/auth/v1/signup", body={"data": {}})
    assert reply.status == 422, f"Expected a refusal, got {reply}"
    assert reply.body.get("error_code") == "anonymous_provider_disabled", reply
    assert not reply.has_session(), reply


def test_access_token_is_signed_with_es256_by_a_published_key(
    stack: Stack, session: Reply
) -> None:
    header, _claims = decode_jwt(session.body["access_token"])
    assert header["alg"] == "ES256"
    published = stack.request("GET", "/auth/v1/.well-known/jwks.json").body["keys"]
    assert any(
        key["kid"] == header["kid"] and key["alg"] == "ES256" for key in published
    ), f"Token key {header['kid']} is not an ES256 key in the JWKS: {published}"


def test_access_token_lasts_900_seconds(session: Reply) -> None:
    _header, claims = decode_jwt(session.body["access_token"])
    assert session.body["expires_in"] == TOKEN_LIFETIME_SECONDS
    assert claims["exp"] - claims["iat"] == TOKEN_LIFETIME_SECONDS


def test_access_token_has_the_expected_issuer_and_audience(
    stack: Stack, session: Reply
) -> None:
    _header, claims = decode_jwt(session.body["access_token"])
    assert claims["iss"] == f"{stack.api_url}/auth/v1"
    assert claims["aud"] == "authenticated"


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/rest/v1/", None),
        ("GET", "/rest/v1/chess_accounts?select=auto_sync_until", None),
        ("POST", "/rest/v1/rpc/due_auto_syncs", {"max_rows": 5}),
        (
            "POST",
            "/rest/v1/rpc/verify_chess_account",
            {"site": "lichess", "username": "someone"},
        ),
        ("POST", "/graphql/v1", GRAPHQL_PING),
    ],
)
def test_the_data_api_returns_no_data_to_a_signed_in_user(
    stack: Stack, session: Reply, method: str, path: str, body: dict[str, Any] | None
) -> None:
    reply = stack.request(method, path, body=body, token=session.body["access_token"])
    assert reply.status >= 400, f"{method} {path} answered {reply.status}: {reply.body}"
    assert "data" not in reply.body, f"{method} {path} returned data: {reply.body}"
