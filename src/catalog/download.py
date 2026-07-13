from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from catalog.albums import AlbumAsset
from catalog.client import LightroomClient, LightroomError

# Supported rendition sizes, smallest to largest. Renditions are always JPEG.
RENDITION_TYPES = ("thumbnail2x", "640", "1280", "2048", "2560", "fullsize")
DEFAULT_RENDITION = "2048"

# (index, total, asset, status) where status is downloaded | skipped | failed.
ProgressFn = Callable[[int, int, AlbumAsset, str], None]


@dataclass
class DownloadResult:
    downloaded: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)


def download_album(
    client: LightroomClient,
    catalog_id: str,
    assets: list[AlbumAsset],
    dest: Path,
    *,
    rendition_type: str = DEFAULT_RENDITION,
    overwrite: bool = False,
    on_progress: ProgressFn | None = None,
) -> DownloadResult:
    """Download a JPEG rendition of every asset into ``dest``.

    Existing files are skipped unless ``overwrite`` is set. Each rendition is
    written to a ``.part`` file and atomically renamed so an interrupted run
    never leaves a corrupt image behind. A failure on one asset is recorded and
    does not abort the rest of the album.
    """
    dest.mkdir(parents=True, exist_ok=True)
    result = DownloadResult()
    used: set[Path] = set()
    total = len(assets)

    for index, asset in enumerate(assets, start=1):
        target = _unique_target(dest, asset, used)
        used.add(target)

        if target.exists() and not overwrite:
            result.skipped.append(target.name)
            _report(on_progress, index, total, asset, "skipped")
            continue

        try:
            data = client.get_bytes(
                f"/v2/catalogs/{catalog_id}/assets/{asset.asset_id}"
                f"/renditions/{rendition_type}"
            )
            _atomic_write(target, data)
        except LightroomError as exc:
            result.failed.append((asset.file_name, str(exc)))
            _report(on_progress, index, total, asset, "failed")
            continue

        result.downloaded.append(target.name)
        _report(on_progress, index, total, asset, "downloaded")

    return result


def _unique_target(dest: Path, asset: AlbumAsset, used: set[Path]) -> Path:
    stem = Path(asset.file_name).stem or asset.asset_id
    target = dest / f"{stem}.jpg"
    if target in used:
        target = dest / f"{stem}_{asset.asset_id[:8]}.jpg"
    return target


def _atomic_write(target: Path, data: bytes) -> None:
    part = target.with_name(target.name + ".part")
    part.write_bytes(data)
    os.replace(part, target)


def _report(
    on_progress: ProgressFn | None,
    index: int,
    total: int,
    asset: AlbumAsset,
    status: str,
) -> None:
    if on_progress is not None:
        on_progress(index, total, asset, status)
