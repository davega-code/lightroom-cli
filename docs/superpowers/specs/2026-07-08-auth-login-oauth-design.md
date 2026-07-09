# Design: `auth login` — OAuth Token Acquisition

**Date**: 2026-07-08
**Repo**: `lightroom-cli`
**Status**: Approved
**Related**: `../../../specs/lightroom-cli/spec.md` (overall roadmap; OAuth was listed there as a Future Consideration and is being pulled forward as the first implemented slice)

## Goal

Provide a single command — `lightroom-cli auth login` — that runs the Adobe IMS
**Authorization Code + PKCE** native-app flow against a **localhost loopback** redirect,
obtains an access token, saves it to a local config file, and prints a success summary.

This is the authentication foundation that later catalog/download commands build on. It
replaces the "manual token paste" approach originally planned for v1 in `spec.md`.

## Flow

1. Generate a PKCE `code_verifier` and S256 `code_challenge`.
2. Start a temporary local HTTP server on `http://localhost:8080/callback`.
3. Build the Adobe authorize URL and open it in the user's browser.
4. User logs in with Adobe; Adobe redirects to the loopback URL with `?code=...`.
5. The local server captures the `code` (or `error`) from the redirect query string.
6. Exchange the `code` + `code_verifier` for a token at `/ims/token/v3`.
7. Save the token (and refresh token / expiry if returned) to config.
8. Print a success summary. Serve a simple "you can close this tab" page to the browser.

## Decisions

- **Language/runtime**: Python, `uv`-managed, `typer` for the CLI.
- **Callback**: Automatic local server (no copy-paste).
- **Token handling**: Persist to `~/.lightroom-cli/config.json` **and** print a summary.
- **Scopes**: `openid,AdobeID` (matches the reference PowerShell script). Lightroom-specific
  scopes are deferred until catalog commands are built.
- **Redirect URI**: `http://localhost:8080/callback` — must exactly match what is registered
  on the Adobe Developer app. Port is configurable via `--port` / config, but the default
  matches the registered value.
- **IMS host**: `ims-na1.adobelogin.com`.
- **Spec handling**: This focused design doc scopes the slice; the larger `spec.md` remains the
  overall roadmap.

## Project Structure

```
lightroom-cli/
  pyproject.toml            # uv-managed, entry point: lightroom-cli
  src/lightroom_cli/
    __init__.py
    cli.py                  # Typer app; `auth login` command wiring
    config.py               # load/save ~/.lightroom-cli/config.json; flag/env/file precedence
    auth/
      __init__.py
      pkce.py               # generate verifier + S256 challenge (pure, unit-testable)
      loopback.py           # temporary http.server, captures ?code= / ?error=
      ims.py                # build authorize URL + exchange code for token (Adobe IMS calls)
      flow.py               # orchestrates: pkce -> loopback -> browser -> ims -> config
  tests/
    test_pkce.py
    test_config.py
    test_ims.py             # URL building + token parsing with mocked HTTP
```

**Module boundaries**

- `pkce` — pure functions: generate a `code_verifier` and its S256 `code_challenge`. Deterministic given input; no I/O.
- `config` — load/save config JSON; resolve values with flag > env > file precedence; write token file with `0600` permissions.
- `ims` — build the authorize URL from parameters; exchange an authorization code for a token; parse token and error responses. HTTP is injected/mockable.
- `loopback` — run a temporary `http.server` bound to the configured port, block until it captures a `?code=` or `?error=`, then shut down. Uses stdlib only.
- `flow` — orchestration only: wire the above together in sequence.

**Dependencies**: `typer` (CLI), `httpx` or `requests` (token exchange). Loopback server uses
stdlib `http.server` (no extra dependency).

## Config & Precedence (FR-014)

`~/.lightroom-cli/config.json` holds:

- `client_id`
- `redirect_uri` (default `http://localhost:8080/callback`)
- `ims_host` (`ims-na1.adobelogin.com`)
- `scope` (`openid,AdobeID`)
- After login: `access_token`, `refresh_token` (if returned), `expires_at`

**Client ID resolution order**: `--client-id` flag → `LIGHTROOM_CLIENT_ID` env → config file.
If none is found on first run, the command errors with a clear message explaining how to
provide it. The token file is written with `0600` permissions.

## Error Handling

- **Port 8080 in use** → clear error: port busy, free it or pass `--port` (must still match a
  registered redirect).
- **Adobe returns `?error=`** on the redirect → capture and display the error and description.
- **Token exchange non-200** → print HTTP status and Adobe error body; no token saved.
- **User closes browser / timeout** → the server waits with a timeout (default 300s), then
  errors cleanly.
- **Browser callback page** → shows a simple "You can close this tab" HTML page.

## Testing

TDD for the deterministic and parseable pieces:

- `test_pkce` — the S256 challenge is the correct base64url-encoded SHA-256 of the verifier;
  verifier meets length/charset requirements.
- `test_config` — flag/env/file precedence; save/load roundtrip; token file has `0600` perms.
- `test_ims` — the authorize URL contains the correct parameters (`client_id`, `scope`,
  `response_type=code`, `redirect_uri`, `code_challenge`, `code_challenge_method=S256`); token
  responses are parsed; error bodies are surfaced. HTTP is mocked.

The live loopback + browser flow is validated by a **manual end-to-end run** against the real
Adobe app — a real interactive login cannot be unit-tested.

## Out of Scope (this slice)

- Token refresh command (refresh token is stored but refresh flow is not yet built).
- Any Lightroom catalog/asset/album/download commands.
- Lightroom-specific scopes.
