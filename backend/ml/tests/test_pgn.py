import io

import pytest

from ml.pgn import (
    GameReader,
    RawGame,
    Screened,
    clock_seconds,
    played_at,
    read_tags,
    screen,
    time_class,
)
from tests.pipeline_support import (
    header,
    sample_games,
    with_id,
    with_tag,
    zstd_frames,
)


def raw(game: str) -> RawGame:
    lines = io.BytesIO(game.encode()).readlines()
    return next(GameReader(lines).games())


def screened(game: str) -> Screened | str:
    return screen(read_tags(raw(game).headers))


def test_the_games_come_out_one_by_one_with_headers_and_moves_apart() -> None:
    games = sample_games()[:3]
    stream = io.BytesIO("".join(games).encode())

    found = list(GameReader(stream).games())

    assert len(found) == 3
    assert found[1].headers[0] == b'[Event "Rated Blitz game"]\n'
    assert found[1].headers[-1].startswith(b"[Termination ")
    assert found[1].movetext[0] == b"\n"
    assert b"%clk" in found[1].movetext[1]


def test_text_before_the_first_event_is_ignored() -> None:
    stream = io.BytesIO(b"junk\n" + sample_games()[0].encode())

    assert len(list(GameReader(stream).games())) == 1


def test_skipping_counts_event_lines_and_then_reads_the_next_game() -> None:
    games = [with_id(g, n) for n, g in enumerate(sample_games()[:5])]
    reader = GameReader(io.BytesIO("".join(games).encode()))

    reader.skip(2)
    rest = list(reader.games())

    assert [header(g, "Site") for g in games[2:]] == [
        read_tags(r.headers)["Site"].decode() for r in rest
    ]


def test_skipping_nothing_or_everything_is_allowed() -> None:
    games = sample_games()[:2]
    first = GameReader(io.BytesIO("".join(games).encode()))
    first.skip(0)
    last = GameReader(io.BytesIO("".join(games).encode()))
    last.skip(2)

    assert len(list(first.games())) == 2
    assert list(last.games()) == []


def test_a_stream_shorter_than_the_games_to_skip_is_refused() -> None:
    reader = GameReader(io.BytesIO(sample_games()[0].encode()))

    with pytest.raises(ValueError, match="only 1 games"):
        reader.skip(2)


def test_two_zstd_frames_are_read_as_one_stream() -> None:
    from ml.lichess import decompressed

    games = [with_id(g, n) for n, g in enumerate(sample_games()[:6])]
    blob = zstd_frames("".join(games), frames=2)

    found = list(GameReader(decompressed(io.BytesIO(blob))).games())

    assert len(found) == 6


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        (b"179+0", None),
        (b"180+0", "blitz"),
        (b"300+3", "blitz"),
        (b"0+4", None),
        (b"60+3", "blitz"),
        (b"479+0", "blitz"),
        (b"440+1", "rapid"),
        (b"480+0", "rapid"),
        (b"600+5", "rapid"),
        (b"1499+0", "rapid"),
        (b"1500+0", None),
        (b"900+10", "rapid"),
        (b"900+15", None),
        (b"-", None),
        (b"", None),
        (b"abc", None),
    ],
)
def test_the_time_class_is_base_plus_forty_times_increment(
    control: bytes, expected: str | None
) -> None:
    assert time_class(control) == expected


def test_every_sample_game_gets_the_class_its_event_names() -> None:
    words = {"Blitz": "blitz", "Rapid": "rapid"}
    seen = set()
    for game in sample_games():
        word = header(game, "Event").split()[1]
        got = time_class(header(game, "TimeControl").encode())
        assert got == words.get(word)
        seen.add(got)

    assert seen == {"blitz", "rapid", None}


def test_a_sample_game_that_passes_every_filter_is_described() -> None:
    game = sample_games()[0]

    found = screened(game)

    assert found == Screened("sample01", "blitz", 1136, 1173)


def test_the_site_may_use_the_old_or_the_new_address_form() -> None:
    game = sample_games()[0]
    old = game.replace("/game/sample01", "/AbCd1234")

    assert isinstance(found := screened(old), Screened)
    assert found.game_id == "AbCd1234"
    assert screened(game.replace("sample01", "short")) == "site"
    assert screened(game.replace("lichess.org", "example.com")) == "site"
    assert screened(with_tag(game, "Site", None)) == "site"


@pytest.mark.parametrize(
    ("tag", "value", "reason"),
    [
        ("Termination", "Abandoned", "termination"),
        ("Termination", "Rules infraction", "termination"),
        ("Termination", "Normal ", "termination"),
        ("TimeControl", "60+0", "time_class"),
        ("TimeControl", "-", "time_class"),
        ("WhiteElo", "599", "rating"),
        ("BlackElo", "2601", "rating"),
        ("WhiteElo", "?", "rating"),
        ("BlackElo", "abc", "rating"),
        ("WhiteTitle", "BOT", "bot"),
        ("BlackTitle", "BOT", "bot"),
    ],
)
def test_a_game_that_fails_a_header_filter_says_why(
    tag: str, value: str, reason: str
) -> None:
    game = with_tag(sample_games()[0], tag, value)

    assert screened(game) == reason


def test_titled_players_who_are_not_bots_stay_in() -> None:
    game = with_tag(sample_games()[0], "WhiteTitle", "GM")

    assert isinstance(screened(game), Screened)


@pytest.mark.parametrize(
    ("low", "high"), [("600", "2600"), ("2600", "600"), ("1500", "1500")]
)
def test_both_ratings_may_sit_on_the_edges(low: str, high: str) -> None:
    game = with_tag(with_tag(sample_games()[0], "WhiteElo", low), "BlackElo", high)

    assert isinstance(screened(game), Screened)


def test_a_bot_is_dropped_even_when_another_filter_would_drop_it_too() -> None:
    slow_bot = with_tag(sample_games()[0], "WhiteTitle", "BOT")
    game = with_tag(slow_bot, "TimeControl", "60+0")

    assert screened(game) == "bot"


def test_the_game_time_comes_from_the_utc_tags_when_both_are_there() -> None:
    game = sample_games()[0]
    stamped = with_tag(with_tag(game, "UTCDate", "2026.11.03"), "UTCTime", "04:05:06")

    assert played_at(read_tags(raw(game).headers)) is None
    assert played_at(read_tags(raw(stamped).headers)) == "2026.11.03 04:05:06"


def test_clocks_are_read_in_seconds_with_optional_fractions() -> None:
    text = (
        b"1. e4 { [%clk 0:03:00] } 1... e5 { [%eval 0.2] [%clk 1:00:01.5] } "
        b"2. Nf3 { [%clk 0:00:09] }"
    )

    assert clock_seconds(text) == [180.0, 3601.5, 9.0]


def test_a_header_line_without_quotes_is_skipped() -> None:
    tags = read_tags([b"[Site ]\n", b'[TimeControl "60+0"]\n'])

    assert tags == {"TimeControl": b"60+0"}


def test_the_reader_knows_it_has_seen_the_end_only_when_it_has() -> None:
    games = sample_games()[:3]
    reader = GameReader(io.BytesIO("".join(games).encode()))
    reading = reader.games()

    next(reading)
    next(reading)
    assert not reader.exhausted
    next(reading)
    assert reader.exhausted

    skipped = GameReader(io.BytesIO("".join(games).encode()))
    skipped.skip(1)
    assert not skipped.exhausted
    all_skipped = GameReader(io.BytesIO("".join(games).encode()))
    all_skipped.skip(3)
    assert all_skipped.exhausted


@pytest.mark.parametrize(
    ("date", "time"),
    [
        (b"2026.11.0", b"00:00:00"),
        (b"2026-11-01", b"00:00:00"),
        (b"2026.11.01", b"0:00:00"),
        (b"2026.11.01", b"00:00:00.5"),
        (b"2026.11.01", b"00:00:00 extra"),
        (b"\xff\xfe", b"00:00:00"),
        (b"2026.11.01", b"\xff"),
        (b"2026.11.01\n", b"00:00:00"),
        (b"????.??.??", b"??:??:??"),
        (b"", b""),
    ],
)
def test_a_game_time_that_is_not_a_utc_date_and_time_is_ignored(
    date: bytes, time: bytes
) -> None:
    assert played_at({"UTCDate": date, "UTCTime": time}) is None
