import base64
import hashlib
import hmac
import json
import time
from collections.abc import Callable
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa
from fastapi.testclient import TestClient

from app import auth
from tests.support import (
    FakeCounter,
    JwksServer,
    Signer,
    build_app,
    jwks_server,
    settings_for,
    user_of,
)

Forge = Callable[[Signer, str], str]


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def hs256_with_public_key(signer: Signer, issuer: str) -> str:
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": signer.kid}).encode())
    claims = {
        "iss": f"{issuer}/auth/v1",
        "aud": "authenticated",
        "sub": str(uuid4()),
        "role": "authenticated",
        "exp": int(time.time()) + 900,
    }
    body = b64(json.dumps(claims).encode())
    public = json.dumps(signer.jwk()).encode()
    signature = hmac.new(public, f"{header}.{body}".encode(), hashlib.sha256).digest()
    return f"{header}.{body}.{b64(signature)}"


def unsigned(signer: Signer, issuer: str) -> str:
    header = b64(json.dumps({"alg": "none", "typ": "JWT", "kid": signer.kid}).encode())
    claims = {
        "iss": f"{issuer}/auth/v1",
        "aud": "authenticated",
        "sub": str(uuid4()),
        "role": "authenticated",
        "exp": int(time.time()) + 900,
    }
    return f"{header}.{b64(json.dumps(claims).encode())}."


def claims_forge(**kwargs: Any) -> Forge:
    drop = kwargs.pop("drop", ())
    return lambda signer, issuer: signer.token(issuer, drop=drop, **kwargs)


def expired() -> Forge:
    return claims_forge(exp=int(time.time()) - 60, iat=int(time.time()) - 960)


REJECTED: dict[str, Forge] = {
    "expired": expired(),
    "missing exp": claims_forge(drop=("exp",)),
    "wrong issuer": claims_forge(iss="https://evil.example.com/auth/v1"),
    "missing issuer": claims_forge(drop=("iss",)),
    "wrong audience": claims_forge(aud="anon"),
    "missing audience": claims_forge(drop=("aud",)),
    "wrong key": lambda signer, issuer: Signer(signer.kid).token(issuer),
    "unknown kid": lambda signer, issuer: signer.token(issuer, kid="no-such-key"),
    "no kid": lambda signer, issuer: jwt.encode(
        {"iss": f"{issuer}/auth/v1", "aud": "authenticated", "sub": str(uuid4())}
        | {"role": "authenticated", "exp": int(time.time()) + 900},
        signer.private,
        algorithm="ES256",
    ),
    "alg none": unsigned,
    "HS256 signed with the public key": hs256_with_public_key,
    "missing sub": claims_forge(drop=("sub",)),
    "sub that is not a uuid": claims_forge(sub="not-a-uuid"),
    "sub that is a number": claims_forge(sub=12345),
    "role anon": claims_forge(role="anon"),
    "role service_role": claims_forge(role="service_role"),
    "missing role": claims_forge(drop=("role",)),
    "anonymous user": claims_forge(is_anonymous=True),
    "anonymous user as text": claims_forge(is_anonymous="true"),
    "not before in the future": claims_forge(nbf=int(time.time()) + 600),
    "issued 60 seconds ahead": lambda signer, issuer: signer.token(
        issuer, iat=int(time.time()) + 60
    ),
    "garbage": lambda signer, issuer: "not.a.token",
    "empty segments": lambda signer, issuer: "..",
}


def assert_plain_401(response: Any) -> None:
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    body = response.json()
    assert body["success"] is False
    assert body["data"] is None
    assert body["error"]["code"] == "unauthorized"
    assert set(body["error"]) == {"code", "message", "request_id"}


def get(client: TestClient, token: str | None, scheme: str = "Bearer") -> Any:
    headers = {} if token is None else {"Authorization": f"{scheme} {token}"}
    return client.get("/test/whoami", headers=headers)


def test_a_valid_token_gives_the_endpoint_the_user_id_and_nothing_else(
    client: TestClient, token: str
) -> None:
    response = get(client, token)

    assert response.status_code == 200
    assert response.json()["data"] == {"user_id": str(user_of(token))}


@pytest.mark.parametrize("name", REJECTED)
def test_a_bad_token_gets_the_same_plain_401(
    client: TestClient, signer: Signer, jwks: JwksServer, name: str
) -> None:
    response = get(client, REJECTED[name](signer, jwks.url))

    assert_plain_401(response)


def test_every_rejection_has_the_same_body_apart_from_the_request_id(
    client: TestClient, signer: Signer, jwks: JwksServer
) -> None:
    bodies = set()
    for forge in REJECTED.values():
        error = get(client, forge(signer, jwks.url)).json()["error"]
        bodies.add((error["code"], error["message"]))

    assert len(bodies) == 1


@pytest.mark.parametrize(
    "header",
    [None, "", "Bearer", "Bearer ", "Basic abc", "Token abc", "abc", "Bearer a b"],
)
def test_a_missing_or_malformed_authorization_header_gets_401(
    client: TestClient, header: str | None
) -> None:
    headers = {} if header is None else {"Authorization": header}

    assert_plain_401(client.get("/test/whoami", headers=headers))


def test_a_clock_difference_of_a_few_seconds_is_tolerated(
    client: TestClient, signer: Signer, jwks: JwksServer
) -> None:
    now = int(time.time())
    ahead = signer.token(jwks.url, iat=now + 5)
    just_expired = signer.token(jwks.url, iat=now - 905, exp=now - 5)

    assert get(client, ahead).status_code == 200
    assert get(client, just_expired).status_code == 200


def test_the_clock_leeway_is_at_most_ten_seconds(
    client: TestClient, signer: Signer, jwks: JwksServer
) -> None:
    now = int(time.time())
    expired_long_ago = signer.token(jwks.url, iat=now - 930, exp=now - 15)

    assert auth.LEEWAY_SECONDS <= 10
    assert_plain_401(get(client, expired_long_ago))


def test_the_bearer_scheme_is_case_insensitive(client: TestClient, token: str) -> None:
    assert get(client, token, scheme="bearer").status_code == 200


def test_a_key_that_cannot_be_fetched_gives_503_not_401(
    signer: Signer, counter: FakeCounter
) -> None:
    with jwks_server(signer) as server:
        token = signer.token(server.url)
        app = build_app(settings_for(server.url), counter)
    with TestClient(app) as client:
        response = get(client, token)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "www-authenticate" not in response.headers


def test_a_key_server_that_answers_500_gives_503(
    signer: Signer, jwks: JwksServer, token: str, client: TestClient
) -> None:
    jwks.status = 500

    assert get(client, token).status_code == 503


def test_a_key_server_that_is_too_slow_gives_503(
    signer: Signer, counter: FakeCounter, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(auth, "JWKS_TIMEOUT_SECONDS", 0.3)
    with jwks_server(signer) as server:
        server.delay = 1.5
        app = build_app(settings_for(server.url), counter)
        with TestClient(app) as client:
            started = time.monotonic()
            response = get(client, signer.token(server.url))
            elapsed = time.monotonic() - started

    assert response.status_code == 503
    assert elapsed < 1.4


def test_the_key_fetch_timeout_is_five_seconds() -> None:
    assert auth.JWKS_TIMEOUT_SECONDS == 5
    assert auth.JWKS_LIFESPAN_SECONDS <= 600


def test_an_empty_key_set_is_a_401_because_only_connection_errors_are_503(
    client: TestClient, jwks: JwksServer, token: str
) -> None:
    jwks.keys = []

    assert_plain_401(get(client, token))


def test_keys_are_cached_between_requests(
    client: TestClient, jwks: JwksServer, token: str
) -> None:
    for _ in range(5):
        assert get(client, token).status_code == 200

    assert jwks.requests == 1


def test_unknown_key_ids_cannot_force_a_fetch_on_every_request(
    client: TestClient, signer: Signer, jwks: JwksServer
) -> None:
    for _ in range(10):
        forged = signer.token(jwks.url, kid=uuid4().hex)
        assert_plain_401(get(client, forged))

    assert jwks.requests == 1


def test_the_key_url_comes_from_our_config_never_from_the_token(
    client: TestClient, signer: Signer, jwks: JwksServer
) -> None:
    other = Signer()
    with jwks_server(other) as evil:
        forged = jwt.encode(
            {
                "iss": f"{jwks.url}/auth/v1",
                "aud": "authenticated",
                "sub": str(uuid4()),
                "role": "authenticated",
                "exp": int(time.time()) + 900,
            },
            other.private,
            algorithm="ES256",
            headers={"kid": other.kid, "jku": f"{evil.url}/jwks"},
        )

        response = get(client, forged)

        assert_plain_401(response)
        assert evil.requests == 0


def test_an_unexpected_error_is_still_a_plain_401(
    client: TestClient, token: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*args: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(
        client.app.state.verifier._keys,  # type: ignore[attr-defined]
        "get_signing_key_from_jwt",
        explode,
    )

    assert_plain_401(get(client, token))


OTHER_KEYS: dict[str, Callable[[], Any]] = {
    "RS256": lambda: rsa.generate_private_key(public_exponent=65537, key_size=2048),
    "EdDSA": ed25519.Ed25519PrivateKey.generate,
    "ES384": lambda: ec.generate_private_key(ec.SECP384R1()),
}


@pytest.mark.parametrize("algorithm", OTHER_KEYS)
def test_a_valid_token_signed_by_a_key_of_another_algorithm_is_refused(
    client: TestClient, jwks: JwksServer, signer: Signer, token: str, algorithm: str
) -> None:
    key = OTHER_KEYS[algorithm]()
    jwk = jwt.get_algorithm_by_name(algorithm).to_jwk(key.public_key(), as_dict=True)
    jwks.keys = [signer.jwk(), {**jwk, "kid": "other", "alg": algorithm, "use": "sig"}]
    claims = jwt.decode(token, options={"verify_signature": False})
    other = jwt.encode(claims, key, algorithm=algorithm, headers={"kid": "other"})

    assert get(client, token).status_code == 200
    assert_plain_401(get(client, other))
