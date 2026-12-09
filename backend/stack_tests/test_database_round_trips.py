from collections.abc import Iterator

import pytest
from sqlalchemy.engine import make_url

from stack_tests.api import LOCALHOST, ApiProcess
from stack_tests.conftest import api_env
from stack_tests.people import Person, call
from stack_tests.stack import Stack
from stack_tests.wire import Traffic, WireProxy

pytestmark = pytest.mark.usefixtures("clean_limits")


@pytest.fixture(scope="module")
def counted(
    stack: Stack, database_url: str, redis_url: str
) -> Iterator[tuple[ApiProcess, WireProxy]]:
    url = make_url(database_url)
    with WireProxy(url.host or LOCALHOST, url.port or 5432) as proxy:
        through = url.set(host=LOCALHOST, port=proxy.port)
        env = api_env(stack, through.render_as_string(hide_password=False), redis_url)
        with ApiProcess(env) as api:
            yield api, proxy


def get_goals(api: ApiProcess, proxy: WireProxy, person: Person) -> Traffic:
    before = proxy.traffic()
    response = call(api, "GET", "/goals", person.token)
    assert response.status_code == 200
    return proxy.traffic().since(before)


def kinds(traffic: Traffic) -> list[str]:
    return [statement.split(None, 1)[0].lower() for statement in traffic.statements]


def test_a_warm_read_costs_12_round_trips(
    counted: tuple[ApiProcess, WireProxy], person_a: Person
) -> None:
    api, proxy = counted
    get_goals(api, proxy, person_a)

    traffic = get_goals(api, proxy, person_a)

    assert traffic.connections == 0
    assert kinds(traffic) == ["begin", ";", "set", "select", "select", "commit"]
    assert traffic.round_trips == 12


def test_a_read_after_the_connection_was_dropped_while_idle_opens_one_connection(
    counted: tuple[ApiProcess, WireProxy], person_a: Person
) -> None:
    api, proxy = counted
    get_goals(api, proxy, person_a)
    proxy.drop_connections()

    traffic = get_goals(api, proxy, person_a)

    assert traffic.connections == 1
    assert traffic.round_trips == 14
