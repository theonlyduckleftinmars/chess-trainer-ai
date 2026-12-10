import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from ml.settings import (
    BOT_TITLE,
    INCREMENT_WEIGHT,
    MAX_RATING,
    MIN_RATING,
    TERMINATIONS,
    TIME_CLASSES,
)

EVENT = b"[Event "
WANTED = (
    b"[Site ",
    b"[UTCDate ",
    b"[UTCTime ",
    b"[WhiteElo ",
    b"[BlackElo ",
    b"[WhiteTitle ",
    b"[BlackTitle ",
    b"[TimeControl ",
    b"[Termination ",
)
HEADER = re.compile(rb'\[(\w+) "([^"]*)"\]')
SITE = re.compile(rb"https://lichess\.org/(?:game/)?([A-Za-z0-9]{8})")
DATE = re.compile(rb"\d{4}\.\d{2}\.\d{2}")
TIME = re.compile(rb"\d{2}:\d{2}:\d{2}")
CONTROL = re.compile(rb"(\d{1,5})\+(\d{1,5})")
CLOCK = re.compile(rb"\[%clk (\d{1,3}):(\d{2}):(\d{2}(?:\.\d+)?)\]")


@dataclass(frozen=True)
class RawGame:
    headers: list[bytes]
    movetext: list[bytes]


@dataclass(frozen=True)
class Screened:
    game_id: str
    time_class: str
    white_rating: int
    black_rating: int


class GameReader:
    def __init__(self, lines: Iterable[bytes]) -> None:
        self._lines = iter(lines)
        self._first: bytes | None = None
        self.exhausted = False

    def skip(self, count: int) -> None:
        """Passes `count` games by counting their `[Event ` lines, so the next game
        read is the one after them.
        """
        seen = 0
        for line in self._lines:
            if line.startswith(EVENT):
                if seen == count:
                    self._first = line
                    return
                seen += 1
        self.exhausted = True
        if seen < count:
            raise ValueError(f"The stream has only {seen} games, not {count}")

    def games(self) -> Iterator[RawGame]:
        headers: list[bytes] = []
        movetext: list[bytes] = []
        first, self._first = self._first, None
        for line in _chain(first, self._lines):
            if line.startswith(EVENT):
                if headers:
                    yield RawGame(headers, movetext)
                headers, movetext = [line], []
            elif headers and not movetext and line.startswith(b"["):
                headers.append(line)
            elif headers:
                movetext.append(line)
        self.exhausted = True
        if headers:
            yield RawGame(headers, movetext)


def _chain(first: bytes | None, rest: Iterator[bytes]) -> Iterator[bytes]:
    if first is not None:
        yield first
    yield from rest


def read_tags(headers: Iterable[bytes]) -> dict[str, bytes]:
    tags: dict[str, bytes] = {}
    for line in headers:
        if line.startswith(WANTED) and (found := HEADER.match(line)):
            tags[found.group(1).decode()] = found.group(2)
    return tags


def played_at(tags: Mapping[str, bytes]) -> str | None:
    date, time = tags.get("UTCDate", b""), tags.get("UTCTime", b"")
    if DATE.fullmatch(date) is None or TIME.fullmatch(time) is None:
        return None
    return f"{date.decode()} {time.decode()}"


def time_class(control: bytes) -> str | None:
    found = CONTROL.fullmatch(control)
    if found is None:
        return None
    total = int(found.group(1)) + INCREMENT_WEIGHT * int(found.group(2))
    for name, low, high in TIME_CLASSES:
        if low <= total <= high:
            return name
    return None


def _rating(value: bytes | None) -> int | None:
    if value is None or not value.isdigit():
        return None
    number = int(value)
    return number if MIN_RATING <= number <= MAX_RATING else None


def screen(tags: Mapping[str, bytes]) -> Screened | str:
    """What the header lines alone say about a game: its description when it may be
    parsed, or the reason it is dropped.
    """
    if BOT_TITLE in (tags.get("WhiteTitle"), tags.get("BlackTitle")):
        return "bot"
    kind = time_class(tags.get("TimeControl", b""))
    if kind is None:
        return "time_class"
    if tags.get("Termination") not in TERMINATIONS:
        return "termination"
    white, black = _rating(tags.get("WhiteElo")), _rating(tags.get("BlackElo"))
    if white is None or black is None:
        return "rating"
    site = SITE.fullmatch(tags.get("Site", b""))
    if site is None:
        return "site"
    return Screened(site.group(1).decode(), kind, white, black)


def clock_seconds(movetext: bytes) -> list[float]:
    return [
        int(hours) * 3600 + int(minutes) * 60 + float(seconds)
        for hours, minutes, seconds in CLOCK.findall(movetext)
    ]
