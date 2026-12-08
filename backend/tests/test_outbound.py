import io
import urllib.request
from http.client import HTTPMessage

from app import outbound


def test_a_redirect_is_never_followed() -> None:
    request = urllib.request.Request("https://api.example.com/a")

    result = outbound.NoRedirect().redirect_request(
        request, io.BytesIO(), 301, "Moved", HTTPMessage(), "https://evil.example/"
    )

    assert result is None
