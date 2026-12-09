"""A real API and the real database: the opening of each game, the filters on the
game list and the repertoire.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote

import pytest
from redis import Redis
from sqlalchemy import Engine, insert

from stack_tests.api import ApiProcess
from stack_tests.data import SOME_MOVES, table
from stack_tests.people import Person, call, wipe
from stack_tests.review_helpers import add_game, list_games, read_game, set_game
from stack_tests.sync_helpers import forget_reviews

pytestmark = pytest.mark.usefixtures("clean_limits")

TAG_COLUMNS = ("opening_eco", "opening_name", "book_exit_ply", "book_exit_by")
SICILIAN = "Sicilian Defense"
NAJDORF = "Sicilian Defense: Najdorf Variation"
ITALIAN = "Italian Game"


@pytest.fixture(autouse=True)
def clean(
    admin_engine: Engine, redis_client: Redis, person_a: Person, person_b: Person
) -> Iterator[None]:
    def clean_up() -> None:
        forget_reviews(redis_client, person_a.user_id, person_b.user_id)
        wipe(admin_engine, person_a.user_id, person_b.user_id)

    clean_up()
    yield
    clean_up()


def opened(
    admin_engine: Engine,
    person: Person,
    number: int,
    name: str | None,
    ply: int | None = None,
    by: str | None = None,
    **game: Any,
) -> str:
    game_id = add_game(admin_engine, person.user_id, number=number, **game)
    if name is not None:
        set_game(
            admin_engine,
            game_id,
            opening_eco="B90",
            opening_name=name,
            book_exit_ply=ply,
            book_exit_by=by,
        )
    return str(game_id)


def listed(api: ApiProcess, person: Person, query: str = "") -> list[str]:
    response = list_games(api, person, query)
    assert response.status_code == 200, response.text
    return [g["id"] for g in response.json()["data"]]


def test_a_game_shows_its_opening_in_the_list_and_its_book_exit_in_the_detail(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    left = opened(admin_engine, person_a, 1, NAJDORF, 9, "opponent")
    ended = opened(admin_engine, person_a, 2, ITALIAN)
    plain = opened(admin_engine, person_a, 3, None)

    rows = {g["id"]: g for g in list_games(api, person_a).json()["data"]}

    assert rows[left]["opening"] == {"eco": "B90", "name": NAJDORF}
    assert rows[ended]["opening"] == {"eco": "B90", "name": ITALIAN}
    assert rows[plain]["opening"] is None
    assert all("book_exit" not in row for row in rows.values())
    assert read_game(api, person_a, left)["book_exit"] == {"ply": 9, "by": "opponent"}
    assert read_game(api, person_a, left)["opening"] == rows[left]["opening"]
    assert read_game(api, person_a, ended)["book_exit"] is None
    assert read_game(api, person_a, plain)["opening"] is None
    assert read_game(api, person_a, plain)["book_exit"] is None


def test_the_filters_each_narrow_the_list_and_work_together(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    najdorf = opened(admin_engine, person_a, 1, NAJDORF, time_class="blitz")
    bare = opened(
        admin_engine,
        person_a,
        2,
        SICILIAN,
        site="lichess",
        user_color="black",
        time_class="rapid",
    )
    italian = opened(admin_engine, person_a, 3, ITALIAN, time_class="rapid")
    plain = opened(admin_engine, person_a, 4, None, user_color="black")

    def found(query: str) -> set[str]:
        return set(listed(api, person_a, query))

    assert found("") == {najdorf, bare, italian, plain}
    assert found("?opening=Sicilian%20Defense") == {najdorf, bare}
    assert found(f"?opening={NAJDORF.replace(' ', '%20')}") == {najdorf}
    assert found("?opening=Italian%20Game") == {italian}
    assert found("?opening=Sicilian") == set()
    assert found("?opening=Najdorf%20Variation") == set()
    assert found("?color=white") == {najdorf, italian}
    assert found("?color=black") == {bare, plain}
    assert found("?site=lichess") == {bare}
    assert found("?site=chesscom") == {najdorf, italian, plain}
    assert found("?time_class=rapid") == {bare, italian, plain}
    assert found("?time_class=blitz") == {najdorf}
    assert found("?time_class=bullet") == set()
    assert found("?opening=Sicilian%20Defense&color=black") == {bare}
    assert found("?color=white&time_class=rapid&site=chesscom") == {italian}
    assert found("?opening=Sicilian%20Defense&site=lichess&color=white") == set()


def test_a_filtered_list_pages_through_only_its_own_games(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    wanted = [
        opened(admin_engine, person_a, n, SICILIAN, user_color="black")
        for n in (1, 3, 5)
    ]
    for n in (2, 4, 6):
        opened(admin_engine, person_a, n, ITALIAN)

    first = list_games(api, person_a, "?color=black&limit=2").json()
    second = list_games(
        api, person_a, f"?color=black&limit=2&cursor={first['meta']['next_cursor']}"
    ).json()

    assert [g["id"] for g in first["data"]] == [wanted[2], wanted[1]]
    assert [g["id"] for g in second["data"]] == [wanted[0]]
    assert second["meta"]["next_cursor"] is None


def test_a_value_with_sql_in_it_is_just_text_and_a_bad_value_is_a_422(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    opened(admin_engine, person_a, 1, ITALIAN)

    hostile = list_games(api, person_a, "?opening=x%27%20OR%20%271%27%3D%271")
    assert hostile.status_code == 200
    assert hostile.json()["data"] == []
    assert listed(api, person_a)
    for query in ("?opening=%00", "?color=red", "?site=other", "?time_class=daily"):
        refused = list_games(api, person_a, query)
        assert refused.status_code == 422, query
        assert refused.json()["error"]["code"] == "invalid_request"
    assert listed(api, person_a)


def test_user_b_sees_nothing_of_user_as_openings_in_any_listing_or_detail(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    mine = opened(admin_engine, person_a, 1, NAJDORF, 9, "user")
    theirs = opened(admin_engine, person_b, 2, NAJDORF, 5, "opponent")

    assert listed(api, person_a, "?opening=Sicilian%20Defense") == [mine]
    assert listed(api, person_b, "?opening=Sicilian%20Defense") == [theirs]
    for query in ("", "?color=white", "?site=chesscom", "?time_class=rapid"):
        assert set(listed(api, person_b, query)) <= {theirs}
    stranger = call(api, "GET", f"/games/{mine}", person_b.token)
    assert stranger.status_code == 404
    assert NAJDORF not in stranger.text
    assert read_game(api, person_b, theirs)["book_exit"] == {
        "ply": 5,
        "by": "opponent",
    }
    assert read_game(api, person_a, mine)["book_exit"] == {"ply": 9, "by": "user"}


def test_a_user_with_no_games_gets_an_empty_filtered_list(
    api: ApiProcess, person_b: Person
) -> None:
    assert listed(api, person_b, "?opening=Sicilian%20Defense&color=white") == []


def repertoire(api: ApiProcess, person: Person, query: str = "") -> dict[str, Any]:
    response = call(api, "GET", f"/repertoire{query}", person.token)
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def rows_of(data: dict[str, Any], color: str) -> dict[str, dict[str, Any]]:
    return {row["opening"]: row for row in data[color]}


def test_the_repertoire_groups_games_by_color_and_family_with_the_book_figures(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    opened(admin_engine, person_a, 1, NAJDORF, 9, "opponent", result="win")
    opened(admin_engine, person_a, 2, SICILIAN, 5, "user", result="loss")
    opened(admin_engine, person_a, 3, SICILIAN + ": Dragon Variation", result="draw")
    opened(admin_engine, person_a, 4, ITALIAN, 7, None, result="win")
    opened(
        admin_engine, person_a, 5, ITALIAN, 8, "user", result="loss", user_color="black"
    )
    opened(admin_engine, person_a, 6, None, result="win")

    data = repertoire(api, person_a)

    assert data["untagged_games"] == 1
    assert [r["opening"] for r in data["white"]] == [SICILIAN, ITALIAN]
    assert rows_of(data, "white")[SICILIAN] == {
        "opening": SICILIAN,
        "games": 3,
        "wins": 1,
        "draws": 1,
        "losses": 1,
        "win_rate": 0.333,
        "left_book_first": 0.5,
        "average_exit_ply": 7.0,
    }
    assert rows_of(data, "white")[ITALIAN]["left_book_first"] is None
    assert rows_of(data, "white")[ITALIAN]["average_exit_ply"] == 7.0
    assert rows_of(data, "black") == {
        ITALIAN: {
            "opening": ITALIAN,
            "games": 1,
            "wins": 0,
            "draws": 0,
            "losses": 1,
            "win_rate": 0.0,
            "left_book_first": 1.0,
            "average_exit_ply": 8.0,
        }
    }


def test_each_repertoire_row_matches_what_the_game_list_filter_finds(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    names = (NAJDORF, SICILIAN, SICILIAN + ": Dragon Variation", ITALIAN)
    for number, name in enumerate(names):
        opened(admin_engine, person_a, number, name)
        opened(admin_engine, person_a, number + 10, name, user_color="black")

    data = repertoire(api, person_a)

    for color in ("white", "black"):
        for row in data[color]:
            query = f"?opening={quote(row['opening'])}&color={color}"
            assert len(listed(api, person_a, query)) == row["games"], row["opening"]


def test_the_site_and_time_class_filters_narrow_the_repertoire(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    opened(admin_engine, person_a, 1, ITALIAN, time_class="blitz")
    opened(admin_engine, person_a, 2, ITALIAN, time_class="rapid", site="lichess")
    opened(admin_engine, person_a, 3, SICILIAN, time_class="rapid")
    opened(admin_engine, person_a, 4, None, time_class="blitz")

    def counted(query: str) -> tuple[dict[str, int], int]:
        data = repertoire(api, person_a, query)
        return {r["opening"]: r["games"] for r in data["white"]}, data["untagged_games"]

    assert counted("") == ({ITALIAN: 2, SICILIAN: 1}, 1)
    assert counted("?site=lichess") == ({ITALIAN: 1}, 0)
    assert counted("?time_class=blitz") == ({ITALIAN: 1}, 1)
    assert counted("?time_class=rapid") == ({ITALIAN: 1, SICILIAN: 1}, 0)
    assert counted("?site=chesscom&time_class=rapid") == ({SICILIAN: 1}, 0)
    assert counted("?time_class=bullet") == ({}, 0)


def test_only_the_newest_500_games_count(
    api: ApiProcess, admin_engine: Engine, person_a: Person
) -> None:
    first = add_game(admin_engine, person_a.user_id, number=0)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    games = table("games")
    with admin_engine.begin() as connection:
        connection.execute(
            insert(games),
            [
                {
                    "user_id": person_a.user_id,
                    "site": "chesscom",
                    "external_id": f"bulk-{n}",
                    "played_at": base + timedelta(minutes=n),
                    "time_class": "blitz",
                    "user_color": "white",
                    "result": "win",
                    "user_rating": 1000,
                    "opponent_rating": 1000,
                    "moves": SOME_MOVES,
                    "opening_eco": "C50",
                    "opening_name": ITALIAN if n >= 3 else "Old Opening",
                }
                for n in range(503)
            ],
        )
    set_game(admin_engine, first, played_at=base - timedelta(days=1))

    data = repertoire(api, person_a)

    assert {r["opening"]: r["games"] for r in data["white"]} == {ITALIAN: 500}
    assert data["untagged_games"] == 0


def test_user_b_gets_a_repertoire_of_only_their_own_games(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    for number in range(4):
        opened(admin_engine, person_a, number, SICILIAN, 5, "user")
    opened(admin_engine, person_a, 4, None)
    opened(admin_engine, person_b, 5, ITALIAN, 9, "opponent", result="loss")

    mine = repertoire(api, person_a)
    theirs = repertoire(api, person_b)

    assert [(r["opening"], r["games"]) for r in mine["white"]] == [(SICILIAN, 4)]
    assert mine["untagged_games"] == 1
    assert [(r["opening"], r["games"]) for r in theirs["white"]] == [(ITALIAN, 1)]
    assert theirs["black"] == []
    assert theirs["untagged_games"] == 0
    for query in ("?site=chesscom", "?time_class=rapid", "?time_class=blitz"):
        assert SICILIAN not in str(repertoire(api, person_b, query))


def test_a_user_with_no_games_gets_empty_tables_and_a_bad_filter_is_a_422(
    api: ApiProcess, person_b: Person
) -> None:
    assert repertoire(api, person_b) == {
        "white": [],
        "black": [],
        "left_out": {"white": 0, "black": 0},
        "untagged_games": 0,
    }
    for query in ("?site=other", "?time_class=daily", "?site=%00"):
        refused = call(api, "GET", f"/repertoire{query}", person_b.token)
        assert refused.status_code == 422, query
        assert refused.json()["error"]["code"] == "invalid_request"


def test_the_repertoire_needs_a_token(api: ApiProcess) -> None:
    assert call(api, "GET", "/repertoire").status_code == 401


def test_the_export_holds_the_opening_columns_of_the_users_own_games_only(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    opened(admin_engine, person_a, 1, NAJDORF, 9, "opponent")
    opened(admin_engine, person_b, 2, ITALIAN, 4, "user")

    response = call(api, "GET", "/account/export", person_a.token)

    [game] = response.json()["data"]["games"]
    assert {k: game[k] for k in TAG_COLUMNS} == {
        "opening_eco": "B90",
        "opening_name": NAJDORF,
        "book_exit_ply": 9,
        "book_exit_by": "opponent",
    }
    assert ITALIAN not in response.text


def bulk_families(admin_engine: Engine, person: Person, white: int, black: int) -> None:
    add_game(admin_engine, person.user_id, number=0)
    base = datetime(2026, 1, 1, tzinfo=UTC)
    colors = ["white"] * white + ["black"] * black
    with admin_engine.begin() as connection:
        connection.execute(
            insert(table("games")),
            [
                {
                    "user_id": person.user_id,
                    "site": "chesscom",
                    "external_id": f"family-{n}",
                    "played_at": base + timedelta(minutes=n),
                    "time_class": "blitz",
                    "user_color": color,
                    "result": "win",
                    "user_rating": 1000,
                    "opponent_rating": 1000,
                    "moves": SOME_MOVES,
                    "opening_eco": "C50",
                    "opening_name": f"Family {n:03d}: Variation",
                }
                for n, color in enumerate(colors)
            ],
        )


def test_the_repertoire_says_how_many_openings_were_cut_for_the_user_who_has_them(
    api: ApiProcess, admin_engine: Engine, person_a: Person, person_b: Person
) -> None:
    bulk_families(admin_engine, person_a, white=57, black=51)
    opened(admin_engine, person_b, 1, ITALIAN)

    mine = repertoire(api, person_a)
    theirs = repertoire(api, person_b)

    assert (len(mine["white"]), len(mine["black"])) == (50, 50)
    assert mine["left_out"] == {"white": 7, "black": 1}
    assert [r["opening"] for r in theirs["white"]] == [ITALIAN]
    assert theirs["left_out"] == {"white": 0, "black": 0}
    assert repertoire(api, person_a, "?site=lichess")["left_out"] == {
        "white": 0,
        "black": 0,
    }
