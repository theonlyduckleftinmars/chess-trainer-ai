import httpx2
import pytest

from stack_tests.api import ApiProcess

pytestmark = pytest.mark.usefixtures("clean_limits")
ROW_CANARY = "canary-5d1e8"
DRIVER_FILES = ("legacy.py", "default.py", "base.py", "session.py", "core.py")


def problem_line(api: ApiProcess, request_id: str) -> str:
    [line] = [
        line
        for line in api.output().splitlines()
        if " app.problems " in line and f"request_id={request_id} " in line
    ]
    return line


def failing_call(api: ApiProcess, method: str, path: str, token: str) -> str:
    response = httpx2.request(
        method,
        f"{api.url}{path}",
        params={"value": ROW_CANARY},
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    assert response.status_code == 500
    return problem_line(api, response.json()["error"]["request_id"])


@pytest.mark.parametrize(
    ("method", "path", "error", "sqlstate"),
    [
        ("POST", "/test/db-error/unique", "IntegrityError", "23505"),
        ("GET", "/test/db-error/input", "ProgrammingError", "22P02"),
        ("GET", "/test/db-error/timeout", "ProgrammingError", "57014"),
    ],
)
def test_a_database_error_logs_its_sqlstate_and_our_code_but_no_data(
    api: ApiProcess,
    access_token: str,
    method: str,
    path: str,
    error: str,
    sqlstate: str,
) -> None:
    line = failing_call(api, method, path, access_token)

    assert f"unhandled {error} sqlstate={sqlstate} at " in line
    assert ROW_CANARY not in api.output()
    for name in DRIVER_FILES:
        assert name not in line


def test_a_unique_violation_names_the_place_in_our_code_that_ran_the_commit(
    api: ApiProcess, access_token: str
) -> None:
    line = failing_call(api, "POST", "/test/db-error/unique", access_token)

    assert line.endswith(":transaction")
    assert " > deps.py:" in line
