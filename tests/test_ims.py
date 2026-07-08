from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx

from lightroom_cli.auth import ims


def test_build_authorize_url_has_required_params():
    url = ims.build_authorize_url(
        ims_host="ims-na1.adobelogin.com",
        client_id="cid",
        redirect_uri="http://localhost:8080/callback",
        scope="openid,AdobeID",
        code_challenge="challenge123",
        state="xyz",
    )
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert parsed.netloc == "ims-na1.adobelogin.com"
    assert parsed.path == "/ims/authorize/v2"
    q = parse_qs(parsed.query)
    assert q["client_id"] == ["cid"]
    assert q["scope"] == ["openid,AdobeID"]
    assert q["response_type"] == ["code"]
    assert q["redirect_uri"] == ["http://localhost:8080/callback"]
    assert q["code_challenge"] == ["challenge123"]
    assert q["code_challenge_method"] == ["S256"]
    assert q["state"] == ["xyz"]


@respx.mock
def test_exchange_code_success():
    route = respx.post("https://ims-na1.adobelogin.com/ims/token/v3").mock(
        return_value=httpx.Response(
            200,
            json={
                "access_token": "AT",
                "token_type": "bearer",
                "expires_in": 86399,
                "refresh_token": "RT",
            },
        )
    )
    with httpx.Client() as client:
        result = ims.exchange_code(
            client, "ims-na1.adobelogin.com", "cid",
            "http://localhost:8080/callback", "the_code", "the_verifier",
        )
    assert route.called
    sent = route.calls.last.request
    body = dict(parse_qs(sent.content.decode()))
    assert body["grant_type"] == ["authorization_code"]
    assert body["client_id"] == ["cid"]
    assert body["code"] == ["the_code"]
    assert body["code_verifier"] == ["the_verifier"]
    assert body["redirect_uri"] == ["http://localhost:8080/callback"]
    assert result.access_token == "AT"
    assert result.refresh_token == "RT"
    assert result.expires_in == 86399


@respx.mock
def test_exchange_code_error_raises():
    respx.post("https://ims-na1.adobelogin.com/ims/token/v3").mock(
        return_value=httpx.Response(400, text='{"error":"invalid_grant"}')
    )
    with httpx.Client() as client:
        with pytest.raises(ims.TokenExchangeError) as exc:
            ims.exchange_code(
                client, "ims-na1.adobelogin.com", "cid",
                "http://localhost:8080/callback", "bad", "verifier",
            )
    assert exc.value.status_code == 400
    assert "invalid_grant" in exc.value.body


@respx.mock
def test_exchange_code_missing_access_token_raises():
    respx.post("https://ims-na1.adobelogin.com/ims/token/v3").mock(
        return_value=httpx.Response(200, json={"token_type": "bearer"})
    )
    with httpx.Client() as client:
        with pytest.raises(ims.TokenExchangeError) as exc:
            ims.exchange_code(
                client, "ims-na1.adobelogin.com", "cid",
                "http://localhost:8080/callback", "code", "verifier",
            )
    assert exc.value.status_code == 200
