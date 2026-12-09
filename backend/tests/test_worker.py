import sys
from typing import Any

import pytest
from redis import Redis
from rq.worker import SpawnWorker, Worker

from app import worker
from app.engine import EngineUnavailable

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


def set_env(monkeypatch: pytest.MonkeyPatch, **changes: str) -> None:
    for name, value in {**ENV, **changes}.items():
        monkeypatch.setenv(name, value)


def test_macos_uses_the_spawning_worker_and_everything_else_the_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    assert worker.worker_class() is SpawnWorker

    for platform in ("linux", "freebsd14"):
        monkeypatch.setattr(sys, "platform", platform)
        assert worker.worker_class() is Worker


def test_the_worker_listens_to_the_sync_queue_with_json_and_the_env_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch, REDIS_URL="redis://127.0.0.1:6390/3")
    seen: list[str] = []
    monkeypatch.setattr(sys, "argv", ["worker", "--url", f"redis://{CANARY}:1/0"])

    def from_url(cls: type[Redis], url: str) -> Redis:
        seen.append(url)
        return Redis()

    monkeypatch.setattr(Redis, "from_url", classmethod(from_url))

    worker.start(FakeWorker, "sync")  # type: ignore[arg-type]

    [started] = FakeWorker.started
    assert seen == ["redis://127.0.0.1:6390/3"]
    assert [queue.name for queue in started.queues] == ["sync"]
    assert started.options["serializer"] == "json"
    assert started.options["log_job_description"] is False
    assert started.options["connection"] is started.queues[0].connection


def test_main_starts_the_class_for_this_platform(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    started: list[tuple[type, str]] = []

    def record(cls: type, queue: str) -> None:
        started.append((cls, queue))

    monkeypatch.setattr(worker, "worker_class", lambda: FakeWorker)
    monkeypatch.setattr(worker, "start", record)
    monkeypatch.setattr(sys, "argv", ["worker", "analysis"])

    worker.main()

    assert started == [(FakeWorker, "analysis")]


@pytest.mark.parametrize("argv", [[], ["other"], ["sync", "analysis"], ["--url", "x"]])
def test_the_worker_needs_exactly_one_known_queue_name(
    monkeypatch: pytest.MonkeyPatch, argv: list[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["worker", *argv])
    monkeypatch.setattr(worker, "start", lambda cls, queue: pytest.fail("started"))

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
        worker.start(FakeWorker, "sync")  # type: ignore[arg-type]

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
    )

    with pytest.raises(SystemExit) as stopped:
        worker.start(FakeWorker, "sync")  # type: ignore[arg-type]

    assert "CA certificate" in str(stopped.value)
    assert FakeWorker.started == []


def test_the_analysis_worker_listens_to_the_analysis_queue_after_checking_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    checks: list[str] = []
    monkeypatch.setattr(worker, "check_engine", lambda: checks.append("checked"))

    worker.start(FakeWorker, "analysis")  # type: ignore[arg-type]

    [started] = FakeWorker.started
    assert checks == ["checked"]
    assert [queue.name for queue in started.queues] == ["analysis"]
    assert started.options["serializer"] == "json"
    assert started.options["log_job_description"] is False


def test_the_analysis_worker_refuses_to_start_on_the_wrong_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)

    def wrong() -> None:
        raise EngineUnavailable("Need Stockfish 19, but the engine is 'Stockfish 18'.")

    monkeypatch.setattr(worker, "check_engine", wrong)

    with pytest.raises(SystemExit) as stopped:
        worker.start(FakeWorker, "analysis")  # type: ignore[arg-type]

    assert str(stopped.value) == (
        "Cannot start: Need Stockfish 19, but the engine is 'Stockfish 18'."
    )
    assert FakeWorker.started == []


def test_the_sync_worker_does_not_need_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_env(monkeypatch)
    monkeypatch.setattr(worker, "check_engine", lambda: pytest.fail("checked"))

    worker.start(FakeWorker, "sync")  # type: ignore[arg-type]

    assert len(FakeWorker.started) == 1
