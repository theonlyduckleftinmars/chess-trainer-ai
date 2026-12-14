import re
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from app.chess_accounts import USERNAME_PATTERN
from app.goals import SetGoal
from app.vocab import Site, TimeClass

MIGRATIONS = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
TABLES_SQL = (MIGRATIONS / "20261208120100_tables_and_policies.sql").read_text()
RATINGS_SQL = (MIGRATIONS / "20261211130000_account_ratings.sql").read_text()


def listed(column: str) -> list[set[str]]:
    found = re.findall(rf"check \({column} in \(([^)]*)\)\)", TABLES_SQL + RATINGS_SQL)
    return [set(re.findall(r"'([^']*)'", items)) for items in found]


@pytest.mark.parametrize(
    ("column", "values"), [("site", Site), ("time_class", TimeClass)]
)
def test_every_check_list_in_the_database_matches_the_api(
    column: str, values: object
) -> None:
    lists = listed(column)

    assert lists
    assert all(items == set(get_args(values)) for items in lists)


def test_the_username_rule_is_the_databases_with_capitals_allowed_and_lowered() -> None:
    [database] = re.findall(r"username ~ '([^']*)'", TABLES_SQL)

    assert USERNAME_PATTERN.replace("A-Za-z", "a-z") == database


def test_the_rating_bounds_are_the_databases() -> None:
    bounds = set(re.findall(r"_rating between (\d+) and (\d+)", TABLES_SQL))
    [(low, high)] = bounds

    assert SetGoal(current_rating=int(low), goal_rating=int(high))
    for outside in (int(low) - 1, int(high) + 1):
        with pytest.raises(ValidationError):
            SetGoal(current_rating=outside, goal_rating=int(low))
        with pytest.raises(ValidationError):
            SetGoal(current_rating=int(low), goal_rating=outside)
