import json

import httpx
import respx

from catalog import albums
from catalog.client import LightroomClient


def _client(http):
    return LightroomClient(http=http, api_key="KEY", access_token="TOKEN")


def _body(payload):
    return "while (1) {}" + json.dumps(payload)


@respx.mock
def test_get_catalog_id():
    respx.get("https://lr.adobe.io/v2/catalog").mock(
        return_value=httpx.Response(200, text=_body({"id": "cat-123"}))
    )
    with httpx.Client() as http:
        assert albums.get_catalog_id(_client(http)) == "cat-123"


@respx.mock
def test_list_albums_follows_pagination():
    base = "https://lr.adobe.io/v2/catalogs/cat/"
    page1 = {
        "base": base,
        "resources": [
            {"id": "a1", "subtype": "project", "payload": {"name": "Trip"}},
        ],
        "links": {"next": {"href": "albums?name_after=Trip"}},
    }
    page2 = {
        "base": base,
        "resources": [{"id": "a2", "payload": {"name": "Family"}}],
    }
    route = respx.get("https://lr.adobe.io/v2/catalogs/cat/albums")
    route.side_effect = [
        httpx.Response(200, text=_body(page1)),
        httpx.Response(200, text=_body(page2)),
    ]
    with httpx.Client() as http:
        result = albums.list_albums(_client(http), "cat")
    assert [a.id for a in result] == ["a1", "a2"]
    assert [a.name for a in result] == ["Trip", "Family"]
    assert result[0].subtype == "project"
    assert result[1].subtype is None
    # The second call resolved links.next against base.
    assert route.calls[1].request.url.params["name_after"] == "Trip"


@respx.mock
def test_list_albums_untitled_fallback():
    respx.get("https://lr.adobe.io/v2/catalogs/cat/albums").mock(
        return_value=httpx.Response(
            200, text=_body({"resources": [{"id": "a1", "payload": {}}]})
        )
    )
    with httpx.Client() as http:
        result = albums.list_albums(_client(http), "cat")
    assert result[0].name == "(untitled)"


@respx.mock
def test_list_album_assets_parses_filenames():
    page = {
        "resources": [
            {
                "id": "aa1",
                "type": "album_asset",
                "asset": {
                    "id": "asset-1",
                    "subtype": "image",
                    "payload": {"importSource": {"fileName": "IMG_1.CR2"}},
                },
            },
            {
                "id": "aa2",
                "type": "album_asset",
                "asset": {"id": "asset-2", "subtype": "image", "payload": {}},
            },
        ]
    }
    route = respx.get(
        "https://lr.adobe.io/v2/catalogs/cat/albums/alb/assets"
    ).mock(return_value=httpx.Response(200, text=_body(page)))
    with httpx.Client() as http:
        result = albums.list_album_assets(_client(http), "cat", "alb")
    assert [a.asset_id for a in result] == ["asset-1", "asset-2"]
    assert result[0].file_name == "IMG_1.CR2"
    assert result[1].file_name == "asset-2.jpg"
    # embed=asset is required to receive filenames.
    assert route.calls.last.request.url.params["embed"] == "asset"
    assert route.calls.last.request.url.params["subtype"] == "image"


@respx.mock
def test_list_album_assets_skips_resources_without_asset_id():
    page = {"resources": [{"id": "aa1", "type": "album_asset", "asset": {}}]}
    respx.get("https://lr.adobe.io/v2/catalogs/cat/albums/alb/assets").mock(
        return_value=httpx.Response(200, text=_body(page))
    )
    with httpx.Client() as http:
        result = albums.list_album_assets(_client(http), "cat", "alb")
    assert result == []
