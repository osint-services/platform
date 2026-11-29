"""Compose test entry point. Replace only the billable provider."""
from types import SimpleNamespace
from unittest.mock import Mock

from phone_search import server


def fetch(*, fields):
    assert fields == "caller_name"
    with open("/data/mock-attempts", "a", encoding="ascii") as log:
        log.write("lookup\n")
    return SimpleNamespace(valid=True, caller_name={"caller_name": "Fixture Caller"})


server.client = Mock()
server.client.lookups.v2.phone_numbers.return_value.fetch.side_effect = fetch
app = server.app
