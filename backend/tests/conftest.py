from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.support import (
    FakeCounter,
    JwksServer,
    Signer,
    build_app,
    jwks_server,
    settings_for,
)

CLIENT_ADDRESS = ("203.0.113.9", 50000)


@pytest.fixture
def signer() -> Signer:
    return Signer()


@pytest.fixture
def jwks(signer: Signer) -> Iterator[JwksServer]:
    with jwks_server(signer) as server:
        yield server


@pytest.fixture
def counter() -> FakeCounter:
    return FakeCounter()


@pytest.fixture
def client(jwks: JwksServer, counter: FakeCounter) -> Iterator[TestClient]:
    app = build_app(settings_for(jwks.url), counter)
    with TestClient(app, client=CLIENT_ADDRESS, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def token(signer: Signer, jwks: JwksServer) -> str:
    return signer.token(jwks.url)
