import os
import re
import time
from collections.abc import Mapping
from pathlib import Path

from rq.executions import Execution
from rq.job import Job
from rq.queue import Queue
from rq.worker import SpawnWorker, Worker

from app import sync_job
from app.chesscom import ChessCom
from app.lichess import Lichess
from app.site_http import NotFound, SiteBusy
from app.sync_job import SiteClient
from app.vocab import Site

SAVED = Path(__file__).resolve().parent / "saved"
GATE_ENV = "SAVED_ANSWERS_GATE"
BUSY_USER = "busy_saved"
GATE_POLL_SECONDS = 0.05
GATE_MAX_SECONDS = 30.0
CHESSCOM_ARCHIVES = re.compile(
    r"https://api\.chess\.com/pub/player/([a-z0-9_-]+)/games/archives"
)
CHESSCOM_MONTH = re.compile(
    r"https://api\.chess\.com/pub/player/([a-z0-9_-]+)/games/([0-9]{4})/([0-9]{2})"
)
CHESSCOM_STATS = re.compile(r"https://api\.chess\.com/pub/player/([a-z0-9_-]+)/stats")
LICHESS_GAMES = re.compile(r"https://lichess\.org/api/games/user/([a-z0-9_-]+)\?.*")
LICHESS_USER = re.compile(r"https://lichess\.org/api/user/([a-z0-9_-]+)")


def wait_at_gate() -> None:
    gate = os.environ.get(GATE_ENV)
    deadline = time.monotonic() + GATE_MAX_SECONDS
    while gate and Path(gate).exists() and time.monotonic() < deadline:
        time.sleep(GATE_POLL_SECONDS)


def read_saved(path: Path, username: str) -> bytes:
    wait_at_gate()
    if username == BUSY_USER:
        raise SiteBusy
    if not path.is_file():
        raise NotFound
    return path.read_bytes()


class SavedChessCom(ChessCom):
    def download(self, url: str, quick: bool = False) -> bytes:
        if found := CHESSCOM_ARCHIVES.fullmatch(url):
            return read_saved(SAVED / "chesscom" / found[1] / "archives.json", found[1])
        if found := CHESSCOM_MONTH.fullmatch(url):
            name = f"{found[2]}-{found[3]}.json"
            return read_saved(SAVED / "chesscom" / found[1] / name, found[1])
        if found := CHESSCOM_STATS.fullmatch(url):
            return read_saved(SAVED / "chesscom" / found[1] / "stats.json", found[1])
        raise NotFound


class SavedLichess(Lichess):
    def download(self, url: str, quick: bool = False) -> bytes:
        if found := LICHESS_USER.fullmatch(url):
            return read_saved(SAVED / "lichess" / f"{found[1]}.user.json", found[1])
        found = LICHESS_GAMES.fullmatch(url)
        if found is None:
            raise NotFound
        return read_saved(SAVED / "lichess" / f"{found[1]}.ndjson", found[1])


def saved_clients(user_agent: str) -> Mapping[Site, SiteClient]:
    return {"chesscom": SavedChessCom(user_agent), "lichess": SavedLichess(user_agent)}


class SavedWorker(Worker):
    def perform_job(self, job: Job, queue: Queue, execution: Execution) -> bool:
        sync_job.SITE_CLIENTS = saved_clients
        return super().perform_job(job, queue, execution)


class SavedSpawnWorker(SpawnWorker):
    def perform_job(self, job: Job, queue: Queue, execution: Execution) -> bool:
        sync_job.SITE_CLIENTS = saved_clients
        return super().perform_job(job, queue, execution)
