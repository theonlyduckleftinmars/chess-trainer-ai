import threading
import time
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis import Redis

import app.main
from app.explainer_gateway import GatewayExplainer
from app.jobs import RqPlayQueue, RqSyncQueue
from app.main import app_from_env, create_app
from tests.support import DATABASE_URL, FakeCounter, settings_for

CANARY = "canary-55aa1"
ENV = {
    "ENVIRONMENT": "development",
    "DATABASE_URL": DATABASE_URL,
    "SUPABASE_URL": "http://127.0.0.1:54321",
    "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
    "WEB_ORIGIN": "http://localhost:5173",
    "REDIS_URL": "redis://127.0.0.1:1/0",
}


def use_env(monkeypatch: pytest.MonkeyPatch, **env: str) -> None:
    for name in (*ENV, "LLM_PROVIDER", "GATEWAY_URL", "GATEWAY_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    for name, value in {**ENV, **env}.items():
        monkeypatch.setenv(name, value)


def test_the_factory_builds_the_app_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(monkeypatch)

    assert isinstance(app_from_env(), FastAPI)


def test_the_factory_gives_the_app_no_explainer_unless_the_provider_is_the_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(monkeypatch)
    assert app_from_env().state.explainer is None

    use_env(
        monkeypatch,
        LLM_PROVIDER="gateway",
        GATEWAY_URL="http://localhost:8081",
        GATEWAY_TOKEN=CANARY * 4,
    )
    held = app_from_env().state.explainer

    assert isinstance(held, GatewayExplainer)
    assert (held.provider, held.model) == ("gateway", "explain")
    assert CANARY not in repr(held)


def test_the_gateway_provider_without_its_url_or_token_stops_the_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(monkeypatch, LLM_PROVIDER="gateway")

    with pytest.raises(SystemExit) as stopped:
        app_from_env()

    assert "GATEWAY_URL: must be set when LLM_PROVIDER is gateway" in str(stopped.value)
    assert "GATEWAY_TOKEN: must be set when LLM_PROVIDER is gateway" in str(
        stopped.value
    )


def test_turning_only_the_provider_off_starts_the_app_with_no_explainer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(
        monkeypatch,
        LLM_PROVIDER="none",
        GATEWAY_URL="http://localhost:8081",
        GATEWAY_TOKEN=CANARY * 4,
    )

    assert app_from_env().state.explainer is None


def test_a_bad_gateway_token_stops_the_app_even_with_no_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(monkeypatch, GATEWAY_TOKEN=CANARY)

    with pytest.raises(SystemExit) as stopped:
        app_from_env()

    assert "GATEWAY_TOKEN: must be 43 to 256 letters" in str(stopped.value)
    assert CANARY not in str(stopped.value)


def test_missing_settings_stop_the_app_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(monkeypatch)
    monkeypatch.delenv("REDIS_URL")

    with pytest.raises(SystemExit) as stopped:
        app_from_env()

    assert "REDIS_URL: is not set" in str(stopped.value)


def test_unsafe_settings_stop_the_app_without_printing_the_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(
        monkeypatch,
        ENVIRONMENT="production",
        REDIS_URL=f"redis://:{CANARY}@{CANARY}.example.com",
    )

    with pytest.raises(SystemExit) as stopped:
        app_from_env()

    assert CANARY not in str(stopped.value)
    assert "REDIS_URL" in str(stopped.value)


def test_production_refuses_the_default_import_user_agent_and_the_app_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(
        monkeypatch,
        ENVIRONMENT="production",
        SUPABASE_URL="https://abc.supabase.co",
        WEB_ORIGIN="https://app.example.com",
        REDIS_URL="redis://:pw@redis.railway.internal:6379/0",
    )
    monkeypatch.delenv("IMPORT_USER_AGENT", raising=False)

    with pytest.raises(SystemExit) as stopped:
        app_from_env()

    message = str(stopped.value)
    assert "IMPORT_USER_AGENT: " in message
    assert "chess-coach-import" not in message


def test_a_remote_database_without_a_ca_file_stops_the_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_env(
        monkeypatch,
        DATABASE_URL=f"postgresql+pg8000://app_api:{CANARY}@db.example.com/postgres",
    )

    with pytest.raises(SystemExit) as stopped:
        app_from_env()

    assert "CA certificate" in str(stopped.value)
    assert CANARY not in str(stopped.value)


def test_a_ca_file_that_is_not_a_certificate_stops_the_app(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "ca.pem"
    path.write_text("not a certificate")
    use_env(
        monkeypatch,
        DATABASE_URL=f"postgresql+pg8000://app_api:{CANARY}@127.0.0.1/postgres",
        DATABASE_CA_FILE=str(path),
    )

    with pytest.raises(SystemExit) as stopped:
        app_from_env()

    assert CANARY not in str(stopped.value)


def test_nothing_is_built_at_import_time() -> None:
    import app.main

    assert not hasattr(app.main, "app")


def test_create_app_takes_the_settings_it_is_given() -> None:
    first = create_app(settings_for("http://127.0.0.1:1"), FakeCounter())
    second = create_app(settings_for("http://127.0.0.1:2"), FakeCounter())

    assert first.state.verifier is not second.state.verifier
    assert first.state.settings.supabase_url == "http://127.0.0.1:1"


def test_the_sync_queue_is_built_from_the_redis_setting_and_closed_at_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    urls: list[str] = []
    closed: list[bool] = []

    class Connection(Redis):
        def close(self, *args: Any, **kwargs: Any) -> None:
            closed.append(True)

    def connect(url: str) -> Redis:
        urls.append(url)
        return Connection.from_url(url)

    monkeypatch.setattr(app.main, "api_connection", connect)

    with TestClient(create_app(settings_for("http://127.0.0.1:1"), FakeCounter())) as c:
        queue = cast(FastAPI, c.app).state.sync_queue
        assert isinstance(queue, RqSyncQueue)
        assert isinstance(cast(FastAPI, c.app).state.play_queue, RqPlayQueue)
        assert closed == []

    assert urls == ["redis://127.0.0.1:1/0"]
    assert closed == [True]


def keep_warm_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "database-keep-warm"]


def test_the_database_is_kept_warm_while_the_app_runs_and_not_after_shutdown() -> None:
    app = create_app(settings_for("http://127.0.0.1:1"), FakeCounter())
    before = len(keep_warm_threads())

    with TestClient(app):
        assert len(keep_warm_threads()) == before + 1

    deadline = time.monotonic() + 5
    while len(keep_warm_threads()) > before and time.monotonic() < deadline:
        time.sleep(0.01)
    assert len(keep_warm_threads()) == before
