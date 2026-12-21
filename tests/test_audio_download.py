"""The files behind audio players, including builds with no network."""

from pathlib import Path
from typing import override

import pytest
import requests
from test_embeds import _Site

from eta_publish.embeds import check_embeds, download, look_up, read_embed_index, write_embed_index
from eta_publish.naming import VIDEO_DIR
from eta_publish.nodes import Document, Embed, Platform

URL = "https://example.org/listen?id=42"
DRIVE = "https://drive.google.com/file/d/1abc/view"


class _AudioSite(_Site):
    @override
    def get(self, url: str | bytes, **kwargs: object) -> requests.Response:
        response = super().get(url, **kwargs)
        response.headers["Content-Type"] = "audio/mpeg; charset=binary"
        return response


def test_audio_download_and_offline_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    direct = Embed(URL, Platform.AUDIO, URL, audio=True, name="nyc")
    drive = Embed(DRIVE, Platform.DRIVE, "1abc", audio=True, name="ottawa")
    doc = Document(blocks=[direct, drive])

    def kind(key: str) -> str:
        assert key == drive.key
        return "audio/mpeg"

    def contents(key: str) -> bytes:
        return key.encode()

    monkeypatch.setattr("eta_publish.embeds.drive_file_type", kind)
    monkeypatch.setattr("eta_publish.embeds.download_drive_file", contents)
    site = _AudioSite({URL: b"recording"})
    look_up(doc, site)
    download(doc, tmp_path, site)
    write_embed_index(tmp_path, doc)
    assert (tmp_path / VIDEO_DIR / "nyc.mp3").read_bytes() == b"recording"
    assert (tmp_path / VIDEO_DIR / "ottawa.mp3").read_bytes() == b"1abc"

    again = Document(blocks=[direct, drive])
    read_embed_index(tmp_path, again)
    check_embeds(again)
    assert not again.warnings
    assert again.served_audio(direct) == "nyc.mp3"
    assert again.served_audio(drive) == "ottawa.mp3"
    assert again.served_video(drive) is None
    download(again, tmp_path, _Site({}))
    assert not again.warnings
    assert again.media_hashes == doc.media_hashes


def test_audio_rejects_unknown_type(tmp_path: Path) -> None:
    direct = Embed(URL, Platform.AUDIO, URL, audio=True)
    doc = Document(blocks=[direct])
    site = _Site({URL: b"<html>"})
    look_up(doc, site)
    download(doc, tmp_path, site)
    assert doc.served_audio(direct) is None
    assert "unsupported audio type" in str(doc.warnings[0])
