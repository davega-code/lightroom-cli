import os
import sys
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

import httpx
import typer

import config
from auth import flow, loopback, tls
from catalog import albums as albums_mod
from catalog import download as download_mod
from catalog.client import LightroomClient, LightroomError


def _ensure_utf8_output() -> None:
    """Render Unicode (e.g. accented album names) correctly on consoles whose
    default text encoding isn't UTF-8 — notably cp1252 on Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass


_ensure_utf8_output()

app = typer.Typer(help="Interact with your Adobe Lightroom library.", no_args_is_help=True)
auth_app = typer.Typer(help="Authentication commands.", no_args_is_help=True)
albums_app = typer.Typer(help="Browse and download albums.", no_args_is_help=True)
app.add_typer(auth_app, name="auth")
app.add_typer(albums_app, name="albums")


@auth_app.command("login")
def login(
    client_id: str = typer.Option(None, "--client-id", help="Adobe app client ID (API key)."),
    port: int = typer.Option(None, "--port", help="Loopback port; must match the registered redirect."),
    no_browser: bool = typer.Option(False, "--no-browser", help="Print the auth URL instead of opening a browser."),
) -> None:
    """Run the Adobe IMS OAuth (PKCE) flow and save an access token."""
    cfg = config.load_config()
    resolved_client_id = config.resolve_client_id(client_id, os.environ, cfg)

    # Scope is dictated by the APIs the CLI calls, not a user preference. Always
    # request the current required scopes so re-login migrates an older token
    # that was granted a narrower scope.
    cfg.scope = config.DEFAULT_SCOPE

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
        if urlparse(cfg.redirect_uri).scheme == "https":
            certfile, keyfile = tls.ensure_localhost_cert(config.default_config_path().parent)
            return loopback.LoopbackServer(host, p, path, certfile=certfile, keyfile=keyfile)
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


def _require_auth(cfg: config.AuthConfig) -> tuple[str, str]:
    """Return (api_key, access_token) or exit with an actionable message."""
    api_key = config.resolve_client_id(None, os.environ, cfg)
    if not cfg.access_token:
        typer.secho(
            "Not authenticated. Run 'lightroom-cli auth login' first.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    if not api_key:
        typer.secho(
            "No client ID found. Provide it via 'auth login', the "
            "LIGHTROOM_CLIENT_ID env var, or config.json.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    if cfg.expires_at is not None and cfg.expires_at < time.time():
        typer.secho(
            "Access token has expired. Run 'lightroom-cli auth login' again.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    return api_key, cfg.access_token


@albums_app.command("list")
def albums_list() -> None:
    """List the albums in your Lightroom catalog."""
    cfg = config.load_config()
    api_key, access_token = _require_auth(cfg)

    try:
        with httpx.Client(timeout=30.0) as http:
            client = LightroomClient(http=http, api_key=api_key, access_token=access_token)
            catalog_id = albums_mod.get_catalog_id(client)
            found = albums_mod.list_albums(client, catalog_id)
    except LightroomError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    if not found:
        typer.echo("No albums found.")
        return

    width = max(len(a.name) for a in found)
    for album in found:
        typer.echo(f"{album.name.ljust(width)}  {(album.subtype or 'album'):<12}  {album.id}")
    typer.echo(f"\n{len(found)} album(s).")


@albums_app.command("download")
def albums_download(
    album_id: str = typer.Argument(..., help="Album ID (from 'albums list')."),
    dest: Path = typer.Option(Path("downloads"), "--dest", "-d", help="Destination directory."),
    rendition: str = typer.Option(
        download_mod.DEFAULT_RENDITION,
        "--rendition",
        "-r",
        help=f"Rendition size. One of: {', '.join(download_mod.RENDITION_TYPES)}.",
    ),
    overwrite: bool = typer.Option(
        False, "--overwrite", "-f", help="Re-download files that already exist."
    ),
) -> None:
    """Download every photo in an album as a JPEG rendition."""
    if rendition not in download_mod.RENDITION_TYPES:
        typer.secho(
            f"Invalid rendition '{rendition}'. Choose one of: "
            f"{', '.join(download_mod.RENDITION_TYPES)}.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=2)

    cfg = config.load_config()
    api_key, access_token = _require_auth(cfg)

    def on_progress(index: int, total: int, asset: albums_mod.AlbumAsset, status: str) -> None:
        typer.echo(f"[{index}/{total}] {status:<10} {asset.file_name}")

    try:
        with httpx.Client(timeout=120.0) as http:
            client = LightroomClient(http=http, api_key=api_key, access_token=access_token)
            catalog_id = albums_mod.get_catalog_id(client)
            assets = albums_mod.list_album_assets(client, catalog_id, album_id)
            if not assets:
                typer.echo("No image assets found in that album.")
                return
            typer.echo(f"Downloading {len(assets)} photo(s) to {dest} ({rendition})...")
            result = download_mod.download_album(
                client,
                catalog_id,
                assets,
                dest,
                rendition_type=rendition,
                overwrite=overwrite,
                on_progress=on_progress,
            )
    except LightroomError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    typer.secho(
        f"Done. {len(result.downloaded)} downloaded, "
        f"{len(result.skipped)} skipped, {len(result.failed)} failed.",
        fg=typer.colors.GREEN,
    )
    for name, reason in result.failed:
        typer.secho(f"  failed: {name} — {reason}", fg=typer.colors.YELLOW, err=True)
