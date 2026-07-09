from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode

import httpx


@dataclass
class TokenResult:
    access_token: str
    token_type: str
    expires_in: int | None
    refresh_token: str | None


class TokenExchangeError(Exception):
    def __init__(self, status_code: int, body: str) -> None:
        super().__init__(f"Token exchange failed ({status_code}): {body}")
        self.status_code = status_code
        self.body = body


def build_authorize_url(
    ims_host: str,
    client_id: str,
    redirect_uri: str,
    scope: str,
    code_challenge: str,
    state: str,
) -> str:
    query = urlencode(
        {
            "client_id": client_id,
            "scope": scope,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
    )
    return f"https://{ims_host}/ims/authorize/v2?{query}"


def exchange_code(
    client: httpx.Client,
    ims_host: str,
    client_id: str,
    redirect_uri: str,
    code: str,
    code_verifier: str,
) -> TokenResult:
    response = client.post(
        f"https://{ims_host}/ims/token/v3",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code": code,
            "code_verifier": code_verifier,
        },
    )
    if not response.is_success:
        raise TokenExchangeError(response.status_code, response.text)
    payload = response.json()
    if "access_token" not in payload:
        raise TokenExchangeError(response.status_code, response.text)
    return TokenResult(
        access_token=payload["access_token"],
        token_type=payload.get("token_type", "bearer"),
        expires_in=payload.get("expires_in"),
        refresh_token=payload.get("refresh_token"),
    )
