import httpx
import pytest
import respx

import config
from auth import flow, loopback


def _cfg(client_id="cid"):
    return config.AuthConfig(
        client_id=client_id,
        redirect_uri="http://localhost:8080/callback",
        ims_host="ims-na1.adobelogin.com",
        scope="openid,AdobeID",
        access_token=None,
        refresh_token=None,
        expires_at=None,
    )


class FakeServer:
    def __init__(self, result):
        self._result = result
        self.port = 8080

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def wait_for_code(self, timeout):
        return self._result


@respx.mock
def test_run_login_success_sets_tokens():
    respx.post("https://ims-na1.adobelogin.com/ims/token/v3").mock(
        return_value=httpx.Response(
            200, json={"access_token": "AT", "token_type": "bearer", "expires_in": 100, "refresh_token": "RT"}
        )
    )
    opened = {}
    result = loopback.CallbackResult(code="CODE", error=None, error_description=None, state="st")

    def server_factory(host, port, path):
        # echo back the state that build_authorize_url will have generated
        return FakeServer(result)

    with httpx.Client() as client:
        updated = flow.run_login(
            _cfg(),
            client_id="cid",
            open_browser=lambda url: opened.setdefault("url", url),
            http_client=client,
            server_factory=server_factory,
            now=lambda: 1000.0,
            state_override="st",
        )
    assert updated.access_token == "AT"
    assert updated.refresh_token == "RT"
    assert updated.expires_at == 1100.0
    assert "ims-na1.adobelogin.com/ims/authorize/v2" in opened["url"]


def test_run_login_missing_client_id_raises():
    with httpx.Client() as client:
        with pytest.raises(flow.LoginError):
            flow.run_login(
                _cfg(client_id=None),
                client_id=None,
                open_browser=lambda url: None,
                http_client=client,
                server_factory=lambda h, p, path: FakeServer(None),
                now=lambda: 0.0,
            )


def test_run_login_oauth_error_raises():
    err = loopback.CallbackResult(code=None, error="access_denied", error_description="no", state="st")
    with httpx.Client() as client:
        with pytest.raises(flow.LoginError):
            flow.run_login(
                _cfg(),
                client_id="cid",
                open_browser=lambda url: None,
                http_client=client,
                server_factory=lambda h, p, path: FakeServer(err),
                now=lambda: 0.0,
                state_override="st",
            )


def test_run_login_state_mismatch_raises():
    bad = loopback.CallbackResult(code="CODE", error=None, error_description=None, state="WRONG")
    with httpx.Client() as client:
        with pytest.raises(flow.LoginError):
            flow.run_login(
                _cfg(),
                client_id="cid",
                open_browser=lambda url: None,
                http_client=client,
                server_factory=lambda h, p, path: FakeServer(bad),
                now=lambda: 0.0,
                state_override="st",
            )


@respx.mock
def test_run_login_token_exchange_error_raises():
    respx.post("https://ims-na1.adobelogin.com/ims/token/v3").mock(
        return_value=httpx.Response(400, json={"error": "invalid_grant"})
    )
    result = loopback.CallbackResult(code="CODE", error=None, error_description=None, state="st")
    with httpx.Client() as client:
        with pytest.raises(flow.LoginError):
            flow.run_login(
                _cfg(),
                client_id="cid",
                open_browser=lambda url: None,
                http_client=client,
                server_factory=lambda h, p, path: FakeServer(result),
                now=lambda: 0.0,
                state_override="st",
            )


def test_run_login_port_in_use_raises():
    def boom(host, port, path):
        raise OSError("address in use")
    with httpx.Client() as client:
        with pytest.raises(flow.LoginError):
            flow.run_login(
                _cfg(),
                client_id="cid",
                open_browser=lambda url: None,
                http_client=client,
                server_factory=boom,
                now=lambda: 0.0,
                state_override="st",
            )
