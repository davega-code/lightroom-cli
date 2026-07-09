from __future__ import annotations

import secrets
from typing import Callable
from urllib.parse import urlparse

import httpx

import config
from auth import ims, loopback, pkce

ServerFactory = Callable[[str, int, str], loopback.LoopbackServer]


class LoginError(Exception):
    pass


def run_login(
    cfg: config.AuthConfig,
    client_id: str | None,
    *,
    open_browser: Callable[[str], None],
    http_client: httpx.Client,
    server_factory: ServerFactory,
    now: Callable[[], float],
    timeout: float = 300.0,
    state_override: str | None = None,
) -> config.AuthConfig:
    if not client_id:
        raise LoginError(
            "No client ID. Pass --client-id, set LIGHTROOM_CLIENT_ID, "
            "or add client_id to ~/.lightroom-cli/config.json."
        )

    parsed = urlparse(cfg.redirect_uri)
    host = parsed.hostname or "localhost"
    port = parsed.port or 8080
    callback_path = parsed.path or "/callback"

    pair = pkce.generate_pkce_pair()
    state = state_override or secrets.token_urlsafe(16)
    authorize_url = ims.build_authorize_url(
        ims_host=cfg.ims_host,
        client_id=client_id,
        redirect_uri=cfg.redirect_uri,
        scope=cfg.scope,
        code_challenge=pair.challenge,
        state=state,
    )

    try:
        server = server_factory(host, port, callback_path)
    except OSError as exc:
        raise LoginError(
            f"Could not start the local callback server on {host}:{port} ({exc}). "
            f"The port may be in use — free it or pass --port (it must match a "
            f"redirect URI registered on your Adobe app)."
        ) from exc
    with server:
        open_browser(authorize_url)
        try:
            callback = server.wait_for_code(timeout)
        except TimeoutError as exc:
            raise LoginError(str(exc)) from exc

    if callback.error:
        raise LoginError(
            f"Authorization failed: {callback.error} "
            f"({callback.error_description or 'no description'})"
        )
    if callback.state != state:
        raise LoginError("State mismatch — possible CSRF; aborting.")
    if not callback.code:
        raise LoginError("No authorization code returned.")

    try:
        token = ims.exchange_code(
            http_client,
            cfg.ims_host,
            client_id,
            cfg.redirect_uri,
            callback.code,
            pair.verifier,
        )
    except ims.TokenExchangeError as exc:
        raise LoginError(str(exc)) from exc

    expires_at = now() + token.expires_in if token.expires_in else None
    return config.AuthConfig(
        client_id=client_id,
        redirect_uri=cfg.redirect_uri,
        ims_host=cfg.ims_host,
        scope=cfg.scope,
        access_token=token.access_token,
        refresh_token=token.refresh_token,
        expires_at=expires_at,
    )
