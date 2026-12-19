import re

import pytest

from stack_tests.stack import Mail, Reply, SignUp, Stack, new_email

SIGN_UP_LINK = re.compile(
    r"http://localhost:5173/auth/callback#type=signup&token_hash=[0-9a-f]{56}\b"
)
LINK_OR_CODE = re.compile(r"https?:|href|\d{6,}", re.IGNORECASE)
MAGIC_LINK_SUBJECT = re.compile(r"chrainer\.ai doesn't sign in by email")
EMAIL_CHANGE_SUBJECT = re.compile(
    r"chrainer\.ai doesn't change email addresses by email"
)


def assert_no_link_and_no_code(mail: Mail) -> None:
    for body in (mail.text, mail.html):
        found = LINK_OR_CODE.search(body)
        assert found is None, f"{mail.subject!r} holds {found.group(0)!r}: {body}"


def test_the_sign_up_email_has_one_link_with_the_token_hash_after_the_hash_sign(
    stack: Stack, sign_up: SignUp
) -> None:
    mail = stack.wait_for_email(sign_up.email, re.compile(r"Confirm your email.*"))

    assert len(SIGN_UP_LINK.findall(mail.text)) == 1, mail.text
    assert mail.text.count("http") == 1, mail.text
    assert "one hour" in mail.text
    assert "ignore this email" in mail.text


@pytest.mark.usefixtures("session")
def test_a_magic_link_request_sent_straight_to_supabase_emails_no_link_and_no_code(
    stack: Stack, sign_up: SignUp
) -> None:
    reply = stack.request(
        "POST", "/auth/v1/otp", body={"email": sign_up.email, "create_user": False}
    )
    assert reply.status == 200, f"The magic link request was refused: {reply}"

    mail = stack.wait_for_email(sign_up.email, MAGIC_LINK_SUBJECT)

    assert_no_link_and_no_code(mail)


def test_an_email_change_request_emails_no_link_and_no_code_to_both_addresses(
    stack: Stack, sign_up: SignUp, session: Reply
) -> None:
    new_address = new_email()
    reply = stack.request(
        "PUT",
        "/auth/v1/user",
        body={"email": new_address},
        token=session.body["access_token"],
    )
    assert reply.status == 200, f"The email change was refused: {reply}"

    for address in (sign_up.email, new_address):
        mail = stack.wait_for_email(address, EMAIL_CHANGE_SUBJECT)
        assert_no_link_and_no_code(mail)
