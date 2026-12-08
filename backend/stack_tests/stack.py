import base64
import json
import re
import secrets
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx2
import pytest

STATUS_COMMAND = ("--yes", "supabase@3.5.0", "status", "-o", "json")
TIMEOUT_SECONDS = 10.0
MAIL_WAIT_SECONDS = 20.0
TEMPLATE_WAIT_SECONDS = 60.0
TEMPLATE_RETRY_SECONDS = 3.0
TOKEN_FIELDS = frozenset({"access_token", "refresh_token"})
CONFIRM_LINK = re.compile(r"/auth/callback#type=signup&token_hash=([0-9a-f]+)")


class StackUnavailableError(Exception):
    pass


@dataclass(frozen=True)
class Reply:
    status: int
    body: dict[str, Any]

    def has_session(self) -> bool:
        return "access_token" in self.body or "refresh_token" in self.body

    def __repr__(self) -> str:
        # Failure messages print replies, so keep tokens out of test logs.
        shown = {
            k: "<hidden>" if k in TOKEN_FIELDS else v for k, v in self.body.items()
        }
        return f"Reply(status={self.status}, body={shown})"


@dataclass(frozen=True)
class Mail:
    subject: str
    text: str
    html: str


@dataclass(frozen=True)
class SignUp:
    email: str
    password: str
    response: Reply
    sign_in_before_confirming: Reply
    resend_right_away: Reply


@dataclass(frozen=True)
class Stack:
    api_url: str
    publishable_key: str
    mail_url: str
    db_url: str = field(repr=False)
    admin_key: str = field(default="", repr=False)

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        token: str | None = None,
        apikey: str | None = None,
    ) -> Reply:
        headers = {"apikey": apikey or self.publishable_key}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        try:
            response = httpx2.request(
                method,
                self.api_url + path,
                headers=headers,
                params=params,
                json=body,
                timeout=TIMEOUT_SECONDS,
            )
        except httpx2.HTTPError as error:
            pytest.fail(
                f"{method} {path} could not reach the stack: {error}", pytrace=False
            )
        return Reply(response.status_code, _json_object(response))

    def sign_up(self, email: str, password: str) -> Reply:
        return self.request(
            "POST", "/auth/v1/signup", body={"email": email, "password": password}
        )

    def sign_in(self, email: str, password: str) -> Reply:
        return self.request(
            "POST",
            "/auth/v1/token",
            params={"grant_type": "password"},
            body={"email": email, "password": password},
        )

    def create_confirmed_user(self, email: str, password: str) -> Reply:
        """Sends no email, so it does not count against the email limits."""
        if not self.admin_key:
            pytest.fail("`supabase status` printed no admin key", pytrace=False)
        return self.request(
            "POST",
            "/auth/v1/admin/users",
            body={"email": email, "password": password, "email_confirm": True},
            token=self.admin_key,
            apikey=self.admin_key,
        )

    def sign_out(self, token: str) -> Reply:
        return self.request(
            "POST", "/auth/v1/logout", params={"scope": "local"}, token=token
        )

    def resend_confirmation(self, email: str) -> Reply:
        return self.request(
            "POST", "/auth/v1/resend", body={"type": "signup", "email": email}
        )

    def confirm_email(self, email: str) -> None:
        deadline = time.monotonic() + MAIL_WAIT_SECONDS
        token_hash = None
        while token_hash is None:
            token_hash = self._find_token_hash(email)
            if token_hash is None:
                if time.monotonic() > deadline:
                    pytest.fail(
                        f"No confirmation email for {email} reached {self.mail_url} "
                        f"within {MAIL_WAIT_SECONDS:.0f}s",
                        pytrace=False,
                    )
                time.sleep(0.5)
        reply = self.request(
            "POST",
            "/auth/v1/verify",
            body={"type": "signup", "token_hash": token_hash},
        )
        if reply.status != 200:
            pytest.fail(
                f"Verifying the confirmation link answered {reply.status}, "
                f"expected 200: {reply}",
                pytrace=False,
            )

    def email_count(self, email: str) -> int:
        return len(self.emails_to(email))

    def wait_for_our_templates(self) -> None:
        """Auth loads the email templates from Kong, which may start after Auth is
        healthy. Until its next reload (every 10 seconds) it sends the defaults.
        """
        deadline = time.monotonic() + TEMPLATE_WAIT_SECONDS
        while True:
            probe = new_email()
            self.sign_up(probe, secrets.token_hex(8))
            mail = self.wait_for_email(probe, re.compile(r".*"))
            if CONFIRM_LINK.search(mail.text):
                return
            if time.monotonic() > deadline:
                pytest.exit(
                    "The stack sends Supabase's default emails, not the ones in "
                    "supabase/templates. Restart it with `npx supabase@3.5.0 stop` "
                    "and `start`.",
                    returncode=1,
                )
            time.sleep(TEMPLATE_RETRY_SECONDS)

    def _find_token_hash(self, email: str) -> str | None:
        for mail in self.emails_to(email):
            found = CONFIRM_LINK.search(mail.text)
            if found:
                return found.group(1)
        return None

    def wait_for_email(self, email: str, subject: re.Pattern[str]) -> Mail:
        deadline = time.monotonic() + MAIL_WAIT_SECONDS
        while True:
            for mail in self.emails_to(email):
                if subject.fullmatch(mail.subject):
                    return mail
            if time.monotonic() > deadline:
                pytest.fail(
                    f"No email to {email} with a subject matching {subject.pattern!r} "
                    f"reached {self.mail_url} within {MAIL_WAIT_SECONDS:.0f}s",
                    pytrace=False,
                )
            time.sleep(0.5)

    def emails_to(self, email: str) -> list[Mail]:
        mailbox = httpx2.get(
            f"{self.mail_url}/api/v1/search",
            params={"query": f"to:{email}"},
            timeout=TIMEOUT_SECONDS,
        ).json()
        mails = []
        for message in mailbox["messages"]:
            detail = httpx2.get(
                f"{self.mail_url}/api/v1/message/{message['ID']}",
                timeout=TIMEOUT_SECONDS,
            ).json()
            mails.append(Mail(detail["Subject"], detail["Text"], detail["HTML"]))
        return mails


def read_stack() -> Stack:
    npx = shutil.which("npx")
    if npx is None:
        raise StackUnavailableError("`npx` was not found on PATH.")
    try:
        result = subprocess.run(  # noqa: S603 - fixed arguments, no user input
            [npx, *STATUS_COMMAND],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise StackUnavailableError(
            "`supabase status` did not answer in 120s."
        ) from error
    if result.returncode != 0:
        raise StackUnavailableError(
            f"`supabase status` failed: {result.stderr.strip()[-500:]}"
        )
    try:
        values = json.loads(result.stdout)
        stack = Stack(
            values["API_URL"],
            values["PUBLISHABLE_KEY"],
            values["MAILPIT_URL"],
            values["DB_URL"],
            values.get("SERVICE_ROLE_KEY") or values.get("SECRET_KEY") or "",
        )
    except (ValueError, KeyError) as error:
        raise StackUnavailableError(
            f"`supabase status` output is not usable: {error!r}"
        ) from error
    _require_reachable(stack)
    return stack


def _require_reachable(stack: Stack) -> None:
    checks = {
        "Auth": (f"{stack.api_url}/auth/v1/health", {"apikey": stack.publishable_key}),
        "Mail server": (f"{stack.mail_url}/api/v1/info", {}),
    }
    for name, (url, headers) in checks.items():
        try:
            httpx2.get(url, headers=headers, timeout=TIMEOUT_SECONDS).raise_for_status()
        except httpx2.HTTPError as error:
            raise StackUnavailableError(
                f"{name} is not answering at {url}: {error}"
            ) from error


def new_email() -> str:
    """A fresh address each call, so the per-address 60 second limit never applies."""
    return f"stack-test-{uuid.uuid4().hex}@example.com"


def decode_jwt(token: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The signature is not checked here."""
    header, claims, _signature = token.split(".")
    return _decode_part(header), _decode_part(claims)


def _decode_part(part: str) -> dict[str, Any]:
    decoded: dict[str, Any] = json.loads(
        base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    )
    return decoded


def _json_object(response: httpx2.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {"raw": response.text[:200]}
    return body if isinstance(body, dict) else {"raw": body}
