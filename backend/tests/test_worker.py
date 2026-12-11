import sys
from pathlib import Path
from typing import Any

import pytest
from redis import Redis
from rq.worker import SpawnWorker, Worker

from app import maia_files, worker
from app.engine import EngineUnavailable
from app.openings import BookError

CANARY = "canary-5d27c"
ENV = {
    "ENVIRONMENT": "development",
    "DATABASE_URL": "postgresql+pg8000://app_api:pw@127.0.0.1:1/postgres",
    "SUPABASE_URL": "http://127.0.0.1:54321",
    "SUPABASE_PUBLISHABLE_KEY": "not-a-real-key",
    "WEB_ORIGIN": "http://localhost:5173",
    "REDIS_URL": "redis://127.0.0.1:1/0",
}


class FakeWorker:
    started: list["FakeWorker"] = []

    def __init__(self, queues: list[Any], **options: Any) -> None:
        self.queues = queues
        self.options = options
        self.worked = False

    def work(self) -> None:
        self.worked = True
        FakeWorker.started.append(self)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeWorker.started = []
    for name in (*ENV, "DATABASE_CA_FILE", "IMPORT_USER_AGENT", "RQ_REDIS_URL"):
        monkeypatch.delenv(name, raising=False)


def pick_fake(environment: str) -> Any:
    return FakeWorker


def set_env(monkeypatch: pytest.MonkeyPatch, **changes: str) -> None:
    for name, value in {**ENV, **changes}.items():
        monkeypatch.setenv(name, value)


def test_development_on_macos_uses_the_spawning_worker_and_elsewhere_the_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert worker.worker_class("development") is SpawnWorker

    for platform in ("linux", "freebsd14"):
        monkeypatch.setattr(sys, "platform", platform)
        assert worker.worker_class("development") is Worker


def test_production_on_linux_uses_the_default_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")

    assert worker.worker_class("production") is Worker


@pytest.mark.parametrize("platform", ["darwin", "freebsd14", "win32", "cygwin"])
def test_production_refuses_to_pick_a_worker_off_linux(
    monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    monkeypatch.setattr(sys, "platform", platform)

    with pytest.raises(worker.WorkerPlatformError, match="Linux"):
        worker.worker_class("production")


def test_the_sync_worker_listens_to_sync_before_sync_auto_with_json_and_the_env_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch, REDIS_URL="redis://127.0.0.1:6390/3")
    seen: list[str] = []
    monkeypatch.setattr(sys, "argv", ["worker", "--url", f"redis://{CANARY}:1/0"])

    def from_url(cls: type[Redis], url: str) -> Redis:
        seen.append(url)
        return Redis()

    monkeypatch.setattr(Redis, "from_url", classmethod(from_url))

    worker.start("sync", pick_fake)

    [started] = FakeWorker.started
    assert seen == ["redis://127.0.0.1:6390/3"]
    assert [queue.name for queue in started.queues] == ["sync", "sync-auto"]
    assert started.options["serializer"] == "json"
    assert started.options["log_job_description"] is False
    assert all(
        started.options["connection"] is queue.connection for queue in started.queues
    )


def test_main_starts_the_queue_it_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[str] = []
    monkeypatch.setattr(worker, "start", started.append)
    monkeypatch.setattr(sys, "argv", ["worker", "analysis"])

    worker.main()

    assert started == ["analysis"]


@pytest.mark.parametrize("argv", [[], ["other"], ["sync", "analysis"], ["--url", "x"]])
def test_the_worker_needs_exactly_one_known_queue_name(
    monkeypatch: pytest.MonkeyPatch, argv: list[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["worker", *argv])
    monkeypatch.setattr(worker, "start", lambda queue: pytest.fail("started"))

    with pytest.raises(SystemExit) as stopped:
        worker.main()

    assert stopped.value.code == 2


def test_a_missing_or_unsafe_setting_stops_the_worker_without_printing_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(
        monkeypatch,
        REDIS_URL=f"http://{CANARY}:{CANARY}@example.com/0",
        DATABASE_URL=f"mysql://{CANARY}",
    )
    monkeypatch.delenv("SUPABASE_URL")

    with pytest.raises(SystemExit) as stopped:
        worker.start("sync", pick_fake)

    message = str(stopped.value)
    assert message.startswith("Cannot start: Invalid settings:")
    for name in ("REDIS_URL", "DATABASE_URL", "SUPABASE_URL"):
        assert f"{name}:" in message
    assert CANARY not in message
    assert FakeWorker.started == []


def test_a_database_without_a_checked_certificate_stops_the_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(
        monkeypatch,
        ENVIRONMENT="production",
        DATABASE_URL="postgresql+pg8000://app_api:pw@db.example.com:5432/postgres",
        SUPABASE_URL="https://abc.supabase.co",
        WEB_ORIGIN="https://app.example.com",
        REDIS_URL="rediss://:pw@redis.example.com:6380/0",
        IMPORT_USER_AGENT="chess-coach/1.0 (+https://app.example.com)",
    )

    with pytest.raises(SystemExit) as stopped:
        worker.start("sync", pick_fake)

    assert "CA certificate" in str(stopped.value)
    assert FakeWorker.started == []


def test_the_analysis_worker_listens_to_analysis_then_play_after_checking_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    checks: list[str] = []
    monkeypatch.setattr(worker, "check_engine", lambda: checks.append("checked"))

    worker.start("analysis", pick_fake)

    [started] = FakeWorker.started
    assert checks == ["checked"]
    assert [queue.name for queue in started.queues] == ["analysis", "play"]
    assert started.options["serializer"] == "json"
    assert started.options["log_job_description"] is False
    assert {queue.connection for queue in started.queues} == {
        started.options["connection"]
    }


def test_the_analysis_worker_refuses_to_start_on_the_wrong_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)

    def wrong() -> None:
        raise EngineUnavailable("Need Stockfish 19, but the engine is 'Stockfish 18'.")

    monkeypatch.setattr(worker, "check_engine", wrong)

    with pytest.raises(SystemExit) as stopped:
        worker.start("analysis", pick_fake)

    assert str(stopped.value) == (
        "Cannot start: Need Stockfish 19, but the engine is 'Stockfish 18'."
    )
    assert FakeWorker.started == []


def test_the_sync_worker_does_not_need_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    monkeypatch.setattr(worker, "check_engine", lambda: pytest.fail("checked"))

    worker.start("sync", pick_fake)

    assert len(FakeWorker.started) == 1


PRODUCTION_ENV = {
    "ENVIRONMENT": "production",
    "SUPABASE_URL": "https://abc.supabase.co",
    "WEB_ORIGIN": "https://app.example.com",
    "REDIS_URL": "redis://default:pw@redis.railway.internal:6379/0",
    "IMPORT_USER_AGENT": "chess-coach/1.0 (+https://app.example.com)",
}


@pytest.mark.parametrize("queue", ["sync", "analysis"])
@pytest.mark.parametrize("platform", ["darwin", "freebsd14"])
def test_a_production_worker_off_linux_stops_before_connecting_to_anything(
    monkeypatch: pytest.MonkeyPatch, queue: str, platform: str
) -> None:
    set_env(monkeypatch, **PRODUCTION_ENV)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(worker, "check_engine", lambda: pytest.fail("checked"))
    monkeypatch.setattr(Redis, "from_url", lambda url: pytest.fail("connected"))

    with pytest.raises(SystemExit) as stopped:
        worker.start(queue)

    assert str(stopped.value).startswith("Cannot start: ")
    assert "Linux" in str(stopped.value)
    assert "railway" not in str(stopped.value)


@pytest.mark.parametrize("queue", ["sync", "analysis"])
def test_a_production_worker_on_linux_is_given_the_default_worker_class(
    monkeypatch: pytest.MonkeyPatch, queue: str
) -> None:
    set_env(monkeypatch, **PRODUCTION_ENV)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(worker, "check_engine", lambda: None)
    monkeypatch.setattr(worker, "check_models", lambda environment: None)
    picked: list[type] = []

    def pick(environment: str) -> Any:
        picked.append(worker.worker_class(environment))
        return FakeWorker

    worker.start(queue, pick)

    assert picked == [Worker]
    assert len(FakeWorker.started) == 1


@pytest.mark.parametrize("queue", ["sync", "analysis"])
@pytest.mark.parametrize("value", [None, "", "chess-coach-import/1.0"])
def test_a_production_worker_refuses_the_default_user_agent_naming_only_the_setting(
    monkeypatch: pytest.MonkeyPatch, queue: str, value: str | None
) -> None:
    env = {**PRODUCTION_ENV}
    del env["IMPORT_USER_AGENT"]
    set_env(monkeypatch, **env)
    if value is not None:
        monkeypatch.setenv("IMPORT_USER_AGENT", value)
    monkeypatch.setattr(worker, "check_engine", lambda: None)

    with pytest.raises(SystemExit) as stopped:
        worker.start(queue, pick_fake)

    assert "IMPORT_USER_AGENT: " in str(stopped.value)
    assert "chess-coach-import" not in str(stopped.value)
    assert FakeWorker.started == []


def test_the_analysis_worker_checks_the_models_for_its_environment_after_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    steps: list[str] = []
    monkeypatch.setattr(worker, "check_engine", lambda: steps.append("engine"))
    monkeypatch.setattr(
        worker, "check_models", lambda environment: steps.append(environment)
    )

    worker.start("analysis", pick_fake)

    assert steps == ["engine", "development"]
    assert len(FakeWorker.started) == 1


def test_a_production_analysis_worker_refuses_to_start_without_both_models(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    set_env(monkeypatch, **PRODUCTION_ENV)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(worker, "check_engine", lambda: None)
    monkeypatch.setattr(maia_files, "MODELS_DIR", tmp_path)
    (tmp_path / "blitz.onnx").write_bytes(b"model")
    monkeypatch.setattr(Redis, "from_url", lambda url: pytest.fail("connected"))

    with pytest.raises(SystemExit) as stopped:
        worker.start("analysis", pick_fake)

    assert str(stopped.value) == "Cannot start: Missing Maia-2 model files: rapid"
    assert FakeWorker.started == []


def test_the_sync_worker_does_not_need_the_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    monkeypatch.setattr(
        worker, "check_models", lambda environment: pytest.fail("checked")
    )

    worker.start("sync", pick_fake)

    assert len(FakeWorker.started) == 1


def test_the_sync_worker_builds_the_opening_lookup_before_it_listens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    built: list[str] = []
    monkeypatch.setattr(worker, "book", lambda: built.append("built"))

    worker.start("sync", pick_fake)

    assert built == ["built"]
    assert [queue.name for queue in FakeWorker.started[0].queues] == [
        "sync",
        "sync-auto",
    ]


def test_the_analysis_worker_does_not_need_the_opening_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    monkeypatch.setattr(worker, "check_engine", lambda: None)
    monkeypatch.setattr(worker, "book", lambda: pytest.fail("built"))

    worker.start("analysis", pick_fake)

    assert len(FakeWorker.started) == 1


def test_bad_opening_data_stops_the_sync_worker_before_it_takes_a_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)

    def bad() -> None:
        raise BookError("a.tsv, line 7: a move is not legal")

    monkeypatch.setattr(worker, "book", bad)

    with pytest.raises(SystemExit) as stopped:
        worker.start("sync", pick_fake)

    assert str(stopped.value) == "Cannot start: a.tsv, line 7: a move is not legal"
    assert FakeWorker.started == []
