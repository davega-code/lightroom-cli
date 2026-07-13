import json

import httpx
import respx
from typer.testing import CliRunner

import config
from cli import app

runner = CliRunner()


def test_app_shows_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "auth" in result.output
    assert "albums" in result.output


def test_auth_shows_help():
    result = runner.invoke(app, ["auth", "--help"])
    assert result.exit_code == 0


def test_albums_shows_help():
    result = runner.invoke(app, ["albums", "--help"])
    assert result.exit_code == 0
    assert "list" in result.output
    assert "download" in result.output


def _write_authed_config(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    config.save_config(
        config.AuthConfig(
            client_id="KEY",
            redirect_uri=config.DEFAULT_REDIRECT_URI,
            ims_host=config.DEFAULT_IMS_HOST,
            scope=config.DEFAULT_SCOPE,
            access_token="TOKEN",
            refresh_token=None,
            expires_at=None,
        ),
        path,
    )
    monkeypatch.setattr(config, "default_config_path", lambda: path)


@respx.mock
def test_albums_list_integration(tmp_path, monkeypatch):
    _write_authed_config(tmp_path, monkeypatch)
    respx.get("https://lr.adobe.io/v2/catalog").mock(
        return_value=httpx.Response(200, text='while (1) {}{"id": "cat"}')
    )
    respx.get("https://lr.adobe.io/v2/catalogs/cat/albums").mock(
        return_value=httpx.Response(
            200,
            text="while (1) {}"
            + json.dumps(
                {
                    "base": "https://lr.adobe.io/v2/catalogs/cat/",
                    "resources": [
                        {
                            "id": "alb-1",
                            "subtype": "project",
                            "payload": {"name": "Vacation"},
                        }
                    ],
                }
            ),
        )
    )
    result = runner.invoke(app, ["albums", "list"])
    assert result.exit_code == 0, result.output
    assert "Vacation" in result.output
    assert "alb-1" in result.output


def test_albums_list_requires_auth(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    config.save_config(config.load_config(path), path)  # defaults: no token
    monkeypatch.setattr(config, "default_config_path", lambda: path)
    result = runner.invoke(app, ["albums", "list"])
    assert result.exit_code == 1
    assert "auth login" in result.output


def test_login_forces_current_lightroom_scope(tmp_path, monkeypatch):
    # A previously saved config has the older, narrower scope.
    path = tmp_path / "config.json"
    config.save_config(
        config.AuthConfig(
            client_id="KEY",
            redirect_uri=config.DEFAULT_REDIRECT_URI,
            ims_host=config.DEFAULT_IMS_HOST,
            scope="openid,AdobeID",
            access_token="OLD",
            refresh_token=None,
            expires_at=None,
        ),
        path,
    )
    monkeypatch.setattr(config, "default_config_path", lambda: path)

    captured = {}

    def fake_run_login(cfg, client_id, **kwargs):
        captured["scope"] = cfg.scope
        return config.AuthConfig(
            client_id=client_id,
            redirect_uri=cfg.redirect_uri,
            ims_host=cfg.ims_host,
            scope=cfg.scope,
            access_token="NEW",
            refresh_token=None,
            expires_at=None,
        )

    monkeypatch.setattr("cli.flow.run_login", fake_run_login)

    result = runner.invoke(app, ["auth", "login"])
    assert result.exit_code == 0, result.output
    # Re-login requested the Lightroom scopes despite the stale saved value...
    assert "lr_partner_apis" in captured["scope"]
    assert "lr_partner_rendition_apis" in captured["scope"]
    # ...and persisted them.
    assert "lr_partner_rendition_apis" in config.load_config(path).scope
