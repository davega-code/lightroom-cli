from __future__ import annotations

import json
from dataclasses import dataclass

import httpx

BASE_URL = "https://lr.adobe.io"

# Every Lightroom JSON body is prefixed with this anti-hijacking token, which
# must be stripped before parsing. See the Adobe partner API docs/samples.
_JSON_PREFIX = "while (1) {}"


class LightroomError(Exception):
    """A Lightroom API request failed."""


class AuthExpiredError(LightroomError):
    """The access token was rejected (HTTP 401)."""


def _parse_json_body(text: str) -> dict:
    stripped = text.lstrip()
    if stripped.startswith(_JSON_PREFIX):
        stripped = stripped[len(_JSON_PREFIX):]
    return json.loads(stripped)


@dataclass
class LightroomClient:
    """Thin authenticated wrapper over the Lightroom Partner API v2."""

    http: httpx.Client
    api_key: str
    access_token: str

    def _url(self, path_or_url: str) -> str:
        if path_or_url.startswith("http"):
            return path_or_url
        return f"{BASE_URL}{path_or_url}"

    def _headers(self) -> dict[str, str]:
        return {
            "X-API-Key": self.api_key,
            "Authorization": f"Bearer {self.access_token}",
        }

    def get_json(self, path_or_url: str) -> dict:
        response = self.http.get(self._url(path_or_url), headers=self._headers())
        _raise_for_status(response)
        return _parse_json_body(response.text)

    def get_bytes(self, path_or_url: str) -> bytes:
        response = self.http.get(self._url(path_or_url), headers=self._headers())
        _raise_for_status(response)
        return response.content


def _raise_for_status(response: httpx.Response) -> None:
    if response.status_code == 401:
        raise AuthExpiredError(
            "Access token rejected (401). Run 'lightroom-cli auth login' to sign in again."
        )
    if response.status_code == 403:
        raise LightroomError(
            "Access is forbidden (403). Your token may lack Lightroom access — "
            "run 'lightroom-cli auth login' to re-authorize with the required "
            "scopes. If it still fails, confirm your Adobe integration is "
            "subscribed to the Lightroom APIs. "
            f"Details: {response.text[:200]}"
        )
    if not response.is_success:
        raise LightroomError(
            f"Lightroom API request failed ({response.status_code}): "
            f"{response.text[:300]}"
        )
