from collections.abc import Iterator
from typing import cast
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.deps import open_session
from tests.support import (
    FakeCounter,
    FakeDatabase,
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


@pytest.fixture
def session(client: TestClient) -> Iterator[MagicMock]:
    stand_in = MagicMock()

    def open_stand_in() -> Iterator[MagicMock]:
        yield stand_in

    app = cast(FastAPI, client.app)
    app.dependency_overrides[open_session] = open_stand_in
    app.state.database = FakeDatabase(stand_in)
    yield stand_in
    app.dependency_overrides.clear()
