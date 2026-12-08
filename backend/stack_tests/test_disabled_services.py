import pytest

from stack_tests.stack import Stack

DISABLED_SERVICE_PATHS = [
    "/realtime/v1/",
    "/realtime/v1/api/ping",
    "/storage/v1/bucket",
    "/storage/v1/",
    "/functions/v1/",
    "/functions/v1/anything",
]


@pytest.mark.parametrize("path", DISABLED_SERVICE_PATHS)
def test_realtime_storage_and_edge_functions_answer_503(
    stack: Stack, path: str
) -> None:
    reply = stack.request("GET", path)

    assert reply.status == 503, f"GET {path} answered {reply.status}: {reply.body}"
