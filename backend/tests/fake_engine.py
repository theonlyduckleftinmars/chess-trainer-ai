"""A stand-in for Stockfish that speaks just enough UCI. Run by a wrapper that
`tests/test_engine.py` writes, with the path of a JSON file that says how to behave.
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import chess

config: dict[str, Any] = json.loads(Path(sys.argv[1]).read_text())
board = chess.Board()
searches = 0


def log(name: str, line: str) -> None:
    with Path(config[name]).open("a") as handle:
        handle.write(line + "\n")


def answer(*lines: str) -> None:
    for line in lines:
        sys.stdout.write(line + "\n")
    sys.stdout.flush()


def set_position(words: list[str]) -> None:
    global board
    moves = words[words.index("moves") + 1 :] if "moves" in words else []
    if words[1] == "fen":
        board = chess.Board(" ".join(words[2:8]))
    else:
        board = chess.Board()
    for move in moves:
        board.push_uci(move)


def search() -> None:
    global searches
    searches += 1
    time.sleep(config["go_seconds"])
    while config["gate"] and Path(config["gate"]).exists():
        time.sleep(0.05)
    if searches == config["die_on_search"]:
        os._exit(3)
    best = next(iter(board.legal_moves)).uci()
    if config["score"] is not None:
        answer(f"info depth 1 score {config['score']} nodes 1 pv {best}")
    answer(f"bestmove {best}")


log("pids", str(os.getpid()))
log("env", json.dumps(sorted(os.environ)))
for raw in sys.stdin:
    words = raw.split()
    if not words:
        continue
    log("commands", raw.strip())
    if words[0] == "uci":
        answer(f"id name {config['name']}")
        if config["options"]:
            answer(
                "option name Threads type spin default 4 min 1 max 1024",
                "option name Hash type spin default 16 min 1 max 33554432",
            )
        answer("uciok")
    elif words[0] == "isready":
        answer("readyok")
    elif words[0] == "position":
        set_position(words)
    elif words[0] == "go":
        search()
    elif words[0] == "quit":
        break
