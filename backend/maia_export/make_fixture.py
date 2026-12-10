"""Writes the reference fixture that the backend's encoder is checked against.

Run once, by hand, in a throwaway container (see README.md): it downloads the official
Maia-2 weights, which must never be placed under backend/app.
"""

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import chess
import numpy as np
from maia2 import inference
from maia2.model import from_pretrained
from maia2.utils import (
    create_elo_dict,
    download_google_drive_file,
    get_all_possible_moves,
    map_to_category,
)

OFFICIAL_SHA256 = {
    "blitz": "5090d5d0d49dc29787c08d13febbed5b2da81a18c2ddcd8a90070cd3b43c44b2",
    "rapid": "65aae8465eed5e65df66a24ea7370715579f9e5435098d06fe18bdb1e267e997",
}
OFFICIAL_URL = {
    "blitz": "https://drive.google.com/uc?id=1X-Z4J3PX3MQFJoa8gRt3aL8CIH0PWoyt",
    "rapid": "https://drive.google.com/uc?id=1gbC1-c7c0EQOPPAVpGWubezeEW8grVwc",
}
MIN_GAP = 0.001
TOP = 3
BOUNDARY_RATINGS = [
    rating for edge in range(1100, 2001, 100) for rating in (edge - 1, edge)
]
RATINGS = [100, *BOUNDARY_RATINGS, 3500]
BENCHMARK_POSITIONS_PER_GAME = 2
START = chess.STARTING_FEN
HAND_MADE = [
    (
        "legal en passant for White",
        "rnbqkbnr/1pp1pppp/p7/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3",
    ),
    (
        "legal en passant for Black",
        "rnbqkbnr/ppp1pppp/8/8/3Pp3/5N2/PPP1PPPP/RNBQKB1R b KQkq d3 0 3",
    ),
    (
        "a double push nobody can capture",
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
    ),
    (
        "a double push nobody can capture, White to move",
        "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq c6 0 2",
    ),
    ("every castling right", "r3k2r/ppp2ppp/2n5/8/8/2N5/PPP2PPP/R3K2R w KQkq - 0 12"),
    (
        "White kingside and Black queenside",
        "r3k2r/ppp2ppp/2n5/8/8/2N5/PPP2PPP/R3K2R w Kq - 0 12",
    ),
    (
        "White queenside and Black kingside",
        "r3k2r/ppp2ppp/2n5/8/8/2N5/PPP2PPP/R3K2R b Qk - 0 12",
    ),
    ("no rights left", "r3k2r/ppp2ppp/2n5/8/8/2N5/PPP2PPP/R3K2R w - - 0 12"),
    (
        "no rights left, Black to move",
        "r3k2r/ppp2ppp/2n5/8/8/2N5/PPP2PPP/R3K2R b - - 0 12",
    ),
    ("promotions with captures", "r1r3k1/1P6/8/8/8/8/8/6K1 w - - 0 1"),
    ("promotions with captures, Black", "6k1/8/8/8/8/8/1p6/R1R3K1 b - - 0 1"),
    ("a promotion capture on the edge file", "1n2k3/P7/8/8/8/8/8/4K3 w - - 0 1"),
    ("a promotion capture on the edge file, Black", "4k3/8/8/8/8/8/p7/1N2K3 b - - 0 1"),
    ("a promotion that gives check", "4k3/6P1/8/8/8/8/8/4K3 w - - 0 1"),
    ("two legal moves", "7k/8/8/8/8/2q5/8/K7 w - - 0 1"),
    ("one legal move", "7k/8/8/8/8/q7/8/K7 w - - 0 1"),
    ("in check", "4k3/8/8/8/4r3/8/3B4/4K3 w - - 0 1"),
    ("a quiet endgame", "8/5pk1/6p1/8/5P2/6P1/5K2/8 w - - 0 40"),
    ("a quiet endgame, Black", "8/5pk1/6p1/8/5P2/6P1/5K2/8 b - - 0 40"),
    ("the start position", START),
    (
        "the start position after 1. e4",
        "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
    ),
    (
        "a crowded middlegame",
        "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P1B2/2PBPN2/PP1N1PPP/R2QK2R w KQ - 0 9",
    ),
    (
        "a crowded middlegame, Black",
        "r1bq1rk1/pp2bppp/2n1pn2/2pp4/3P1B2/2PBPN2/PP1N1PPP/R2Q1RK1 b - - 1 9",
    ),
    ("a rook endgame", "8/8/4k3/8/2K5/8/1R6/4r3 w - - 0 50"),
    ("a queen against pawns", "8/8/2k5/8/8/1p6/1P6/KQ6 b - - 0 60"),
]


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def gaps_are_wide(probabilities: dict[str, float]) -> bool:
    top = sorted(probabilities.values(), reverse=True)[: TOP + 1]
    return all(a - b >= MIN_GAP for a, b in zip(top, top[1:], strict=False))


def benchmark_fens(path: Path) -> list[list[str]]:
    games = json.loads(path.read_text())["games"]
    boards = []
    for game in games:
        board = chess.Board()
        fens = []
        for move in game["moves"].split(" "):
            fens.append(board.fen(en_passant="fen"))
            board.push_uci(move)
        boards.append(fens)
    return boards


class Reference:
    def __init__(self, models: dict[str, Any]) -> None:
        self.models = models
        self.prepared = inference.prepare()
        self.elo_dict = create_elo_dict()

    def top(
        self, fen: str, self_rating: int, oppo_rating: int
    ) -> dict[str, list[list[Any]]]:
        seen = chess.Board(fen).fen()
        found = {}
        for name, model in self.models.items():
            probabilities, _ = inference.inference_each(
                model, self.prepared, seen, self_rating, oppo_rating
            )
            if not gaps_are_wide(probabilities):
                return {}
            found[name] = [[move, p] for move, p in list(probabilities.items())[:TOP]]
        return found

    def position(
        self,
        fen: str,
        self_rating: int,
        oppo_rating: int,
        top: dict[str, list[list[Any]]],
    ) -> dict[str, Any]:
        seen = chess.Board(fen).fen()
        moves_index = self.prepared[0]
        planes, self_bucket, oppo_bucket, legal = inference.preprocessing(
            seen, self_rating, oppo_rating, self.elo_dict, moves_index
        )
        flat = planes.numpy().reshape(-1)
        require(set(np.unique(flat)) <= {0.0, 1.0}, "The planes are not 0 and 1")
        return {
            "fen": fen,
            "self_rating": self_rating,
            "oppo_rating": oppo_rating,
            "self_bucket": self_bucket,
            "oppo_bucket": oppo_bucket,
            "planes": np.packbits(flat.astype(np.uint8)).tobytes().hex(),
            "legal": np.flatnonzero(legal.numpy()).tolist(),
            "top": top,
        }


def choose(reference: Reference, benchmark: Path) -> list[dict[str, Any]]:
    chosen: list[dict[str, Any]] = []

    def add(fen: str) -> bool:
        number = len(chosen)
        for shift in range(len(RATINGS)):
            self_rating = RATINGS[(number + shift) % len(RATINGS)]
            oppo_rating = RATINGS[(number * 7 + 3 + shift) % len(RATINGS)]
            top = reference.top(fen, self_rating, oppo_rating)
            if top:
                chosen.append(reference.position(fen, self_rating, oppo_rating, top))
                return True
        return False

    for index, fens in enumerate(benchmark_fens(benchmark)):
        for k in range(BENCHMARK_POSITIONS_PER_GAME):
            start = (13 + 17 * k + 7 * index) % (len(fens) - 30)
            for ply in range(start, start + 30):
                if add(fens[ply]):
                    break
            else:
                raise SystemExit(f"No usable position in game {index}")
    for _, fen in HAND_MADE:
        if not add(fen):
            raise SystemExit(f"No rating pair gives wide gaps for {fen}")
    return chosen


def check_coverage(positions: list[dict[str, Any]]) -> None:
    for key in ("self_rating", "oppo_rating"):
        require(set(RATINGS) <= {p[key] for p in positions}, f"{key} is not covered")
    colors = {chess.Board(p["fen"]).turn for p in positions}
    require(colors == {True, False}, "Only one color is covered")


def write(path: Path, fixture: dict[str, Any]) -> None:
    head = {key: value for key, value in fixture.items() if key != "positions"}
    lines = [json.dumps(p, separators=(",", ":")) for p in fixture["positions"]]
    body = ",\n".join(lines)
    text = json.dumps(head, separators=(",", ":"))[:-1]
    path.write_text(f'{text},"positions":[\n{body}\n]}}\n')


def require_empty(folder: Path) -> None:
    held = folder.exists() and any(folder.iterdir())
    require(not held, f"{folder} must be an empty folder: nothing there is trusted")


def official_model(name: str, weights_dir: Path) -> tuple[Any, str]:
    """The official model and the SHA-256 of its file. The file is hashed against the
    official value before anything reads it as a checkpoint.
    """
    path = weights_dir / f"{name}_model.pt"
    download_google_drive_file(
        OFFICIAL_URL[name], str(path), sha256=OFFICIAL_SHA256[name]
    )
    digest = sha256_of(path)
    require(digest == OFFICIAL_SHA256[name], f"{name} is not official")
    return from_pretrained(name, "cpu", str(weights_dir)), digest


def main(benchmark: Path, target: Path, weights_dir: Path) -> None:
    require_empty(weights_dir)
    require(not target.exists(), f"{target} exists: write to a new file")
    models = {}
    digests = {}
    for name in OFFICIAL_SHA256:
        models[name], digests[name] = official_model(name, weights_dir)
    reference = Reference(models)
    moves = get_all_possible_moves()
    elo_dict = create_elo_dict()
    positions = choose(reference, benchmark)
    check_coverage(positions)
    write(
        target,
        {
            "maia2": "0.11.0",
            "chess": chess.__version__,
            "official_sha256": digests,
            "vocabulary": {
                "size": len(moves),
                "sha256": hashlib.sha256("\n".join(moves).encode()).hexdigest(),
            },
            "buckets": [map_to_category(r, elo_dict) for r in range(100, 3501)],
            "positions": positions,
        },
    )
    print(f"{len(positions)} positions written to {target}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
