import hashlib
import io
import urllib.request
from dataclasses import dataclass
from http.client import HTTPResponse
from typing import Protocol

import zstandard

USER_AGENT = "chess-coach-ml-data/1.0"
TIMEOUT_SECONDS = 120


@dataclass(frozen=True)
class Source:
    month: str
    url: str
    size: int
    sha256: str


SOURCE = Source(
    month="2026-11",
    url="https://database.lichess.org/standard/lichess_db_standard_rated_2026-11.pgn.zst",
    size=30_885_485_643,
    sha256="6e38c29d29932374257debcf3cf8aab1c19d4aa4f5cccb798a370b9771530774",
)


class ByteSource(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...

    def close(self) -> None: ...


class IncompleteStream(Exception):
    pass


class Verified:
    """Passes the compressed bytes on while counting them and hashing them, so the
    end of the file can be checked against what Lichess lists.
    """

    def __init__(self, raw: ByteSource) -> None:
        self._raw = raw
        self._sha256 = hashlib.sha256()
        self.size = 0

    def read(self, size: int = -1) -> bytes:
        data = self._raw.read(size)
        self.size += len(data)
        self._sha256.update(data)
        return data

    def close(self) -> None:
        self._raw.close()

    def hexdigest(self) -> str:
        return self._sha256.hexdigest()


def open_url(source: Source) -> ByteSource:
    request = urllib.request.Request(  # noqa: S310 (a pinned https address)
        source.url, headers={"User-Agent": USER_AGENT}
    )
    response: HTTPResponse = urllib.request.urlopen(  # noqa: S310
        request, timeout=TIMEOUT_SECONDS
    )
    length = response.headers.get("Content-Length")
    if length != str(source.size):
        response.close()
        raise IncompleteStream(f"Lichess lists {length} bytes, not {source.size}")
    return response


def decompressed(compressed: ByteSource) -> io.BufferedReader:
    reader = zstandard.ZstdDecompressor().stream_reader(
        compressed, read_across_frames=True
    )
    return io.BufferedReader(reader)


def check_complete(stream: Verified, source: Source) -> None:
    """The month counts as read only when the bytes equal Content-Length and their
    SHA-256 equals the one Lichess publishes.
    """
    if stream.size != source.size:
        raise IncompleteStream(f"Read {stream.size} bytes of {source.size}")
    if stream.hexdigest() != source.sha256:
        raise IncompleteStream("The SHA-256 differs from the one Lichess lists")
