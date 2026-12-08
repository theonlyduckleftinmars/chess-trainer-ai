import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app.deps import user_must_exist
from app.envelope import ApiError

ERRORS = [DBAPIError, IntegrityError, ProgrammingError]


def violation(kind: type[DBAPIError], code: str) -> DBAPIError:
    return kind("insert", None, Exception({"C": code}))


@pytest.mark.parametrize("kind", ERRORS)
def test_a_foreign_key_violation_means_the_account_is_gone_and_is_a_401(
    kind: type[DBAPIError],
) -> None:
    with pytest.raises(ApiError) as caught, user_must_exist():
        raise violation(kind, "23503")

    assert caught.value.status_code == 401
    assert caught.value.code == "unauthorized"
    assert caught.value.headers == {"WWW-Authenticate": "Bearer"}


@pytest.mark.parametrize("kind", ERRORS)
@pytest.mark.parametrize("code", ["23505", "23514", "23502", "57014", ""])
def test_any_other_database_error_is_not_hidden(
    kind: type[DBAPIError], code: str
) -> None:
    with pytest.raises(kind), user_must_exist():
        raise violation(kind, code)


def test_other_errors_pass_through() -> None:
    with pytest.raises(ValueError, match="bug"), user_must_exist():
        raise ValueError("bug")
