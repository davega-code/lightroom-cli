# `auth login` OAuth Token Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a `lightroom-cli auth login` command that runs the Adobe IMS Authorization Code + PKCE native-app flow against a localhost loopback redirect, obtains an access token, saves it to config, and prints a summary.

**Architecture:** A Typer CLI delegates to an orchestration function (`flow`) that wires together four focused modules: `pkce` (pure PKCE generation), `ims` (authorize-URL building + token exchange, HTTP injected for testability), `loopback` (stdlib http.server that captures the `?code=` redirect), and `config` (load/save with flag>env>file precedence). Deterministic pieces are TDD'd; the live browser+loopback flow is validated by a manual end-to-end run.

**Tech Stack:** Python 3.13, uv (packaging + venv), Typer (CLI), httpx (token exchange HTTP), stdlib `http.server`/`hashlib`/`secrets`/`base64` (loopback + PKCE), pytest + respx (HTTP mocking).

## Global Constraints

- Python version floor: 3.13 (available: 3.13.14).
- Package manager: `uv` only (no pip/poetry). Run tools via `uv run`.
- Package layout: src layout under `src/lightroom_cli/`, console entry point `lightroom-cli`.
- IMS host: `ims-na1.adobelogin.com`. Authorize path: `/ims/authorize/v2`. Token path: `/ims/token/v3`.
- Default redirect URI: `http://localhost:8080/callback` (must exactly match the Adobe app registration). Port configurable.
- Default scope: `openid,AdobeID`.
- PKCE method: `S256`. `response_type=code`.
- Config path: `~/.lightroom-cli/config.json`. Token file/config written with `0600` permissions.
- Client ID resolution precedence: `--client-id` flag > `LIGHTROOM_CLIENT_ID` env > config file.
- Read-only tool: this slice performs no Lightroom data mutations.
- Commit style: Conventional Commits, lowercase type+scope, scope required. End commit messages with the Co-Authored-By trailer.

---

### Task 1: Project scaffold (uv + Typer skeleton)

**Files:**
- Create: `pyproject.toml`
- Create: `src/lightroom_cli/__init__.py`
- Create: `src/lightroom_cli/cli.py`
- Create: `tests/__init__.py`
- Create: `tests/test_cli_smoke.py`

**Interfaces:**
- Consumes: nothing (first task).
- Produces: `lightroom_cli.cli.app` — a Typer app object. Console script `lightroom-cli` → `lightroom_cli.cli:app`. A Typer sub-app `auth` mounted on `app` under the name `auth`.

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "lightroom-cli"
version = "0.1.0"
description = "Lightweight CLI tool to interact with your Lightroom library"
readme = "README.md"
requires-python = ">=3.13"
dependencies = [
    "typer>=0.12",
    "httpx>=0.27",
]

[project.scripts]
lightroom-cli = "lightroom_cli.cli:app"

[dependency-groups]
dev = [
    "pytest>=8",
    "respx>=0.21",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/lightroom_cli"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 2: Create package + CLI skeleton**

`src/lightroom_cli/__init__.py`:

```python
__version__ = "0.1.0"
```

`src/lightroom_cli/cli.py`:

```python
import typer

app = typer.Typer(help="Interact with your Adobe Lightroom library.", no_args_is_help=True)
auth_app = typer.Typer(help="Authentication commands.", no_args_is_help=True)
app.add_typer(auth_app, name="auth")
```

`tests/__init__.py`: empty file.

- [ ] **Step 3: Write the smoke test**

`tests/test_cli_smoke.py`:

```python
from typer.testing import CliRunner

from lightroom_cli.cli import app

runner = CliRunner()


def test_app_shows_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "auth" in result.output


def test_auth_shows_help():
    result = runner.invoke(app, ["auth", "--help"])
    assert result.exit_code == 0
```

- [ ] **Step 4: Sync and run tests**

Run: `uv sync && uv run pytest -q`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock src/lightroom_cli tests
git commit -m "chore(cli): scaffold uv project and typer app skeleton

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 2: PKCE generation

**Files:**
- Create: `src/lightroom_cli/auth/__init__.py`
- Create: `src/lightroom_cli/auth/pkce.py`
- Create: `tests/test_pkce.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `pkce.generate_code_verifier() -> str` — 43–128 char base64url string (no padding).
  - `pkce.code_challenge_s256(verifier: str) -> str` — base64url-encoded SHA-256 of the ASCII verifier, no padding.
  - `pkce.PkcePair` — dataclass with `verifier: str` and `challenge: str`.
  - `pkce.generate_pkce_pair() -> PkcePair`.

- [ ] **Step 1: Write the failing tests**

`tests/test_pkce.py`:

```python
import base64
import hashlib
import re

from lightroom_cli.auth import pkce


def test_verifier_charset_and_length():
    v = pkce.generate_code_verifier()
    assert 43 <= len(v) <= 128
    assert re.fullmatch(r"[A-Za-z0-9\-_]+", v)


def test_challenge_matches_manual_s256():
    verifier = "test_verifier_1234567890_abcdefghijklmnopqrstuv"
    expected = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    assert pkce.code_challenge_s256(verifier) == expected


def test_challenge_has_no_padding():
    challenge = pkce.code_challenge_s256(pkce.generate_code_verifier())
    assert "=" not in challenge


def test_pair_is_consistent():
    pair = pkce.generate_pkce_pair()
    assert pkce.code_challenge_s256(pair.verifier) == pair.challenge
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_pkce.py -q`
Expected: FAIL (ModuleNotFoundError / attribute errors).

- [ ] **Step 3: Implement pkce module**

`src/lightroom_cli/auth/__init__.py`: empty file.

`src/lightroom_cli/auth/pkce.py`:

```python
import base64
import hashlib
import secrets
from dataclasses import dataclass


def _b64url_nopad(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def generate_code_verifier() -> str:
    # 32 random bytes -> 43-char base64url string, within the 43-128 spec range.
    return _b64url_nopad(secrets.token_bytes(32))


def code_challenge_s256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return _b64url_nopad(digest)


@dataclass(frozen=True)
class PkcePair:
    verifier: str
    challenge: str


def generate_pkce_pair() -> PkcePair:
    verifier = generate_code_verifier()
    return PkcePair(verifier=verifier, challenge=code_challenge_s256(verifier))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_pkce.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add src/lightroom_cli/auth tests/test_pkce.py
git commit -m "feat(auth): add pkce code verifier and s256 challenge generation

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 3: Config load/save with precedence

**Files:**
- Create: `src/lightroom_cli/config.py`
- Create: `tests/test_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `config.AuthConfig` — dataclass: `client_id: str | None`, `redirect_uri: str`, `ims_host: str`, `scope: str`, `access_token: str | None`, `refresh_token: str | None`, `expires_at: float | None`.
  - `config.DEFAULT_REDIRECT_URI = "http://localhost:8080/callback"`, `config.DEFAULT_IMS_HOST = "ims-na1.adobelogin.com"`, `config.DEFAULT_SCOPE = "openid,AdobeID"`.
  - `config.default_config_path() -> pathlib.Path` → `~/.lightroom-cli/config.json`.
  - `config.load_config(path: Path | None = None) -> AuthConfig` — returns defaults if file missing.
  - `config.save_config(cfg: AuthConfig, path: Path | None = None) -> None` — creates dir, writes JSON, chmods file `0o600`.
  - `config.resolve_client_id(flag: str | None, env: Mapping[str, str], cfg: AuthConfig) -> str | None` — precedence flag > `LIGHTROOM_CLIENT_ID` env > `cfg.client_id`.

- [ ] **Step 1: Write the failing tests**

`tests/test_config.py`:

```python
import json
import stat
import sys

import pytest

from lightroom_cli import config


def test_load_missing_returns_defaults(tmp_path):
    cfg = config.load_config(tmp_path / "nope.json")
    assert cfg.client_id is None
    assert cfg.redirect_uri == config.DEFAULT_REDIRECT_URI
    assert cfg.ims_host == config.DEFAULT_IMS_HOST
    assert cfg.scope == config.DEFAULT_SCOPE


def test_save_then_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cfg = config.AuthConfig(
        client_id="abc123",
        redirect_uri=config.DEFAULT_REDIRECT_URI,
        ims_host=config.DEFAULT_IMS_HOST,
        scope=config.DEFAULT_SCOPE,
        access_token="tok",
        refresh_token="ref",
        expires_at=1234.5,
    )
    config.save_config(cfg, path)
    loaded = config.load_config(path)
    assert loaded == cfg
    # file is valid JSON
    json.loads(path.read_text())


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits not enforced on Windows")
def test_save_sets_600_permissions(tmp_path):
    path = tmp_path / "config.json"
    config.save_config(config.load_config(path), path)
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600


def test_resolve_client_id_precedence():
    cfg = config.AuthConfig(
        client_id="from_file", redirect_uri="r", ims_host="h", scope="s",
        access_token=None, refresh_token=None, expires_at=None,
    )
    assert config.resolve_client_id("from_flag", {"LIGHTROOM_CLIENT_ID": "from_env"}, cfg) == "from_flag"
    assert config.resolve_client_id(None, {"LIGHTROOM_CLIENT_ID": "from_env"}, cfg) == "from_env"
    assert config.resolve_client_id(None, {}, cfg) == "from_file"
    empty = config.AuthConfig(
        client_id=None, redirect_uri="r", ims_host="h", scope="s",
        access_token=None, refresh_token=None, expires_at=None,
    )
    assert config.resolve_client_id(None, {}, empty) is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_config.py -q`
Expected: FAIL (module/attribute errors).

- [ ] **Step 3: Implement config module**

`src/lightroom_cli/config.py`:

```python
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Mapping

DEFAULT_REDIRECT_URI = "http://localhost:8080/callback"
DEFAULT_IMS_HOST = "ims-na1.adobelogin.com"
DEFAULT_SCOPE = "openid,AdobeID"
ENV_CLIENT_ID = "LIGHTROOM_CLIENT_ID"


@dataclass
class AuthConfig:
    client_id: str | None
    redirect_uri: str
    ims_host: str
    scope: str
    access_token: str | None
    refresh_token: str | None
    expires_at: float | None


def _defaults() -> AuthConfig:
    return AuthConfig(
        client_id=None,
        redirect_uri=DEFAULT_REDIRECT_URI,
        ims_host=DEFAULT_IMS_HOST,
        scope=DEFAULT_SCOPE,
        access_token=None,
        refresh_token=None,
        expires_at=None,
    )


def default_config_path() -> Path:
    return Path.home() / ".lightroom-cli" / "config.json"


def load_config(path: Path | None = None) -> AuthConfig:
    path = path or default_config_path()
    if not path.exists():
        return _defaults()
    data = json.loads(path.read_text(encoding="utf-8"))
    base = asdict(_defaults())
    base.update({k: v for k, v in data.items() if k in base})
    return AuthConfig(**base)


def save_config(cfg: AuthConfig, path: Path | None = None) -> None:
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except (OSError, NotImplementedError):
        pass


def resolve_client_id(flag: str | None, env: Mapping[str, str], cfg: AuthConfig) -> str | None:
    return flag or env.get(ENV_CLIENT_ID) or cfg.client_id
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_config.py -q`
Expected: PASS (4 passed; the perms test may be skipped on Windows).

- [ ] **Step 5: Commit**

```bash
git add src/lightroom_cli/config.py tests/test_config.py
git commit -m "feat(config): add auth config load, save, and client id precedence

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 4: IMS authorize-URL building and token exchange

**Files:**
- Create: `src/lightroom_cli/auth/ims.py`
- Create: `tests/test_ims.py`

**Interfaces:**
- Consumes: nothing (accepts primitive params + an injected `httpx.Client`).
- Produces:
  - `ims.build_authorize_url(ims_host, client_id, redirect_uri, scope, code_challenge, state) -> str`.
  - `ims.TokenResult` — dataclass: `access_token: str`, `token_type: str`, `expires_in: int | None`, `refresh_token: str | None`.
  - `ims.TokenExchangeError(Exception)` — carries `status_code: int` and `body: str`.
  - `ims.exchange_code(client: httpx.Client, ims_host, client_id, redirect_uri, code, code_verifier) -> TokenResult` — POSTs to `/ims/token/v3`; raises `TokenExchangeError` on non-2xx.

- [ ] **Step 1: Write the failing tests**

`tests/test_ims.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_ims.py -q`
Expected: FAIL (module/attribute errors).

- [ ] **Step 3: Implement ims module**

`src/lightroom_cli/auth/ims.py`:

```python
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
    return TokenResult(
        access_token=payload["access_token"],
        token_type=payload.get("token_type", "bearer"),
        expires_in=payload.get("expires_in"),
        refresh_token=payload.get("refresh_token"),
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_ims.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add src/lightroom_cli/auth/ims.py tests/test_ims.py
git commit -m "feat(auth): add ims authorize url builder and token exchange

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 5: Loopback redirect server

**Files:**
- Create: `src/lightroom_cli/auth/loopback.py`
- Create: `tests/test_loopback.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `loopback.CallbackResult` — dataclass: `code: str | None`, `error: str | None`, `error_description: str | None`, `state: str | None`.
  - `loopback.LoopbackServer(host: str, port: int, callback_path: str)` — context manager. Attributes: `.port`. Methods: `wait_for_code(timeout: float) -> CallbackResult` (blocks until one callback request arrives or timeout raises `TimeoutError`). Serves a "you can close this tab" page then returns.
  - Parsing helper `loopback.parse_callback_query(query: str) -> CallbackResult` (pure, unit-tested directly).

- [ ] **Step 1: Write the failing tests**

`tests/test_loopback.py`:

```python
import threading
import time
from urllib.request import urlopen

from lightroom_cli.auth import loopback


def test_parse_callback_query_success():
    result = loopback.parse_callback_query("code=ABC&state=xyz")
    assert result.code == "ABC"
    assert result.state == "xyz"
    assert result.error is None


def test_parse_callback_query_error():
    result = loopback.parse_callback_query(
        "error=access_denied&error_description=User+said+no"
    )
    assert result.code is None
    assert result.error == "access_denied"
    assert result.error_description == "User said no"


def test_server_captures_code_end_to_end():
    with loopback.LoopbackServer("localhost", 0, "/callback") as server:
        result_box = {}

        def run():
            result_box["result"] = server.wait_for_code(timeout=5)

        t = threading.Thread(target=run)
        t.start()
        time.sleep(0.1)
        with urlopen(f"http://localhost:{server.port}/callback?code=HELLO&state=s1") as resp:
            body = resp.read().decode()
        t.join(timeout=5)

    assert "close" in body.lower()
    assert result_box["result"].code == "HELLO"
    assert result_box["result"].state == "s1"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_loopback.py -q`
Expected: FAIL (module/attribute errors).

- [ ] **Step 3: Implement loopback module**

`src/lightroom_cli/auth/loopback.py`:

```python
from __future__ import annotations

import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

_SUCCESS_PAGE = (
    b"<html><body><h2>Login complete.</h2>"
    b"<p>You can close this tab and return to the terminal.</p></body></html>"
)


@dataclass
class CallbackResult:
    code: str | None
    error: str | None
    error_description: str | None
    state: str | None


def parse_callback_query(query: str) -> CallbackResult:
    q = parse_qs(query)
    first = lambda key: q[key][0] if key in q else None
    return CallbackResult(
        code=first("code"),
        error=first("error"),
        error_description=first("error_description"),
        state=first("state"),
    )


class LoopbackServer:
    def __init__(self, host: str, port: int, callback_path: str) -> None:
        self._host = host
        self._callback_path = callback_path
        self._result: CallbackResult | None = None
        self._event = threading.Event()
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                parsed = urlparse(self.path)
                if parsed.path != server._callback_path:
                    self.send_response(404)
                    self.end_headers()
                    return
                server._result = parse_callback_query(parsed.query)
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(_SUCCESS_PAGE)
                server._event.set()

            def log_message(self, *args) -> None:  # silence stderr logging
                pass

        self._httpd = HTTPServer((host, port), Handler)

    @property
    def port(self) -> int:
        return self._httpd.server_address[1]

    def wait_for_code(self, timeout: float) -> CallbackResult:
        thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        thread.start()
        got = self._event.wait(timeout)
        self._httpd.shutdown()
        thread.join(timeout=5)
        if not got or self._result is None:
            raise TimeoutError("Timed out waiting for the OAuth redirect.")
        return self._result

    def __enter__(self) -> "LoopbackServer":
        return self

    def __exit__(self, *exc) -> None:
        self._httpd.server_close()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_loopback.py -q`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add src/lightroom_cli/auth/loopback.py tests/test_loopback.py
git commit -m "feat(auth): add loopback server to capture oauth redirect code

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 6: Flow orchestration + `auth login` command

**Files:**
- Create: `src/lightroom_cli/auth/flow.py`
- Modify: `src/lightroom_cli/cli.py`
- Create: `tests/test_flow.py`

**Interfaces:**
- Consumes: `pkce.generate_pkce_pair`, `ims.build_authorize_url`, `ims.exchange_code`, `ims.TokenResult`, `loopback.LoopbackServer`, `config.AuthConfig`/`save_config`/`resolve_client_id`.
- Produces:
  - `flow.LoginError(Exception)`.
  - `flow.run_login(cfg, client_id, *, open_browser, http_client, server_factory, now, timeout=300.0) -> config.AuthConfig` — runs the full flow and returns the updated config (with tokens set). `open_browser: Callable[[str], None]`, `http_client: httpx.Client`, `server_factory: Callable[[str, int, str], loopback.LoopbackServer]`, `now: Callable[[], float]`. Dependencies injected so the orchestration is unit-testable without a real browser/network.
  - CLI: `lightroom-cli auth login [--client-id TEXT] [--port INT] [--no-browser]`.

- [ ] **Step 1: Write the failing tests**

`tests/test_flow.py`:

```python
import httpx
import pytest
import respx

from lightroom_cli import config
from lightroom_cli.auth import flow, loopback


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_flow.py -q`
Expected: FAIL (module/attribute errors).

- [ ] **Step 3: Implement flow orchestration**

`src/lightroom_cli/auth/flow.py`:

```python
from __future__ import annotations

import secrets
from typing import Callable
from urllib.parse import urlparse

import httpx

from lightroom_cli import config
from lightroom_cli.auth import ims, loopback, pkce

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

    with server_factory(host, port, callback_path) as server:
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
```

- [ ] **Step 4: Run flow tests to verify they pass**

Run: `uv run pytest tests/test_flow.py -q`
Expected: PASS (4 passed).

- [ ] **Step 5: Wire the `auth login` CLI command**

Replace `src/lightroom_cli/cli.py` with:

```python
import time
import webbrowser
from urllib.parse import urlparse

import httpx
import typer

from lightroom_cli import config
from lightroom_cli.auth import flow, loopback

app = typer.Typer(help="Interact with your Adobe Lightroom library.", no_args_is_help=True)
auth_app = typer.Typer(help="Authentication commands.", no_args_is_help=True)
app.add_typer(auth_app, name="auth")


@auth_app.command("login")
def login(
    client_id: str = typer.Option(None, "--client-id", help="Adobe app client ID (API key)."),
    port: int = typer.Option(None, "--port", help="Loopback port; must match the registered redirect."),
    no_browser: bool = typer.Option(False, "--no-browser", help="Print the auth URL instead of opening a browser."),
) -> None:
    """Run the Adobe IMS OAuth (PKCE) flow and save an access token."""
    cfg = config.load_config()
    resolved_client_id = config.resolve_client_id(client_id, __import__("os").environ, cfg)

    if port is not None:
        parsed = urlparse(cfg.redirect_uri)
        cfg.redirect_uri = f"{parsed.scheme}://{parsed.hostname}:{port}{parsed.path}"

    def open_browser(url: str) -> None:
        if no_browser:
            typer.echo(f"Open this URL in your browser:\n{url}")
        else:
            typer.echo("Opening your browser to log in with Adobe...")
            webbrowser.open(url)

    def server_factory(host: str, p: int, path: str) -> loopback.LoopbackServer:
        return loopback.LoopbackServer(host, p, path)

    try:
        with httpx.Client(timeout=30.0) as client:
            updated = flow.run_login(
                cfg,
                resolved_client_id,
                open_browser=open_browser,
                http_client=client,
                server_factory=server_factory,
                now=time.time,
            )
    except flow.LoginError as exc:
        typer.secho(f"Login failed: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    config.save_config(updated)
    typer.secho("Login successful. Access token saved.", fg=typer.colors.GREEN)
    expiry = "unknown" if updated.expires_at is None else time.ctime(updated.expires_at)
    typer.echo(f"Token expires at: {expiry}")
    typer.echo(f"Config: {config.default_config_path()}")
```

- [ ] **Step 6: Run the full test suite**

Run: `uv run pytest -q`
Expected: PASS (all tests from Tasks 1–6 green).

- [ ] **Step 7: Commit**

```bash
git add src/lightroom_cli/auth/flow.py src/lightroom_cli/cli.py tests/test_flow.py
git commit -m "feat(auth): add login flow orchestration and auth login command

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

### Task 7: Manual end-to-end verification + README

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes: the full CLI from Task 6.
- Produces: documentation only.

- [ ] **Step 1: Manual end-to-end run against the real Adobe app**

Confirm `http://localhost:8080/callback` is registered on the Adobe Developer app. Then run:

```bash
uv run lightroom-cli auth login --client-id e1b15be173b34ec3a48ef0a52296c5b2
```

Expected: browser opens to Adobe login → after login, the callback tab shows "Login complete." → terminal prints "Login successful. Access token saved." → `~/.lightroom-cli/config.json` contains a non-empty `access_token`.

Note the outcome (success, or the exact error) before continuing.

- [ ] **Step 2: Document the command in the README**

Append to `README.md`:

```markdown

## Authentication

Get an Adobe access token via the OAuth (PKCE) loopback flow:

```bash
uv run lightroom-cli auth login --client-id <your-adobe-app-client-id>
```

The client ID can also come from the `LIGHTROOM_CLIENT_ID` environment variable
or the `client_id` field in `~/.lightroom-cli/config.json` (precedence:
flag > env > config file).

The registered redirect URI must be `http://localhost:8080/callback`. Use
`--port` if you registered a different port. The obtained token is saved to
`~/.lightroom-cli/config.json`.
```

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs(auth): document auth login command usage

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review

**Spec coverage** (against the design doc):
- Flow steps 1–8 → Tasks 2 (PKCE), 5 (loopback), 4 (authorize URL + exchange), 6 (orchestration + save + summary). ✓
- Auto local server → Task 5. ✓
- Save to config + print → Task 6 (`save_config` + summary echo). ✓
- Scopes `openid,AdobeID` → `config.DEFAULT_SCOPE` (Task 3), used in Task 6. ✓
- Redirect `http://localhost:8080/callback`, `--port` configurable → `config.DEFAULT_REDIRECT_URI` (Task 3), `--port` handling (Task 6). ✓
- Client ID precedence flag > env > file → `resolve_client_id` (Task 3), used in Task 6. ✓
- Config `0600` perms → Task 3. ✓
- Error handling (port busy surfaces as an OSError from LoopbackServer construction; `?error=` → LoginError in Task 6; token non-200 → TokenExchangeError→LoginError; timeout → LoginError) → Tasks 4, 5, 6. ✓
- Testing (pkce, config, ims + flow) → Tasks 2, 3, 4, 6. Live flow → Task 7 manual. ✓
- Out of scope (refresh flow, catalog commands, LR scopes) → not included. ✓

**Placeholder scan:** No TBD/TODO; every code step contains full code; no "similar to Task N" references. ✓

**Type consistency:** `AuthConfig` fields identical across Tasks 3/6. `CallbackResult` fields (`code`/`error`/`error_description`/`state`) consistent across Tasks 5/6. `TokenResult`/`TokenExchangeError` consistent across Tasks 4/6. `run_login` signature in the test (Task 6 Step 1) matches the implementation (Step 3), including `state_override`. ✓

**One consistency note applied:** `flow.run_login` includes a `state_override` keyword (used by tests for determinism, since `Math.random`/time-based state can't be asserted otherwise). It defaults to `None` → real random state in production. This is intentional and documented in the interface.
