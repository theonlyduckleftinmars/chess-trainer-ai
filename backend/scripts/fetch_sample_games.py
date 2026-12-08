import argparse
import http.client
import io
import json
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

import chess.pgn

API_PREFIX = "https://api.chess.com/pub/"
USER_AGENT = "python-sample-script/1.0"
TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 10 * 1024 * 1024
MAX_PGN_CHARS = 100_000
MAX_ARCHIVES = 3
DEFAULT_GAMES = 20
MAX_GAMES_LIMIT = 100
RESULTS = frozenset({"1-0", "0-1", "1/2-1/2", "*"})
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{3,25}")
OUTPUT_DIR = Path(__file__).resolve().parents[2] / "data" / "chesscom"

JsonFetcher = Callable[[str], object]


class FetchError(Exception):
    pass


class NotFoundError(FetchError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: object,
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


_OPENER = urllib.request.build_opener(NoRedirect)


def validate_username(username: str) -> str:
    if not USERNAME_PATTERN.fullmatch(username):
        raise FetchError(
            "username must be 3-25 letters, digits, hyphens or underscores"
        )
    return username.lower()


def get_json(url: str) -> object:
    if not url.startswith(API_PREFIX):
        raise FetchError(
            f"refusing to request {url[:80]!r}: only {API_PREFIX} is allowed"
        )
    request = urllib.request.Request(  # noqa: S310 (prefix checked above)
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as response:
            body: bytes = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise NotFoundError("chess.com returned 404 not found") from error
        if error.code == 429:
            raise FetchError(
                "chess.com rate limit reached; wait a few minutes and retry"
            ) from error
        raise FetchError(f"chess.com returned HTTP {error.code}") from error
    except (OSError, http.client.HTTPException) as error:
        raise FetchError(f"could not reach chess.com: {error}") from error
    if len(body) > MAX_RESPONSE_BYTES:
        raise FetchError(
            f"chess.com response is too large (over {MAX_RESPONSE_BYTES} bytes)"
        )
    try:
        return json.loads(body)
    except (ValueError, RecursionError) as error:
        raise FetchError("chess.com returned invalid JSON") from error


def _is_plain_mainline(game: chess.pgn.Game) -> bool:
    return len(game.variations) <= 1 and all(
        bool(node.move) and len(node.variations) <= 1 for node in game.mainline()
    )


def parse_standard_game(entry: object) -> str | None:
    if not isinstance(entry, dict) or entry.get("rules") != "chess":
        return None
    pgn = entry.get("pgn")
    if not isinstance(pgn, str) or len(pgn) > MAX_PGN_CHARS:
        return None
    try:
        pgn.encode("utf-8")
        game = chess.pgn.read_game(io.StringIO(pgn))
    except ValueError:
        return None
    if game is None or game.errors or "FEN" in game.headers or game.next() is None:
        return None
    if game.board().uci_variant != "chess" or game.headers["Result"] not in RESULTS:
        return None
    if not _is_plain_mainline(game):
        return None
    return str(game)


def _list_field(payload: object, key: str) -> list[object]:
    value = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(value, list):
        raise FetchError(f"chess.com response has no '{key}' list")
    return value


def fetch_games(
    username: str, max_games: int, fetch_json: JsonFetcher = get_json
) -> list[str]:
    player_url = f"{API_PREFIX}player/{username}/games/"
    try:
        archives = _list_field(fetch_json(f"{player_url}archives"), "archives")
    except NotFoundError as error:
        raise FetchError(f"chess.com has no user named '{username}'") from error
    month_url = re.compile(re.escape(player_url) + "[0-9]{4}/[0-9]{2}")
    games: list[str] = []
    for url in reversed(archives[-MAX_ARCHIVES:]):
        if not isinstance(url, str) or not month_url.fullmatch(url):
            raise FetchError("chess.com returned an unexpected archive URL")
        for entry in reversed(_list_field(fetch_json(url), "games")):
            pgn = parse_standard_game(entry)
            if pgn is not None:
                games.append(pgn)
            if len(games) == max_games:
                return games
    return games


def _game_count(value: str) -> int:
    try:
        count = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a whole number") from None
    if not 1 <= count <= MAX_GAMES_LIMIT:
        raise argparse.ArgumentTypeError(f"must be between 1 and {MAX_GAMES_LIMIT}")
    return count


def main(
    argv: list[str] | None = None,
    fetch_json: JsonFetcher = get_json,
    output_dir: Path = OUTPUT_DIR,
) -> int:
    parser = argparse.ArgumentParser(
        description="Save a sample of a player's public chess.com games as PGN."
    )
    parser.add_argument("username")
    parser.add_argument("--max-games", type=_game_count, default=DEFAULT_GAMES)
    args = parser.parse_args(argv)
    try:
        username = validate_username(args.username)
        games = fetch_games(username, args.max_games, fetch_json)
        if not games:
            raise FetchError("no standard chess games found in the latest archives")
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / f"{username}.pgn"
        path.write_text("\n\n".join(games) + "\n", encoding="utf-8")
    except (FetchError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"saved {len(games)} games to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
