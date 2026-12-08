from uuid import UUID

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.db import Database
from stack_tests.api import ApiProcess
from stack_tests.data import Seeded, World, seed
from stack_tests.stack import Reply, SignUp, Stack, decode_jwt

pytestmark = pytest.mark.usefixtures("clean_limits")


def call(
    api: ApiProcess, method: str, path: str, token: str | None = None
) -> httpx2.Response:
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    return httpx2.request(method, f"{api.url}{path}", headers=headers, timeout=10)


@pytest.fixture(scope="module")
def own_rows(database: Database, signed_in_user: UUID) -> Seeded:
    return seed(database, signed_in_user)


def test_a_real_token_reaches_that_users_rows_and_nobody_elses(
    api: ApiProcess,
    access_token: str,
    own_rows: Seeded,
    world: World,
    signed_in_user: UUID,
) -> None:
    response = call(api, "GET", "/test/games", access_token)

    assert response.status_code == 200
    rows = response.json()["data"]
    assert {row["id"] for row in rows} == {
        str(own_rows.game_id),
        str(own_rows.spare_game_id),
    }
    assert {row["user_id"] for row in rows} == {str(signed_in_user)}


def test_another_users_game_is_a_404_and_your_own_is_found(
    api: ApiProcess, access_token: str, own_rows: Seeded, world: World
) -> None:
    for other in (world.a, world.b):
        response = call(api, "GET", f"/test/games/{other.game_id}", access_token)

        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"
    assert (
        call(api, "GET", f"/test/games/{own_rows.game_id}", access_token).status_code
        == 200
    )


def test_the_request_runs_as_authenticated_with_the_users_id_and_a_timeout(
    api: ApiProcess, access_token: str, signed_in_user: UUID
) -> None:
    data = call(api, "GET", "/test/identity", access_token).json()["data"]

    assert data == {
        "role": "authenticated",
        "uid": str(signed_in_user),
        "statement_timeout": "10s",
    }


def test_the_transaction_commits_before_the_answer_and_rolls_back_on_an_error(
    api: ApiProcess, access_token: str, own_rows: Seeded
) -> None:
    failed = call(api, "POST", "/test/accounts/rollback", access_token)
    assert failed.status_code == 404
    assert "gone" not in call(api, "GET", "/test/accounts", access_token).json()["data"]

    created = call(api, "POST", "/test/accounts", access_token)
    assert created.status_code == 200
    names = call(api, "GET", "/test/accounts", access_token).json()["data"]
    assert "kept" in names
    assert "gone" not in names


def test_the_transaction_is_committed_before_the_response_starts(
    api: ApiProcess, access_token: str, own_rows: Seeded
) -> None:
    response = call(api, "POST", "/test/commit-order", access_token)

    assert response.status_code == 200
    assert response.text == "visible"


def test_without_a_token_it_is_a_401(api: ApiProcess) -> None:
    response = call(api, "GET", "/test/games")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_a_real_token_with_one_changed_character_is_a_401(
    api: ApiProcess, access_token: str
) -> None:
    head, body, signature = access_token.split(".")
    swapped = "A" if signature[0] != "A" else "B"
    tampered = ".".join([head, body, swapped + signature[1:]])

    assert call(api, "GET", "/test/read", tampered).status_code == 401


def test_a_token_signed_by_another_key_under_the_real_key_id_is_a_401(
    api: ApiProcess, access_token: str
) -> None:
    header, claims = decode_jwt(access_token)
    forged = jwt.encode(
        claims,
        ec.generate_private_key(ec.SECP256R1()),
        algorithm="ES256",
        headers={"kid": header["kid"]},
    )

    assert call(api, "GET", "/test/read", forged).status_code == 401


def test_a_signed_out_token_still_works_until_it_expires(
    api: ApiProcess, stack: Stack, sign_up: SignUp, session: Reply
) -> None:
    fresh = stack.sign_in(sign_up.email, sign_up.password)
    token = str(fresh.body["access_token"])
    assert call(api, "GET", "/test/read", token).status_code == 200

    out = httpx2.post(
        f"{stack.api_url}/auth/v1/logout",
        params={"scope": "local"},
        headers={"apikey": stack.publishable_key, "Authorization": f"Bearer {token}"},
        timeout=10,
    )
    assert out.status_code == 204
    assert stack.request("GET", "/auth/v1/user", token=token).status >= 400

    still = call(api, "GET", "/test/read", token)
    assert still.status_code == 200
    assert still.json()["data"] == str(decode_jwt(token)[1]["sub"])
