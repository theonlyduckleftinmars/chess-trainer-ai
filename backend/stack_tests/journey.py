import base64
import hashlib
import re
import secrets
import string
from dataclasses import dataclass, field
from uuid import UUID

from stack_tests.people import Person
from stack_tests.stack import Mail, Reply, Stack, decode_jwt, new_email

PASSWORD_LENGTH = 12
ACCEPTED = (200, 204)
EMAIL_LINK = re.compile(r"#type=(?P<type>\w+)&token_hash=(?P<hash>\w+)")
SIGN_UP_MAIL = re.compile(r"Confirm your email.*")
RESET_MAIL = re.compile(r"Choose a new password.*")


@dataclass(frozen=True)
class Journey:
    person: Person
    replies: dict[str, Reply] = field(repr=False)

    def refused(self) -> list[str]:
        return [n for n, reply in self.replies.items() if reply.status not in ACCEPTED]


def _password() -> str:
    return "".join(
        secrets.choice(string.ascii_lowercase) for _ in range(PASSWORD_LENGTH)
    )


def _user_of(*replies: Reply) -> UUID:
    for reply in replies:
        token = reply.body.get("access_token")
        if isinstance(token, str):
            return UUID(str(decode_jwt(token)[1]["sub"]))
    return UUID(int=0)


def _challenge() -> str:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _pkce() -> dict[str, str]:
    return {"code_challenge": _challenge(), "code_challenge_method": "s256"}


def _open_link(stack: Stack, mail: Mail) -> Reply:
    found = EMAIL_LINK.search(mail.text)
    if found is None:
        return Reply(0, {"error": "the email holds no link"})
    body = {"type": found["type"], "token_hash": found["hash"]}
    return stack.request("POST", "/auth/v1/verify", body=body)


def walk(stack: Stack) -> Journey:
    """Signs a new user up, confirms, signs in, refreshes, resets the password and
    signs out, with the PKCE requests the web app sends. Sign-up and the reset request
    are what make Auth write rows in flow_state.
    """
    email, password, chosen = new_email(), _password(), _password()
    replies: dict[str, Reply] = {}
    replies["sign_up"] = stack.request(
        "POST",
        "/auth/v1/signup",
        body={"email": email, "password": password, **_pkce()},
    )
    mail = stack.wait_for_email(email, SIGN_UP_MAIL)
    replies["confirm"] = _open_link(stack, mail)
    first = stack.sign_in(email, password)
    replies["sign_in"] = first
    replies["refresh"] = stack.request(
        "POST",
        "/auth/v1/token",
        params={"grant_type": "refresh_token"},
        body={"refresh_token": str(first.body.get("refresh_token"))},
    )
    replies["reset_request"] = stack.request(
        "POST", "/auth/v1/recover", body={"email": email, **_pkce()}
    )
    reset = _open_link(stack, stack.wait_for_email(email, RESET_MAIL))
    replies["reset_link"] = reset
    replies["new_password"] = stack.request(
        "PUT",
        "/auth/v1/user",
        body={"password": chosen},
        token=str(reset.body.get("access_token")),
    )
    again = stack.sign_in(email, chosen)
    replies["sign_in_with_new_password"] = again
    other = stack.sign_in(email, chosen)
    replies["second_sign_in"] = other
    replies["sign_out"] = stack.sign_out(str(other.body.get("access_token")))
    token = str(again.body.get("access_token", ""))
    person = Person(_user_of(again, first, other, reset), email, chosen, token)
    return Journey(person, replies)
