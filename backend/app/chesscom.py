import re
from collections.abc import Iterator
from typing import Any

from app import site_http
from app.game_check import (
    ImportedGame,
    rating,
    result_for,
    standard_game,
    timestamp,
    uci_moves,
)
from app.site_http import BadResponse, NotFound, UserNotFound
from app.vocab import Color, TimeClass

API_PREFIX = "https://api.chess.com/pub/"
MAX_ARCHIVES = 12
USERNAME = re.compile(r"[A-Za-z0-9_-]{3,25}")
GAME_URL = re.compile(r"https://www\.chess\.com/game/(live|daily)/([0-9]{1,20})")
TIME_CLASSES: dict[str, TimeClass] = {
    "bullet": "bullet",
    "blitz": "blitz",
    "rapid": "rapid",
    "daily": "correspondence",
}
WINNERS: dict[str, Color | None] = {"1-0": "white", "0-1": "black", "1/2-1/2": None}
OTHER: dict[Color, Color] = {"white": "black", "black": "white"}


def _list_field(payload: object, key: str) -> list[object]:
    value = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(value, list):
        raise BadResponse
    return value


def _name(player: object) -> str | None:
    name = player.get("username") if isinstance(player, dict) else None
    return name.lower() if isinstance(name, str) else None


def _user_color(entry: dict[str, Any], username: str) -> Color | None:
    mine = [color for color in OTHER if _name(entry.get(color)) == username]
    return mine[0] if len(mine) == 1 else None


def _rating(entry: dict[str, Any], color: Color) -> int | None:
    player = entry.get(color)
    return rating(player.get("rating")) if isinstance(player, dict) else None


def _external_id(url: object) -> str | None:
    found = GAME_URL.fullmatch(url) if isinstance(url, str) else None
    return f"{found[1]}-{found[2]}" if found else None


class ChessCom:
    def __init__(self, user_agent: str) -> None:
        self._user_agent = user_agent

    def valid_username(self, username: str) -> bool:
        return USERNAME.fullmatch(username) is not None

    def download(self, url: str) -> bytes:
        return site_http.download(url, API_PREFIX, "application/json", self._user_agent)

    def pages(self, username: str) -> Iterator[list[object]]:
        player = f"{API_PREFIX}player/{username}/games/"
        try:
            archives = _list_field(
                site_http.json_body(self.download(f"{player}archives")), "archives"
            )
        except NotFound:
            raise UserNotFound from None
        month = re.compile(re.escape(player) + "[0-9]{4}/[0-9]{2}")
        for url in reversed(archives[-MAX_ARCHIVES:]):
            if not isinstance(url, str) or not month.fullmatch(url):
                raise BadResponse
            games = _list_field(site_http.json_body(self.download(url)), "games")
            yield games[::-1]

    def to_game(self, entry: object, username: str) -> ImportedGame | None:
        if not isinstance(entry, dict) or entry.get("rules") != "chess":
            return None
        color = _user_color(entry, username)
        external_id = _external_id(entry.get("url"))
        time_class = TIME_CLASSES.get(str(entry.get("time_class")))
        played_at = timestamp(entry.get("end_time"))
        if (
            color is None
            or external_id is None
            or time_class is None
            or played_at is None
        ):
            return None
        mine = _rating(entry, color)
        theirs = _rating(entry, OTHER[color])
        game = standard_game(entry.get("pgn"))
        if mine is None or theirs is None or game is None:
            return None
        return ImportedGame(
            external_id=external_id,
            played_at=played_at,
            time_class=time_class,
            user_color=color,
            result=result_for(color, WINNERS[game.headers["Result"]]),
            user_rating=mine,
            opponent_rating=theirs,
            moves=uci_moves(game),
        )
