# lightroom-cli

lightweight cli tool to interact with your lightroom library

## Authentication

Get an Adobe access token via the OAuth (PKCE) loopback flow:

```bash
uv run lightroom-cli auth login --client-id <your-adobe-app-client-id>
```

This opens your browser to the Adobe login page. After you log in, Adobe
redirects back to a local server the CLI runs on `http://localhost:8080/callback`,
the authorization code is captured automatically, exchanged for an access token,
and the token is saved to `~/.lightroom-cli/config.json`.

The client ID can also come from the `LIGHTROOM_CLIENT_ID` environment variable
or the `client_id` field in `~/.lightroom-cli/config.json`. Precedence is
`--client-id` flag > `LIGHTROOM_CLIENT_ID` env > config file.

### Options

- `--client-id TEXT` — Adobe app client ID (API key).
- `--port INTEGER` — loopback port. The default redirect is
  `http://localhost:8080/callback`; use this if you registered a different port
  on your Adobe app. The port **must** match a redirect URI registered on the app.
- `--no-browser` — print the authorization URL instead of opening a browser.

The registered redirect URI on your Adobe Developer app must exactly match the
one the CLI uses (default `http://localhost:8080/callback`).

## Development

This project uses [uv](https://docs.astral.sh/uv/).

```bash
uv sync          # install dependencies
uv run pytest -q # run the test suite
```
