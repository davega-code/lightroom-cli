from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Mapping

DEFAULT_REDIRECT_URI = "https://localhost:8080/callback"
DEFAULT_IMS_HOST = "ims-na1.adobelogin.com"
# Lightroom Services require the two lr_partner_* scopes in addition to the
# standard openid/AdobeID scopes; without them the API returns 403.
DEFAULT_SCOPE = "openid,AdobeID,lr_partner_apis,lr_partner_rendition_apis"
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
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Config file at {path} is not valid JSON: {exc}. "
            f"Fix or delete it and try again."
        ) from exc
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
