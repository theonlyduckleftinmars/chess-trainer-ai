import io
import urllib.error
import urllib.request
from collections.abc import Mapping
from http.client import HTTPMessage
from pathlib import Path

import pytest

from scripts import fetch_sample_games as fetch
from scripts.fetch_sample_games import FetchError, NotFoundError

BASE = "https://api.chess.com/pub/player/erik/games"
FOOLS_MATE = (
    '[Event "Live Chess"]\n[Result "0-1"]\n\n1. f3 {[%clk 0:03:00]} e5 2. g4 Qh4# 0-1\n'
)
ILLEGAL_MOVE = '[Event "Live Chess"]\n[Result "1-0"]\n\n1. e5 e6 1-0\n'
ILLEGAL_LATE_MOVE = '[Event "Live Chess"]\n[Result "1-0"]\n\n1. e4 e5 2. Ke3 1-0\n'
CRAZYHOUSE = '[Event "Live Chess"]\n[Variant "Crazyhouse"]\n\n1. e4 e5 *\n'
NULL_MOVE = '[Event "Live Chess"]\n\n1. e4 -- 2. d4 *\n'
NULL_MOVE_WHILE_IN_CHECK = (
    '[Event "Live Chess"]\n\n1. e4 e5 2. Qh5 Nc6 3. Qxf7+ -- 4. Qxe8 *\n'
)
NULL_MOVE_IN_VARIATION = '[Event "Live Chess"]\n\n1. e4 e5 (1... -- 2. d4) 2. Nf3 *\n'
LEGAL_VARIATION = '[Event "Live Chess"]\n\n1. e4 e5 (1... c5 2. Nf3) 2. Nf3 *\n'
UNCHECKED_MOVES_IN_RESULT = (
    '[Event "Live Chess"]\n[Result "Qh5 Nc6 Qxf7"]\n\n1. e4 e5 *\n'
)
CHESS960 = (
    '[Event "Live Chess"]\n[Variant "Chess960"]\n'
    '[FEN "bbqnnrkr/pppppppp/8/8/8/8/PPPPPPPP/BBQNNRKR w KQkq - 0 1"]\n\n1. e4 e5 *\n'
)


def game(pgn: str = FOOLS_MATE, rules: str = "chess") -> dict[str, str]:
    return {"pgn": pgn, "rules": rules}


class FakeOpener:
    def __init__(self, body: bytes = b"{}", error: BaseException | None = None) -> None:
        self.body = body
        self.error = error
        self.requests: list[urllib.request.Request] = []

    def open(self, request: urllib.request.Request, timeout: float) -> io.BytesIO:
        self.requests.append(request)
        self.timeout = timeout
        if self.error:
            raise self.error
        return io.BytesIO(self.body)


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(f"{BASE}/archives", code, "x", HTTPMessage(), None)


@pytest.mark.parametrize("username", ["erik", "Erik_01", "a-b", "a" * 25])
def test_accepts_valid_usernames_in_lowercase(username: str) -> None:
    assert fetch.validate_username(username) == username.lower()


@pytest.mark.parametrize(
    "username",
    [
        "",
        "ab",
        "a" * 26,
        "../etc",
        "erik/games",
        "er ik",
        "erik?x=1",
        "erik\n",
        "érik",
        "erik#",
    ],
)
def test_rejects_invalid_usernames(username: str) -> None:
    with pytest.raises(FetchError, match="username"):
        fetch.validate_username(username)


def test_get_json_sends_a_generic_user_agent_and_a_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opener = FakeOpener(b'{"ok": true}')
    monkeypatch.setattr(fetch, "_OPENER", opener)

    assert fetch.get_json(f"{BASE}/archives") == {"ok": True}
    assert opener.requests[0].get_header("User-agent") == "python-sample-script/1.0"
    assert opener.timeout == fetch.TIMEOUT_SECONDS


@pytest.mark.parametrize(
    "url",
    [
        "http://api.chess.com/pub/player/erik/games/archives",
        "https://evil.example/pub/player/erik/games/archives",
        "https://api.chess.com.evil.example/pub/player/erik/games/archives",
        "https://api.chess.com@evil.example/pub/player/erik/games/archives",
        "file:///etc/passwd",
    ],
)
def test_get_json_refuses_anything_but_https_api_chess_com(
    url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    opener = FakeOpener()
    monkeypatch.setattr(fetch, "_OPENER", opener)

    with pytest.raises(FetchError, match="refusing"):
        fetch.get_json(url)

    assert opener.requests == []


@pytest.mark.parametrize(
    ("error", "message", "error_type"),
    [
        (http_error(404), "not found", NotFoundError),
        (http_error(429), "rate limit", FetchError),
        (http_error(500), "HTTP 500", FetchError),
        (http_error(302), "HTTP 302", FetchError),
        (urllib.error.URLError("no route"), "could not reach", FetchError),
        (TimeoutError("timed out"), "could not reach", FetchError),
    ],
)
def test_get_json_turns_failures_into_clear_errors(
    error: BaseException,
    message: str,
    error_type: type[FetchError],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fetch, "_OPENER", FakeOpener(error=error))

    with pytest.raises(error_type, match=message):
        fetch.get_json(f"{BASE}/archives")


def test_get_json_rejects_oversized_responses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch, "MAX_RESPONSE_BYTES", 10)
    monkeypatch.setattr(fetch, "_OPENER", FakeOpener(b"[" + b"1," * 10 + b"1]"))

    with pytest.raises(FetchError, match="too large"):
        fetch.get_json(f"{BASE}/archives")


@pytest.mark.parametrize("body", [b"<html>", b"[" * 200_000, b'{"a":' * 200_000])
def test_get_json_rejects_invalid_json(
    body: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch, "_OPENER", FakeOpener(body))

    with pytest.raises(FetchError, match="invalid JSON"):
        fetch.get_json(f"{BASE}/archives")


def test_redirects_are_not_followed() -> None:
    request = urllib.request.Request(
        "https://api.chess.com/pub/player/erik/games/archives"
    )

    result = fetch.NoRedirect().redirect_request(
        request, io.BytesIO(), 301, "Moved", HTTPMessage(), "https://evil.example/"
    )

    assert result is None


def test_parse_keeps_a_legal_standard_game() -> None:
    parsed = fetch.parse_standard_game(game())

    assert parsed is not None
    assert "1. f3" in parsed
    assert parsed.rstrip().endswith("0-1")


@pytest.mark.parametrize(
    "entry",
    [
        game(ILLEGAL_MOVE),
        game(ILLEGAL_LATE_MOVE),
        game(NULL_MOVE),
        game(NULL_MOVE_WHILE_IN_CHECK),
        game(NULL_MOVE_IN_VARIATION),
        game(UNCHECKED_MOVES_IN_RESULT),
        game(UNCHECKED_MOVES_IN_RESULT.replace("Qh5 Nc6 Qxf7", "0000")),
        game(LEGAL_VARIATION),
        game(NULL_MOVE.replace("--", "Z0")),
        game(NULL_MOVE.replace("--", "0000")),
        game(NULL_MOVE.replace("--", "@@@@")),
        game(CHESS960),
        game(CRAZYHOUSE),
        game(FOOLS_MATE.replace("Live Chess", "\ud800")),
        game(rules="chess960"),
        game('[Event "Live Chess"]\n\n*\n'),
        game("not a pgn at all"),
        game("x" * (fetch.MAX_PGN_CHARS + 1)),
        {"rules": "chess"},
        {"pgn": 5, "rules": "chess"},
        "text",
        None,
    ],
)
def test_parse_skips_anything_that_is_not_a_legal_standard_game(entry: object) -> None:
    assert fetch.parse_standard_game(entry) is None


def archive_fetcher(
    months: Mapping[str, object], requested: list[str] | None = None
) -> fetch.JsonFetcher:
    def fetch_json(url: str) -> object:
        if requested is not None:
            requested.append(url)
        if url.endswith("/archives"):
            return {"archives": [f"{BASE}/{month}" for month in months]}
        return months[url.removeprefix(f"{BASE}/")]

    return fetch_json


def test_fetch_games_takes_newest_games_first_and_stops_at_the_cap() -> None:
    older = {"games": [game(FOOLS_MATE.replace("f3", "f4"))]}
    newer = {"games": [game(), game(ILLEGAL_MOVE), game(rules="chess960"), game()]}
    requested: list[str] = []

    games = fetch.fetch_games(
        "erik", 2, archive_fetcher({"2026/10": older, "2026/11": newer}, requested)
    )

    assert len(games) == 2
    assert all("1. f3" in pgn for pgn in games)
    assert requested == [f"{BASE}/archives", f"{BASE}/2026/11"]


def test_fetch_games_reads_at_most_the_latest_archives() -> None:
    months: dict[str, object] = {f"2026/0{n}": {"games": []} for n in range(1, 7)}
    requested: list[str] = []

    assert fetch.fetch_games("erik", 5, archive_fetcher(months, requested)) == []

    assert len(requested) == 1 + fetch.MAX_ARCHIVES
    assert requested[1] == f"{BASE}/2026/06"


@pytest.mark.parametrize(
    "archive_url",
    [
        "http://api.chess.com/pub/player/erik/games/2026/11",
        "https://evil.example/pub/player/erik/games/2026/11",
        "https://api.chess.com/pub/player/other/games/2026/11",
        f"{BASE}/2026/11?x=1",
        f"{BASE}/2026/11/../../archives",
        f"{BASE}/\u0662\u0660\u0662\u0666/\u0661\u0661",
        42,
    ],
)
def test_fetch_games_refuses_unexpected_archive_urls(archive_url: object) -> None:
    requested: list[str] = []

    def fetch_json(url: str) -> object:
        requested.append(url)
        return {"archives": [archive_url]}

    with pytest.raises(FetchError, match="unexpected archive URL"):
        fetch.fetch_games("erik", 5, fetch_json)

    assert len(requested) == 1


def test_fetch_games_reports_an_unknown_user() -> None:
    def fetch_json(url: str) -> object:
        raise NotFoundError("not found")

    with pytest.raises(FetchError, match="no user named 'erik'"):
        fetch.fetch_games("erik", 5, fetch_json)


@pytest.mark.parametrize("payload", [[], {"archives": "x"}, {"games": []}, None])
def test_fetch_games_rejects_unexpected_response_shapes(payload: object) -> None:
    with pytest.raises(FetchError, match="archives"):
        fetch.fetch_games("erik", 5, lambda url: payload)


def test_main_saves_games_to_a_pgn_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fetcher = archive_fetcher({"2026/11": {"games": [game(), game()]}})

    code = fetch.main(["Erik", "--max-games", "5"], fetcher, tmp_path)

    saved = (tmp_path / "erik.pgn").read_text(encoding="utf-8")
    assert code == 0
    assert saved.count("[Event") == 2
    assert "saved 2 games" in capsys.readouterr().out


def test_main_prints_a_clear_error_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch, "_OPENER", FakeOpener(error=http_error(429)))

    code = fetch.main(["erik"], output_dir=tmp_path)

    captured = capsys.readouterr()
    assert code == 1
    assert "rate limit" in captured.err
    assert "Traceback" not in captured.err
    assert list(tmp_path.iterdir()) == []


def test_main_rejects_a_bad_username_before_any_request(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def fetch_json(url: str) -> object:
        raise AssertionError("no request expected")

    assert fetch.main(["../etc"], fetch_json, tmp_path) == 1
    assert "username" in capsys.readouterr().err


def test_main_reports_when_no_games_qualify(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fetcher = archive_fetcher({"2026/11": {"games": [game(ILLEGAL_MOVE)]}})

    assert fetch.main(["erik"], fetcher, tmp_path) == 1
    assert "no standard chess games" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("value", ["0", "-1", str(fetch.MAX_GAMES_LIMIT + 1), "many"])
def test_main_rejects_an_out_of_range_game_count(value: str, tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exit_info:
        fetch.main(["erik", "--max-games", value], output_dir=tmp_path)

    assert exit_info.value.code == 2
