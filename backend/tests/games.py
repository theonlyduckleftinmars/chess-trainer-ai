from typing import Any

FOOLS_SAN = "f3 e5 g4 Qh4#"
FOOLS_UCI = "f2f3 e7e5 g2g4 d8h4"
END_TIME = 1_700_000_000


def pgn(result: str = "0-1", moves: str = "1. f3 e5 2. g4 Qh4# ") -> str:
    return f'[Event "Live Chess"]\n[Result "{result}"]\n\n{moves}{result}\n'


def chesscom_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "url": "https://www.chess.com/game/live/123456",
        "pgn": pgn(),
        "time_control": "600",
        "end_time": END_TIME,
        "rated": True,
        "time_class": "rapid",
        "rules": "chess",
        "white": {"rating": 1500, "result": "checkmated", "username": "Alice"},
        "black": {"rating": 1450, "result": "win", "username": "bob"},
    }
    return {**entry, **overrides}


def lichess_entry(**overrides: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": "AbCd1234",
        "rated": True,
        "variant": "standard",
        "speed": "blitz",
        "perf": "blitz",
        "createdAt": END_TIME * 1000 - 600_000,
        "lastMoveAt": END_TIME * 1000,
        "status": "mate",
        "players": {
            "white": {"user": {"name": "Alice", "id": "alice"}, "rating": 1500},
            "black": {"user": {"name": "Bob", "id": "bob"}, "rating": 1450},
        },
        "winner": "black",
        "moves": FOOLS_SAN,
    }
    return {**entry, **overrides}
