import re
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from app import site_http
from app.game_check import (
    ImportedGame,
    rating,
    result_for,
    timestamp,
    uci_from_san,
)
from app.limits import MAX_GAMES_PER_SYNC
from app.ratings import SiteRating, lichess_ratings
from app.site_http import NotFound, UserNotFound
from app.vocab import Color, TimeClass

API_PREFIX = "https://lichess.org/api/"
USERNAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_-]{0,28}[A-Za-z0-9])")
GAME_ID = re.compile(r"[A-Za-z0-9]{8}")
FINISHED = ("mate", "resign", "stalemate", "timeout", "draw", "outoftime", "cheat")
SPEEDS: dict[str, TimeClass] = {
    "ultraBullet": "bullet",
    "bullet": "bullet",
    "blitz": "blitz",
    "rapid": "rapid",
    "classical": "classical",
    "correspondence": "correspondence",
}
GAMES_QUERY = (
    f"max={MAX_GAMES_PER_SYNC}&moves=true&tags=false&clocks=false&evals=false"
    f"&opening=false&perfType={','.join(SPEEDS)}"
)
OTHER: dict[Color, Color] = {"white": "black", "black": "white"}
MILLISECONDS = 1000


def _player(entry: dict[str, Any], color: Color) -> dict[str, Any]:
    players = entry.get("players")
    player = players.get(color) if isinstance(players, dict) else None
    return player if isinstance(player, dict) else {}


def _account(player: dict[str, Any]) -> str | None:
    user = player.get("user")
    account = user.get("id") if isinstance(user, dict) else None
    return account if isinstance(account, str) else None


def _user_color(entry: dict[str, Any], username: str) -> Color | None:
    mine = [c for c in OTHER if _account(_player(entry, c)) == username]
    return mine[0] if len(mine) == 1 else None


def _game_id(value: object) -> str | None:
    return value if isinstance(value, str) and GAME_ID.fullmatch(value) else None


class Lichess:
    def __init__(self, user_agent: str) -> None:
        self._user_agent = user_agent

    def valid_username(self, username: str) -> bool:
        return USERNAME.fullmatch(username) is not None

    def download(self, url: str, quick: bool = False) -> bytes:
        accept = "application/json" if quick else "application/x-ndjson"
        return site_http.download(url, API_PREFIX, accept, self._user_agent, quick)

    def ratings(self, username: str) -> list[SiteRating]:
        if not self.valid_username(username):
            raise UserNotFound
        body = self.download(f"{API_PREFIX}user/{username}", quick=True)
        return lichess_ratings(site_http.json_body(body))

    def pages(
        self, username: str, since: datetime | None = None
    ) -> Iterator[list[object]]:
        query = GAMES_QUERY
        if since is not None:
            query += f"&since={int(since.timestamp() * MILLISECONDS)}"
        try:
            body = self.download(f"{API_PREFIX}games/user/{username}?{query}")
        except NotFound:
            raise UserNotFound from None
        yield [site_http.json_body(line) for line in body.split(b"\n") if line.strip()]

    def to_game(self, entry: object, username: str) -> ImportedGame | None:
        if (
            not isinstance(entry, dict)
            or entry.get("variant") != "standard"
            or entry.get("status") not in FINISHED
            or entry.get("winner") not in (None, "white", "black")
        ):
            return None
        color = _user_color(entry, username)
        external_id = _game_id(entry.get("id"))
        time_class = SPEEDS.get(str(entry.get("speed")))
        played_at = timestamp(entry.get("lastMoveAt"), MILLISECONDS)
        if (
            color is None
            or external_id is None
            or time_class is None
            or played_at is None
        ):
            return None
        mine = rating(_player(entry, color).get("rating"))
        theirs = rating(_player(entry, OTHER[color]).get("rating"))
        moves = uci_from_san(entry.get("moves"))
        if mine is None or theirs is None or moves is None:
            return None
        return ImportedGame(
            external_id=external_id,
            played_at=played_at,
            time_class=time_class,
            user_color=color,
            result=result_for(color, entry.get("winner")),
            user_rating=mine,
            opponent_rating=theirs,
            moves=moves,
        )
