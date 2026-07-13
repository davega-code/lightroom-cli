from __future__ import annotations

from dataclasses import dataclass

from catalog.client import LightroomClient


@dataclass
class Album:
    id: str
    name: str
    subtype: str | None


@dataclass
class AlbumAsset:
    asset_id: str
    file_name: str
    subtype: str


def get_catalog_id(client: LightroomClient) -> str:
    """Return the id of the signed-in user's (single) catalog."""
    return client.get_json("/v2/catalog")["id"]


def list_albums(client: LightroomClient, catalog_id: str) -> list[Album]:
    """List every album in the catalog, following pagination."""
    albums: list[Album] = []
    url = f"/v2/catalogs/{catalog_id}/albums"
    while url:
        data = client.get_json(url)
        for resource in data.get("resources", []):
            payload = resource.get("payload") or {}
            albums.append(
                Album(
                    id=resource["id"],
                    name=payload.get("name") or "(untitled)",
                    subtype=resource.get("subtype"),
                )
            )
        url = _next_url(data)
    return albums


def list_album_assets(
    client: LightroomClient, catalog_id: str, album_id: str
) -> list[AlbumAsset]:
    """List the image assets in an album, following pagination.

    ``embed=asset`` is required to receive each asset's full payload (the
    original filename lives at ``asset.payload.importSource.fileName``).
    """
    assets: list[AlbumAsset] = []
    url = (
        f"/v2/catalogs/{catalog_id}/albums/{album_id}/assets"
        "?embed=asset&subtype=image"
    )
    while url:
        data = client.get_json(url)
        for resource in data.get("resources", []):
            asset = resource.get("asset") or {}
            asset_id = asset.get("id")
            if not asset_id:
                continue
            payload = asset.get("payload") or {}
            import_source = payload.get("importSource") or {}
            assets.append(
                AlbumAsset(
                    asset_id=asset_id,
                    file_name=import_source.get("fileName") or f"{asset_id}.jpg",
                    subtype=asset.get("subtype") or "image",
                )
            )
        url = _next_url(data)
    return assets


def _next_url(data: dict) -> str | None:
    """Resolve the absolute URL of the next page, if any.

    ``links.next.href`` is relative to the response's ``base`` field.
    """
    next_link = (data.get("links") or {}).get("next") or {}
    href = next_link.get("href")
    if not href:
        return None
    return f"{data.get('base', '')}{href}"
