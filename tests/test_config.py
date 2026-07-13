import json
import stat
import sys

import pytest

import config


def test_load_missing_returns_defaults(tmp_path):
    cfg = config.load_config(tmp_path / "nope.json")
    assert cfg.client_id is None
    assert cfg.redirect_uri == config.DEFAULT_REDIRECT_URI
    assert cfg.ims_host == config.DEFAULT_IMS_HOST
    assert cfg.scope == config.DEFAULT_SCOPE


def test_default_scope_includes_lightroom_partner_scopes():
    # Lightroom Services return 403 without these scopes.
    assert "lr_partner_apis" in config.DEFAULT_SCOPE
    assert "lr_partner_rendition_apis" in config.DEFAULT_SCOPE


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


def test_load_config_corrupt_json_raises(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError):
        config.load_config(path)
