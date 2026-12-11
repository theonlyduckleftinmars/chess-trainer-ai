import json
import re
import threading
import time
from pathlib import Path

import pytest
from rq.worker import Worker

from app import sync_job
from app.site_http import NotFound, SiteBusy, UserNotFound
from stack_tests import saved_answers
from stack_tests.saved_answers import (
    BUSY_USER,
    SAVED,
    SavedChessCom,
    SavedLichess,
    SavedSpawnWorker,
    SavedWorker,
    saved_clients,
)

AGENT = "test-agent/1.0"
CHESSCOM_USER = "rook_roller"
LICHESS_USER = "bishop_bender"
INVENTED_NAME = re.compile(r"rook_roller|bishop_bender|pawn_pusher_[0-9]{2}")
BASE = f"https://api.chess.com/pub/player/{CHESSCOM_USER}/games"


def test_the_saved_chess_com_answers_go_through_the_real_walk_and_checks() -> None:
    client = SavedChessCom(AGENT)

    pages = list(client.pages(CHESSCOM_USER))
    games = [client.to_game(entry, CHESSCOM_USER) for page in pages for entry in page]

    assert [len(page) for page in pages] == [46, 40, 40]
    assert sum(game is not None for game in games) == 120
    assert [game is None for game in games[:6]] == [True] * 6
    assert len({game.external_id for game in games if game}) == 120
    assert {game.time_class for game in games if game} == {
        "bullet",
        "blitz",
        "rapid",
        "correspondence",
    }


def test_the_saved_lichess_answers_go_through_the_real_checks() -> None:
    client = SavedLichess(AGENT)

    [page] = list(client.pages(LICHESS_USER))
    games = [client.to_game(entry, LICHESS_USER) for entry in page]

    assert len(page) == 65
    assert sum(game is not None for game in games) == 60
    assert sum(game is None for game in games) == 5
    assert len({game.external_id for game in games if game}) == 60


@pytest.mark.parametrize("client_class", [SavedChessCom, SavedLichess])
def test_an_unsaved_username_is_not_found(client_class: type) -> None:
    with pytest.raises(UserNotFound):
        list(client_class(AGENT).pages("nobody_saved"))


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}/2026/12",
        f"{BASE}/../../x",
        "https://api.chess.com/pub/player/rook_roller",
        "https://example.com/pub/player/rook_roller/games/archives",
    ],
)
def test_only_the_saved_chess_com_paths_are_served(url: str) -> None:
    with pytest.raises(NotFound):
        SavedChessCom(AGENT).download(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://lichess.org/api/games/user/rook_roller?max=1",
        "https://lichess.org/api/games/user/bishop_bender",
        "https://lichess.org/api/account",
    ],
)
def test_only_the_saved_lichess_path_is_served(url: str) -> None:
    with pytest.raises(NotFound):
        SavedLichess(AGENT).download(url)


@pytest.mark.parametrize(
    ("client", "url"),
    [
        (
            SavedChessCom,
            f"https://api.chess.com/pub/player/{BUSY_USER}/games/archives",
        ),
        (SavedLichess, f"https://lichess.org/api/games/user/{BUSY_USER}?max=1"),
    ],
)
def test_the_busy_username_is_answered_as_too_many_requests(
    client: type[SavedChessCom | SavedLichess], url: str
) -> None:
    with pytest.raises(SiteBusy):
        client(AGENT).download(url)


def test_the_saved_ratings_go_through_the_real_parsers() -> None:
    assert [r.time_class for r in SavedChessCom(AGENT).ratings(CHESSCOM_USER)] == [
        "bullet",
        "blitz",
        "rapid",
        "correspondence",
    ]
    assert [r.time_class for r in SavedLichess(AGENT).ratings(LICHESS_USER)] == [
        "bullet",
        "blitz",
        "rapid",
        "correspondence",
    ]


@pytest.mark.parametrize("client_class", [SavedChessCom, SavedLichess])
def test_an_unsaved_username_has_no_ratings(client_class: type) -> None:
    with pytest.raises(NotFound):
        client_class(AGENT).ratings("nobody_saved")


@pytest.mark.parametrize("client_class", [SavedChessCom, SavedLichess])
def test_the_busy_username_has_ratings_answered_as_too_many_requests(
    client_class: type,
) -> None:
    with pytest.raises(SiteBusy):
        client_class(AGENT).ratings(BUSY_USER)


def test_every_name_in_the_saved_files_is_invented() -> None:
    names: set[str] = set()
    for path in SAVED.rglob("*.json"):
        for entry in json.loads(path.read_text()).get("games", []):
            names.update(entry[side]["username"] for side in ("white", "black"))
    for line in (SAVED / "lichess" / f"{LICHESS_USER}.ndjson").read_text().splitlines():
        for player in json.loads(line)["players"].values():
            if "user" in player:
                names.update((player["user"]["name"], player["user"]["id"]))

    assert names
    assert all(INVENTED_NAME.fullmatch(name) for name in names)


def test_the_saved_files_are_small_and_never_pgn_files() -> None:
    files = [path for path in SAVED.rglob("*") if path.is_file()]

    assert files
    assert {path.suffix for path in files} <= {".json", ".ndjson"}
    assert sum(path.stat().st_size for path in files) < 200_000


def test_a_closed_gate_holds_a_download_until_it_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gate = tmp_path / "closed"
    gate.touch()
    monkeypatch.setenv(saved_answers.GATE_ENV, str(gate))
    answered = threading.Event()

    def download() -> None:
        SavedChessCom(AGENT).download(f"{BASE}/archives")
        answered.set()

    thread = threading.Thread(target=download)
    thread.start()
    time.sleep(0.3)
    assert not answered.is_set()

    gate.unlink()
    thread.join(5)

    assert answered.is_set()


def test_no_gate_means_no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(saved_answers.GATE_ENV, raising=False)

    started = time.monotonic()
    SavedChessCom(AGENT).download(f"{BASE}/archives")

    assert time.monotonic() - started < 1


def test_the_saved_worker_puts_the_saved_clients_in_place_of_the_real_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sync_job, "SITE_CLIENTS", sync_job.real_clients)

    clients = saved_clients(AGENT)

    assert isinstance(clients["chesscom"], SavedChessCom)
    assert isinstance(clients["lichess"], SavedLichess)
    assert not isinstance(sync_job.real_clients(AGENT)["chesscom"], SavedChessCom)


@pytest.mark.parametrize("worker_class", [SavedWorker, SavedSpawnWorker])
def test_each_job_is_performed_with_the_saved_clients_in_place(
    worker_class: type[Worker], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync_job, "SITE_CLIENTS", sync_job.real_clients)
    seen: list[object] = []

    def perform(self: object, job: object, queue: object, execution: object) -> bool:
        seen.append(sync_job.SITE_CLIENTS)
        return True

    monkeypatch.setattr(Worker, "perform_job", perform)

    worker = object.__new__(worker_class)

    assert worker.perform_job(None, None, None) is True  # type: ignore[arg-type]
    assert seen == [saved_clients]
