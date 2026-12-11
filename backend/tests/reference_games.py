import chess

LINE = (
    "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1 f8e7 f1e1 b7b5 a4b3 d7d6 c2c3 "
    "e8g8 h2h3 c6a5 b3c2 c7c5 d2d4 d8c7"
).split(" ")


def movetext(moves: list[str]) -> str:
    board = chess.Board()
    parts = []
    for number, uci in enumerate(moves):
        san = board.san(chess.Move.from_uci(uci))
        parts.append(f"{number // 2 + 1}. {san}" if number % 2 == 0 else san)
        board.push_uci(uci)
    return " ".join(parts)


def pgn(
    name: str,
    white: object = 1450,
    black: object = 1480,
    control: str = "300+0",
    result: str = "1-0",
    termination: str = "Normal",
    moves: list[str] | None = None,
    extra: str = "",
) -> str:
    played = LINE if moves is None else moves
    return (
        f'[Event "Rated game"]\n[Site "https://lichess.org/{name}"]\n'
        f'[Result "{result}"]\n[WhiteElo "{white}"]\n[BlackElo "{black}"]\n'
        f'[TimeControl "{control}"]\n[Termination "{termination}"]\n{extra}\n'
        f"{movetext(played)} {result}\n\n"
    )
