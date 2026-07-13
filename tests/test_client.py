import httpx
import pytest
import respx

from catalog.client import AuthExpiredError, LightroomClient, LightroomError


def _client(http):
    return LightroomClient(http=http, api_key="KEY", access_token="TOKEN")


@respx.mock
def test_get_json_strips_prefix_and_sends_auth_headers():
    route = respx.get("https://lr.adobe.io/v2/catalog").mock(
        return_value=httpx.Response(200, text='while (1) {}\n{"id": "cat-1"}')
    )
    with httpx.Client() as http:
        data = _client(http).get_json("/v2/catalog")
    assert data == {"id": "cat-1"}
    sent = route.calls.last.request
    assert sent.headers["x-api-key"] == "KEY"
    assert sent.headers["authorization"] == "Bearer TOKEN"


@respx.mock
def test_get_json_without_prefix():
    respx.get("https://lr.adobe.io/v2/catalog").mock(
        return_value=httpx.Response(200, text='{"id": "cat-2"}')
    )
    with httpx.Client() as http:
        assert _client(http).get_json("/v2/catalog")["id"] == "cat-2"


@respx.mock
def test_get_json_accepts_absolute_url():
    respx.get("https://lr.adobe.io/v2/catalogs/c/albums?name_after=x").mock(
        return_value=httpx.Response(200, text='while (1) {}{"resources": []}')
    )
    with httpx.Client() as http:
        data = _client(http).get_json(
            "https://lr.adobe.io/v2/catalogs/c/albums?name_after=x"
        )
    assert data == {"resources": []}


@respx.mock
def test_get_bytes_returns_raw_content():
    respx.get("https://lr.adobe.io/v2/catalogs/c/assets/a/renditions/2048").mock(
        return_value=httpx.Response(200, content=b"\xff\xd8jpeg")
    )
    with httpx.Client() as http:
        data = _client(http).get_bytes("/v2/catalogs/c/assets/a/renditions/2048")
    assert data == b"\xff\xd8jpeg"


@respx.mock
def test_401_raises_auth_expired():
    respx.get("https://lr.adobe.io/v2/catalog").mock(
        return_value=httpx.Response(401, text="nope")
    )
    with httpx.Client() as http:
        with pytest.raises(AuthExpiredError):
            _client(http).get_json("/v2/catalog")


@respx.mock
def test_non_success_raises_lightroom_error():
    respx.get("https://lr.adobe.io/v2/catalog").mock(
        return_value=httpx.Response(500, text="boom")
    )
    with httpx.Client() as http:
        with pytest.raises(LightroomError) as exc:
            _client(http).get_json("/v2/catalog")
    assert "500" in str(exc.value)


@respx.mock
def test_403_hints_at_reauthorizing():
    respx.get("https://lr.adobe.io/v2/catalog").mock(
        return_value=httpx.Response(
            403, text='while (1) {}{"code":4300,"description":"Access is forbidden"}'
        )
    )
    with httpx.Client() as http:
        with pytest.raises(LightroomError) as exc:
            _client(http).get_json("/v2/catalog")
    message = str(exc.value)
    assert "403" in message
    assert "auth login" in message
