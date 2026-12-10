from pathlib import Path

import chess

from app.history_encoding import HISTORY_MOVES, read_move

GAME = (
    "g4 h5 gxh5 Nf6 h6 Ne4 hxg7 Nc6 gxh8=Q e5 d4 d5 Nc3 Bg4 f3 Bd7 dxe5 f5 exf6 Nxf6 "
    "Nh3 Qe7 Bg2 O-O-O O-O Nxe5 Qxf6 Qxf6"
).split()
CAPTURES = {3, 7, 9, 17, 19, 20, 27, 28}
MARKED = {
    9: "g7h8q",
    19: "e5f6",
    24: "e8c8",
    25: "e1g1",
}


def test_history_is_eight_half_moves_long() -> None:
    assert HISTORY_MOVES == 8


def test_a_move_is_read_as_python_chess_writes_it_before_it_is_pushed() -> None:
    board = chess.Board()
    seen: list[tuple[str, bool]] = []
    for san in GAME:
        move = board.parse_san(san)
        seen.append(read_move(board, move))
        board.push(move)

    assert [text for text, _ in seen] == [m.uci() for m in board.move_stack]
    assert {n for n, (_, captured) in enumerate(seen, start=1) if captured} == CAPTURES
    for number, text in MARKED.items():
        assert seen[number - 1][0] == text


def test_a_castling_move_is_the_kings_two_square_step_and_never_a_capture() -> None:
    board = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")

    for text in ("e1g1", "e1c1"):
        assert read_move(board, chess.Move.from_uci(text)) == (text, False)
    board.turn = chess.BLACK
    for text in ("e8g8", "e8c8"):
        assert read_move(board, chess.Move.from_uci(text)) == (text, False)


def test_en_passant_and_a_capturing_promotion_count_as_captures() -> None:
    passing = chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    promoting = chess.Board("r3k3/1P6/8/8/8/8/8/4K3 w - - 0 1")

    assert read_move(passing, chess.Move.from_uci("e5d6")) == ("e5d6", True)
    assert read_move(promoting, chess.Move.from_uci("b7a8q")) == ("b7a8q", True)
    assert read_move(promoting, chess.Move.from_uci("b7b8q")) == ("b7b8q", False)


def test_no_other_app_module_uses_it_until_the_swap_package_is_ruled_on() -> None:
    app = Path(__file__).resolve().parents[1] / "app"

    users = [
        path.name
        for path in app.glob("*.py")
        if path.name != "history_encoding.py" and "history_encoding" in path.read_text()
    ]

    assert users == []
