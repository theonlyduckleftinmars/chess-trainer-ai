import hashlib
from pathlib import Path

import chess
import pytest

from app import openings
from app.openings import Book, BookError, Tag, book, load, parse_line, position_key
from app.vocab import Color, ExitBy

DATA = Path(openings.__file__).parent / "openings_data"
PINNED = {
    "a.tsv": "3282e4c9155289a29224f9a85fba0decb46efa35c2fa5e39662d2ac48fb0f793",
    "b.tsv": "2744a3890879bd9dce79093147fe5b6c3a9d9d42a3388af698e67b6829be1c48",
    "c.tsv": "447bbd4b15d68067b150faf12bf66aa14b18582cf80d736aaa7c0081131806ef",
    "d.tsv": "1cf4057a8aece94f27bb3f278ad410ee2844831a642364eeceaafa091dbcceda",
    "e.tsv": "48c6f6645b031a5937c8386839debab0e2e48837251687ba1afb6369677f8546",
}
HEADER = "eco\tname\tpgn"
SMALL = [
    ("C20", "King's Pawn Game", "1. e4 e5"),
    ("C40", "King's Knight Opening", "1. e4 e5 2. Nf3"),
    ("C45", "Scotch Game", "1. e4 e5 2. Nf3 Nc6 3. d4 exd4"),
]
ONE_LINE = "A00\tGrob Opening\t1. g4"
LONG = [
    ("C60", "Ruy Lopez", "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O Be7"),
    ("C50", "Italian Game", "1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d3 d6"),
    (
        "D30",
        "Queen's Gambit Declined",
        "1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7 5. e3 O-O",
    ),
    ("A10", "English Opening", "1. c4 e5 2. Nc3 Nf6"),
]


def uci(line: str) -> str:
    board = chess.Board()
    for token in line.split():
        if not token.endswith("."):
            board.push_san(token)
    return " ".join(move.uci() for move in board.move_stack)


def small() -> Book:
    return Book(parse_line(*row) for row in SMALL)


def write_files(directory: Path, rows: list[str], header: str = HEADER) -> Path:
    for index, name in enumerate(PINNED):
        body = "\n".join([header, *(rows if index == 0 else [])]) + "\n"
        (directory / name).write_text(body, encoding="utf-8")
    return directory


def tagged(
    opening_name: str | None = None,
    eco: str | None = None,
    ply: int | None = None,
    by: ExitBy | None = None,
) -> Tag:
    return Tag(eco, opening_name, ply, by)


def test_the_five_files_are_the_ones_pinned_at_the_lichess_commit() -> None:
    found = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in DATA.glob("*.tsv")
    }

    assert found == PINNED
    assert sum(path.stat().st_size for path in DATA.iterdir()) <= 1_000_000


def test_the_notice_names_the_source_the_commit_and_the_license() -> None:
    notice = (DATA / "NOTICE.txt").read_text()

    assert "https://github.com/lichess-org/chess-openings" in notice
    assert "48a8c0e733facfdc9a3723fe882e51ec28014074" in notice
    assert "CC0" in notice


def test_book_moves_lead_into_lines_of_ten_half_moves_by_count_then_uci() -> None:
    start = chess.Board()

    found = Book(parse_line(*row) for row in LONG).book_moves(start)
    tied = Book(parse_line(*row) for row in (LONG[0], LONG[2])).book_moves(start)

    assert found == [("e2e4", 2), ("d2d4", 1)]
    assert tied == [("d2d4", 1), ("e2e4", 1)]
    assert start == chess.Board()


def test_the_real_book_loads_once_and_every_first_move_is_named() -> None:
    assert book() is book()

    for move in chess.Board().legal_moves:
        assert book().tag(move.uci(), "white").opening_name is not None


def test_a_position_key_has_the_en_passant_square_only_when_a_capture_is_legal() -> (
    None
):
    after_a4 = chess.Board()
    after_a4.push_san("a4")
    after_d5 = chess.Board()
    for san in ("e4", "Nf6", "e5", "d5"):
        after_d5.push_san(san)

    assert position_key(after_a4).split(" ")[3] == "-"
    assert position_key(after_d5).split(" ")[3] == "d6"
    assert position_key(chess.Board()) == chess.Board().epd()


def test_a_game_that_ends_in_book_has_an_opening_and_no_exit() -> None:
    result = book().tag(uci("1. e4 e5"), "white")

    assert result == tagged("King's Pawn Game", "C20")


def test_the_opening_is_the_last_named_position_even_if_the_game_stops_between() -> (
    None
):
    result = small().tag(uci("1. e4 e5 2. Nf3 Nc6"), "white")

    assert result == tagged("King's Knight Opening", "C40")


@pytest.mark.parametrize(
    ("color", "by"), [("white", "user"), ("black", "opponent")], ids=str
)
def test_the_exit_is_the_half_move_after_the_last_book_position_and_by_names_its_player(
    color: Color, by: ExitBy
) -> None:
    result = small().tag(uci("1. e4 e5 2. Nf3 Nc6 3. Bb5"), color)

    assert result == tagged("King's Knight Opening", "C40", 5, by)


def test_black_leaving_book_is_the_users_exit_when_the_user_plays_black() -> None:
    mine = small().tag(uci("1. e4 c5"), "black")
    theirs = small().tag(uci("1. e4 c5"), "white")

    assert mine == tagged(None, None, 2, "user")
    assert theirs == tagged(None, None, 2, "opponent")


def test_a_game_that_never_enters_a_named_line_leaves_book_on_the_first_move() -> None:
    assert small().tag(uci("1. a3"), "white") == tagged(None, None, 1, "user")


def test_when_a_line_ends_and_the_game_goes_on_the_exit_has_no_player() -> None:
    result = small().tag(uci("1. e4 e5 2. Nf3 Nc6 3. d4 exd4 4. Nxd4"), "white")

    assert result == tagged("Scotch Game", "C45", 7, None)


def test_the_same_game_in_the_real_book_ends_a_line_with_no_player_too() -> None:
    line = "1. Nh3 d5 2. g3 e5 3. f4 Bxh3 4. Bxh3 exf4 5. O-O fxg3 6. hxg3"

    result = book().tag(uci(line + " Nf6"), "black")

    assert result == Tag("A00", "Amar Opening: Paris Gambit, Gent Gambit", 12, None)


def test_a_transposition_is_the_same_position_and_so_the_same_opening() -> None:
    by_order = book().tag(uci("1. d4 Nf6 2. c4"), "white")
    transposed = book().tag(uci("1. c4 Nf6 2. d4"), "white")

    assert by_order == Tag("A50", "Indian Defense: Normal Variation", None, None)
    assert transposed == by_order
    assert book().tag(uci("1. d4 e6 2. e4"), "white") == book().tag(
        uci("1. e4 e6 2. d4"), "white"
    )


def test_an_en_passant_square_that_can_be_used_makes_the_position_a_different_one() -> (
    None
):
    with_capture = book().tag(uci("1. Nc3 e5 2. f4 exf4 3. e4"), "white")
    same_board = book().tag(uci("1. e4 e5 2. f4 exf4 3. Nc3"), "white")

    assert with_capture.opening_name == "Van Geet Opening: Nowokunski Gambit"
    assert same_board.opening_name == "King's Gambit Accepted: Mason-Keres Gambit"


def test_a_position_reached_again_after_leaving_book_counts_as_the_last_one() -> None:
    result = small().tag(uci("1. e4 e5 2. Nf3 Nf6 3. Ng1 Ng8"), "white")

    assert result == tagged("King's Pawn Game", "C20")


def test_only_the_first_40_half_moves_can_name_the_opening() -> None:
    shuffle = "Nf3 Nf6 Ng1 Ng8 " * 10
    game = uci(f"1. e4 e5 2. {shuffle}")

    assert small().tag(game, "white") == tagged("King's Knight Opening", "C40")
    assert game.count(" ") + 1 > openings.OPENING_PLIES


def test_a_game_with_a_move_that_is_not_legal_is_refused() -> None:
    with pytest.raises(ValueError, match="illegal"):
        small().tag("e2e5", "white")


@pytest.mark.parametrize("moves", ["a1a1", "e2e4 a1a1", "e2e4 e7e5 a1a1 a1a1"])
def test_a_stored_move_from_a1_to_a1_is_a_null_move_and_is_refused(moves: str) -> None:
    with pytest.raises(ValueError, match="null"):
        small().tag(moves, "white")


def test_files_that_are_right_load(tmp_path: Path) -> None:
    loaded = load(write_files(tmp_path, [ONE_LINE]))

    assert loaded.tag("g2g4", "white") == tagged("Grob Opening", "A00")


@pytest.mark.parametrize(
    "row",
    [
        "A00\tGrob Opening",
        "A00\tGrob Opening\t1. g4\textra",
        "F00\tGrob Opening\t1. g4",
        "a00\tGrob Opening\t1. g4",
        "A0\tGrob Opening\t1. g4",
        "A000\tGrob Opening\t1. g4",
        "A00\t\t1. g4",
        f"A00\t{'x' * 121}\t1. g4",
        "A00\tGrob\x07Opening\t1. g4",
        "A00\tGrob\x1bOpening\t1. g4",
        "A00\tGrob Opening\t1. g5",
        "A00\tGrob Opening\t1. g4 g4",
        "A00\tGrob Opening\t1. g4 --",
        "A00\tGrob Opening\t1. g4 Z0",
        "A00\tGrob Opening\t",
        "A00\tGrob Opening\t1.",
        "A00\tGrob Opening\t1. g4!!",
        "A00\tGrob Opening\t1. g4\r",
        "A00\tGrob Opening\t1. g4\n\nA00\tOther\t1. e4",
        "A00\tGrob Opening\t1. g4\nA01\tSame position\t1. g4",
    ],
)
def test_files_with_bad_data_are_refused(tmp_path: Path, row: str) -> None:
    with pytest.raises(BookError):
        load(write_files(tmp_path, [row]))


@pytest.mark.parametrize(
    "header", ["", "eco\tname", "ECO\tname\tpgn", "eco\tname\tpgn\tx", "name\teco\tpgn"]
)
def test_files_with_another_header_are_refused(tmp_path: Path, header: str) -> None:
    with pytest.raises(BookError, match="header"):
        load(write_files(tmp_path, [ONE_LINE], header))


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    write_files(tmp_path, [ONE_LINE])
    (tmp_path / "c.tsv").unlink()

    with pytest.raises(BookError, match="c.tsv"):
        load(tmp_path)


def test_a_name_of_120_characters_is_accepted(tmp_path: Path) -> None:
    row = f"A00\t{'x' * 120}\t1. g4"

    assert load(write_files(tmp_path, [row])).tag("g2g4", "white").opening_name == (
        "x" * 120
    )


def test_a_file_that_is_not_text_is_refused(tmp_path: Path) -> None:
    write_files(tmp_path, [ONE_LINE])
    (tmp_path / "b.tsv").write_bytes(b"eco\tname\tpgn\n\xff\xfe\n")

    with pytest.raises(BookError, match="b.tsv"):
        load(tmp_path)


def test_a_refusal_names_the_file_and_the_line(tmp_path: Path) -> None:
    with pytest.raises(BookError, match=r"a\.tsv, line 3"):
        load(write_files(tmp_path, [ONE_LINE, "F00\tGrob Opening\t1. g4"]))
