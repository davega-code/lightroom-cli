from catalog import download
from catalog.albums import AlbumAsset
from catalog.client import LightroomError


class FakeClient:
    """Stands in for LightroomClient; maps asset_id -> bytes or Exception."""

    def __init__(self, responses):
        self._responses = responses
        self.calls = []

    def get_bytes(self, path):
        self.calls.append(path)
        parts = path.split("/")
        asset_id = parts[parts.index("assets") + 1]
        value = self._responses[asset_id]
        if isinstance(value, Exception):
            raise value
        return value


def _asset(asset_id, file_name, subtype="image"):
    return AlbumAsset(asset_id=asset_id, file_name=file_name, subtype=subtype)


def test_download_saves_renditions_as_jpg(tmp_path):
    client = FakeClient({"a1": b"JPEG1", "a2": b"JPEG2"})
    assets = [_asset("a1", "one.CR2"), _asset("a2", "two.jpg")]
    result = download.download_album(client, "cat", assets, tmp_path)
    assert (tmp_path / "one.jpg").read_bytes() == b"JPEG1"
    assert (tmp_path / "two.jpg").read_bytes() == b"JPEG2"
    assert sorted(result.downloaded) == ["one.jpg", "two.jpg"]
    assert result.skipped == []
    assert result.failed == []
    assert list(tmp_path.glob("*.part")) == []


def test_download_uses_requested_rendition(tmp_path):
    client = FakeClient({"a1": b"X"})
    download.download_album(
        client, "cat", [_asset("a1", "one.jpg")], tmp_path, rendition_type="fullsize"
    )
    assert client.calls == ["/v2/catalogs/cat/assets/a1/renditions/fullsize"]


def test_download_skips_existing_by_default(tmp_path):
    (tmp_path / "one.jpg").write_bytes(b"OLD")
    client = FakeClient({"a1": b"NEW"})
    result = download.download_album(client, "cat", [_asset("a1", "one.CR2")], tmp_path)
    assert (tmp_path / "one.jpg").read_bytes() == b"OLD"
    assert result.skipped == ["one.jpg"]
    assert result.downloaded == []
    assert client.calls == []


def test_download_overwrite_replaces_existing(tmp_path):
    (tmp_path / "one.jpg").write_bytes(b"OLD")
    client = FakeClient({"a1": b"NEW"})
    result = download.download_album(
        client, "cat", [_asset("a1", "one.CR2")], tmp_path, overwrite=True
    )
    assert (tmp_path / "one.jpg").read_bytes() == b"NEW"
    assert result.downloaded == ["one.jpg"]


def test_download_records_per_asset_failure_and_continues(tmp_path):
    client = FakeClient({"a1": b"OK", "a2": LightroomError("404 no rendition")})
    assets = [_asset("a1", "one.jpg"), _asset("a2", "two.jpg")]
    result = download.download_album(client, "cat", assets, tmp_path)
    assert result.downloaded == ["one.jpg"]
    assert len(result.failed) == 1
    assert result.failed[0][0] == "two.jpg"
    assert not (tmp_path / "two.jpg").exists()
    assert list(tmp_path.glob("*.part")) == []


def test_download_disambiguates_name_collisions(tmp_path):
    client = FakeClient({"a1abcdef00": b"A", "a2xyz99999": b"B"})
    assets = [_asset("a1abcdef00", "dup.jpg"), _asset("a2xyz99999", "dup.jpg")]
    result = download.download_album(client, "cat", assets, tmp_path)
    names = sorted(p.name for p in tmp_path.glob("*.jpg"))
    assert names == ["dup.jpg", "dup_a2xyz999.jpg"]
    assert len(result.downloaded) == 2


def test_download_reports_progress(tmp_path):
    client = FakeClient({"a1": b"A"})
    events = []
    download.download_album(
        client,
        "cat",
        [_asset("a1", "one.jpg")],
        tmp_path,
        on_progress=lambda i, t, a, s: events.append((i, t, a.asset_id, s)),
    )
    assert events == [(1, 1, "a1", "downloaded")]


def test_download_creates_destination_directory(tmp_path):
    dest = tmp_path / "nested" / "out"
    client = FakeClient({"a1": b"A"})
    download.download_album(client, "cat", [_asset("a1", "one.jpg")], dest)
    assert (dest / "one.jpg").read_bytes() == b"A"
