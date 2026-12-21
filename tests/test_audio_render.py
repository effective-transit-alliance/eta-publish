"""Recordings in web, Markdown, and print publications."""

from paths import HOST

from eta_publish.emit.html import HtmlEmitter
from eta_publish.emit.markdown import MarkdownEmitter
from eta_publish.emit.typst import TypstEmitter
from eta_publish.nodes import Card, Document, Embed, Platform


def test_audio_player_and_links() -> None:
    url = "https://example.org/doors.mp3"
    clip = Embed(url, Platform.AUDIO, url, audio=True, title="Berlin U-Bahn")
    doc = Document(blocks=[clip], meta={"URL": "/briefs/noise"})
    doc.cards[url] = Card(mime="audio/mpeg")
    missing = HtmlEmitter(site_url=HOST).emit(doc)
    assert f'href="{url}"' in missing
    assert "<audio " not in missing

    doc.media_files[url] = "Berlin.mp3"
    base = f"{HOST}/briefs/noise"
    html = HtmlEmitter(image_base=f"{base}/images", site_url=HOST).emit(doc)
    assert f'<audio src="{base}/videos/Berlin.mp3"' in html
    assert 'aria-label="Berlin U-Bahn" controls preload="none"' in html
    assert '<a href="videos/Berlin.mp3">' in HtmlEmitter(site_url=HOST).emit(doc)
    assert "[Berlin U-Bahn](<videos/Berlin.mp3>)" in MarkdownEmitter().emit(doc)
    assert f'#link("{base}/videos/Berlin.mp3")[Berlin U-Bahn]' in TypstEmitter(site_url=HOST).emit(
        doc
    )
