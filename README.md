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

## Albums

Once you're logged in, browse and download your Lightroom albums.

> **Upgrading?** The album commands need the Lightroom API scopes
> (`lr_partner_apis`, `lr_partner_rendition_apis`). If you authenticated before
> these commands existed, run `lightroom-cli auth login` again to re-authorize —
> otherwise the API returns `403 Access is forbidden`.

### List albums

```bash
uv run lightroom-cli albums list
```

Prints each album's name, subtype, and ID. Use the ID with the download command.

### Download an album

```bash
uv run lightroom-cli albums download <album-id>
```

Downloads a JPEG rendition of every photo in the album into a local directory.

Options:

- `--dest, -d PATH` — destination directory (default `downloads`).
- `--rendition, -r TEXT` — rendition size: `thumbnail2x`, `640`, `1280`, `2048`
  (default), `2560`, or `fullsize`.
- `--overwrite, -f` — re-download files that already exist. By default, files
  that are already present are skipped, so re-running the command only fetches
  what's missing.

Renditions are saved as `<original-name>.jpg`. Downloads are written atomically
(via a temporary `.part` file), so an interrupted run never leaves a corrupt
image behind, and a failure on one photo is reported without aborting the rest.

## Development

This project uses [uv](https://docs.astral.sh/uv/).

```bash
uv sync          # install dependencies
uv run pytest -q # run the test suite
```
