import pytest
from sqlalchemy.exc import IntegrityError

from app.deps import user_must_exist
from app.envelope import ApiError


def violation(code: str) -> IntegrityError:
    return IntegrityError("insert", None, Exception({"C": code}))


def test_a_foreign_key_violation_means_the_account_is_gone_and_is_a_401() -> None:
    with pytest.raises(ApiError) as caught, user_must_exist():
        raise violation("23503")

    assert caught.value.status_code == 401
    assert caught.value.code == "unauthorized"
    assert caught.value.headers == {"WWW-Authenticate": "Bearer"}


@pytest.mark.parametrize("code", ["23505", "23514", "23502", ""])
def test_any_other_integrity_error_is_not_hidden(code: str) -> None:
    with pytest.raises(IntegrityError), user_must_exist():
        raise violation(code)


def test_other_errors_pass_through() -> None:
    with pytest.raises(ValueError, match="bug"), user_must_exist():
        raise ValueError("bug")
