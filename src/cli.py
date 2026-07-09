import os
import time
import webbrowser
from urllib.parse import urlparse

import httpx
import typer

import config
from auth import flow, loopback, tls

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
    resolved_client_id = config.resolve_client_id(client_id, os.environ, cfg)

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
