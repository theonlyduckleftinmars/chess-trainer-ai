from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from tests.support import FakeCounter, user_of

CANARY = "canary-9e2a6"
DIALECT = postgresql.dialect()  # type: ignore[no-untyped-call]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def sql(statement: Any) -> str:
    return " ".join(str(statement.compile(dialect=DIALECT)).split())


def params(statement: Any) -> list[Any]:
    return list(statement.compile(dialect=DIALECT).params.values())


def played(
    color: str,
    result: str,
    name: str | None,
    ply: int | None = None,
    by: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        user_color=color,
        result=result,
        opening_name=name,
        book_exit_ply=ply,
        book_exit_by=by,
    )


def repertoire(
    client: TestClient, token: str, session: MagicMock, rows: list[Any], query: str = ""
) -> dict[str, Any]:
    session.execute.return_value.all.return_value = rows
    response = client.get(f"/repertoire{query}", headers=auth(token))
    assert response.status_code == 200, response.text
    data: dict[str, Any] = response.json()["data"]
    return data


def test_an_opening_is_its_family_the_name_before_the_first_colon(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = repertoire(
        client,
        token,
        session,
        [
            played(
                "white", "win", "Sicilian Defense: Najdorf Variation", 9, "opponent"
            ),
            played(
                "white",
                "loss",
                "Sicilian Defense: Dragon Variation: Yugoslav",
                12,
                "user",
            ),
            played("white", "draw", "Sicilian Defense"),
            played("white", "win", "Italian Game: Two Knights Defense", 6, "user"),
        ],
    )

    assert [row["opening"] for row in data["white"]] == [
        "Sicilian Defense",
        "Italian Game",
    ]
    assert data["black"] == []


def test_a_row_has_the_counts_the_win_rate_and_the_book_exit_figures(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = repertoire(
        client,
        token,
        session,
        [
            played(
                "black", "win", "Sicilian Defense: Najdorf Variation", 9, "opponent"
            ),
            played("black", "loss", "Sicilian Defense: Dragon Variation", 12, "user"),
            played("black", "draw", "Sicilian Defense"),
            played("black", "loss", "Sicilian Defense: Alapin Variation", 4, "user"),
        ],
    )

    assert data["black"] == [
        {
            "opening": "Sicilian Defense",
            "games": 4,
            "wins": 1,
            "draws": 1,
            "losses": 2,
            "win_rate": 0.25,
            "left_book_first": 0.667,
            "average_exit_ply": 8.3,
        }
    ]


def test_the_two_colors_are_kept_apart(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = repertoire(
        client,
        token,
        session,
        [
            played("white", "win", "Italian Game"),
            played("black", "loss", "Italian Game"),
            played("black", "loss", "Italian Game"),
        ],
    )

    assert [(r["opening"], r["games"], r["wins"]) for r in data["white"]] == [
        ("Italian Game", 1, 1)
    ]
    assert [(r["opening"], r["games"], r["losses"]) for r in data["black"]] == [
        ("Italian Game", 2, 2)
    ]


def test_left_book_first_counts_only_exits_that_have_a_player(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = repertoire(
        client,
        token,
        session,
        [
            played("white", "win", "Italian Game", 8, "user"),
            played("white", "win", "Italian Game", 10, "opponent"),
            played("white", "win", "Italian Game", 12, None),
            played("white", "win", "Italian Game"),
        ],
    )

    [row] = data["white"]
    assert row["left_book_first"] == 0.5
    assert row["average_exit_ply"] == 10.0
    assert row["games"] == 4


def test_with_no_exit_there_is_nothing_to_average_and_no_share(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = repertoire(client, token, session, [played("white", "draw", "Italian Game")])

    [row] = data["white"]
    assert (row["left_book_first"], row["average_exit_ply"]) == (None, None)
    assert (row["win_rate"], row["draws"]) == (0.0, 1)


def test_every_opening_is_listed_even_one_with_a_single_game_most_games_first(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [
        played("white", "win", "Scotch Game"),
        played("white", "win", "Ruy Lopez: Berlin Defense"),
        played("white", "loss", "Ruy Lopez"),
        played("white", "loss", "Ruy Lopez: Marshall Attack"),
        played("white", "loss", "Alekhine Defense"),
        played("white", "draw", "Alekhine Defense: Four Pawns Attack"),
    ]

    data = repertoire(client, token, session, rows)

    assert [(r["opening"], r["games"]) for r in data["white"]] == [
        ("Ruy Lopez", 3),
        ("Alekhine Defense", 2),
        ("Scotch Game", 1),
    ]


def test_at_most_fifty_rows_a_color_and_the_openings_cut_are_counted(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [played("white", "win", f"Opening {n:02d}") for n in range(60)]
    rows += [played("white", "win", "Opening 59")] * 2
    rows += [played("black", "win", f"Defense {n:02d}") for n in range(51)]

    data = repertoire(client, token, session, rows)

    assert len(data["white"]) == 50
    assert data["white"][0]["opening"] == "Opening 59"
    assert data["white"][0]["games"] == 3
    assert len(data["black"]) == 50
    assert data["left_out"] == {"white": 10, "black": 1}
    assert set(data) == {"white", "black", "left_out", "untagged_games"}


@pytest.mark.parametrize("families", [0, 1, 49, 50])
def test_nothing_is_left_out_with_fifty_openings_or_fewer(
    client: TestClient, token: str, session: MagicMock, families: int
) -> None:
    rows = [played("white", "win", f"Opening {n:02d}") for n in range(families)]
    rows += [played("black", "win", f"Defense {n:02d}") for n in range(families)]

    data = repertoire(client, token, session, rows)

    assert len(data["white"]) == len(data["black"]) == families
    assert data["left_out"] == {"white": 0, "black": 0}


def test_left_out_counts_openings_not_games(
    client: TestClient, token: str, session: MagicMock
) -> None:
    rows = [played("white", "win", f"Opening {n:02d}") for n in range(51)]
    rows += [played("white", "loss", "Opening 00: Variation")] * 40
    rows += [played("white", "loss", "Opening 50: Variation")] * 7

    data = repertoire(client, token, session, rows)

    assert data["left_out"] == {"white": 1, "black": 0}
    assert {r["opening"] for r in data["white"]}.isdisjoint({"Opening 49"})
    assert sum(r["games"] for r in data["white"]) == 98 - 1


def test_games_with_no_opening_are_counted_and_stay_out_of_the_tables(
    client: TestClient, token: str, session: MagicMock
) -> None:
    data = repertoire(
        client,
        token,
        session,
        [
            played("white", "win", None),
            played("black", "loss", None),
            played("black", "loss", "Italian Game"),
        ],
    )

    assert data["untagged_games"] == 2
    assert data["white"] == []
    assert [r["games"] for r in data["black"]] == [1]


def test_no_games_is_two_empty_tables_and_no_untagged_games(
    client: TestClient, token: str, session: MagicMock
) -> None:
    assert repertoire(client, token, session, []) == {
        "white": [],
        "black": [],
        "left_out": {"white": 0, "black": 0},
        "untagged_games": 0,
    }


def test_the_query_is_for_this_user_the_newest_500_games_and_nothing_else(
    client: TestClient, token: str, session: MagicMock
) -> None:
    repertoire(client, token, session, [])

    [call] = session.execute.call_args_list
    statement = call.args[0]
    text = sql(statement)
    assert text.startswith("SELECT games.user_color, games.result, games.opening_name")
    assert "games.book_exit_ply, games.book_exit_by FROM games" in text
    assert "WHERE games.user_id = %(user_id_1)s" in text
    assert " AND " not in text.split(" WHERE ")[1].split(" ORDER BY ")[0]
    assert "ORDER BY games.played_at DESC, games.id DESC LIMIT %(param_1)s" in text
    assert params(statement) == [user_of(token), 500]


def test_site_and_time_class_are_equality_checks_on_bound_values(
    client: TestClient, token: str, session: MagicMock
) -> None:
    repertoire(client, token, session, [], "?site=lichess&time_class=blitz")

    statement = session.execute.call_args.args[0]
    text = sql(statement)
    assert "games.site = %(site_1)s" in text
    assert "games.time_class = %(time_class_1)s" in text
    assert "games.user_id = %(user_id_1)s" in text
    assert {user_of(token), "lichess", "blitz"} <= set(params(statement))


@pytest.mark.parametrize(
    "query",
    [
        f"site={CANARY}",
        "site=",
        "site=Lichess",
        "site=chess.com",
        f"time_class={CANARY}",
        "time_class=",
        "time_class=daily",
        "time_class=Blitz",
    ],
)
def test_a_value_outside_the_vocabulary_is_a_422_that_does_not_repeat_it(
    client: TestClient, token: str, session: MagicMock, query: str
) -> None:
    response = client.get(f"/repertoire?{query}", headers=auth(token))

    assert response.status_code == 422
    assert CANARY not in response.text
    session.execute.assert_not_called()


def test_the_repertoire_needs_a_token(client: TestClient) -> None:
    assert client.get("/repertoire").status_code == 401


def test_the_repertoire_counts_as_a_read(
    client: TestClient, token: str, session: MagicMock, counter: FakeCounter
) -> None:
    repertoire(client, token, session, [])

    user = user_of(token)
    assert counter.cells[f"rl:user:{user}:read"][0] == 1
    assert f"rl:user:{user}:write" not in counter.cells


def test_a_post_is_not_allowed(
    client: TestClient, token: str, session: MagicMock
) -> None:
    response = client.post("/repertoire", headers=auth(token))

    assert response.status_code == 405
    session.execute.assert_not_called()
