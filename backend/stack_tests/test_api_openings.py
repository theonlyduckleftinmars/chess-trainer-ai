"""A real API and the real database: the opening of each game, the filters on the
game list and the repertoire.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from redis import Redis
from sqlalchemy import Engine

from stack_tests.api import ApiProcess
from stack_tests.people import Person, call, wipe
from stack_tests.review_helpers import add_game, list_games, read_game, set_game
from stack_tests.sync_helpers import forget_reviews

pytestmark = pytest.mark.usefixtures("clean_limits")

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
