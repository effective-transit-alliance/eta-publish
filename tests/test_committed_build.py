"""Building from what is committed, as the deploy does: the saved text, the document's images.

Through `publish`, as `eta-publish all --committed` reaches it,
with the document's live copy served by fakes of the Docs API and of the image host.
"""

import io
import json
from pathlib import Path

import pytest
import requests
import typer
from docs_json import CARD_FILE, drafted, image, linked_field, para, rich
from paths import HOSTS
from PIL import Image as Pillow
from PIL.PngImagePlugin import PngInfo

from eta_publish.build import IMAGES_JSON
from eta_publish.docs_json import JsonObject
from eta_publish.embeds import EMBEDS_JSON
from eta_publish.naming import UNPUBLISHED_DIR
from eta_publish.publish import Suggestions, publication_outcome, publish
from eta_publish.site import Publication, Site

URL = "https://docs.google.com/document/d/abc/edit?tab=t.1"
COMMITTED = "The sentence that was committed and reviewed."
LIVE = "A sentence written in the document since."
MAP_URI = "https://x.invalid/map"
CARD_URI = "https://x.invalid/card"
SOURCE = "https://files.invalid/map.png"
CAPTURE = f"https://web.archive.org/web/20260101000000id_/{SOURCE}"
PAGE = b"<!doctype html><title>Sign in</title>"
VIDEO = "https://www.youtube.com/watch?v=KDaRRmUWUZI"


def png(color: tuple[int, int, int], size: tuple[int, int] = (40, 30), **save: object) -> bytes:
    """A picture of one color, encoded as `save` says."""
    out = io.BytesIO()
    Pillow.new("RGB", size, color).save(out, "PNG", **save)
    return out.getvalue()


def photo(like: bytes = b"") -> bytes:
    """A JPEG of a gradient, or a PNG of the same pixels as the JPEG `like`."""
    out = io.BytesIO()
    if like:
        Pillow.open(io.BytesIO(like)).save(out, "PNG")
    else:
        Pillow.linear_gradient("L").convert("RGB").save(out, "JPEG")
    return out.getvalue()


def response(
    sentence: str, uris: dict[str, str], *more: JsonObject, source: str = ""
) -> JsonObject:
    """The publication, with `sentence` and then `more` in its body, and then the map,
    with a `Source:` line linking `source` if there is one.

    Each image's `contentUri` is from `uris`.
    """
    document = drafted(
        [
            para(sentence),
            *more,
            image("io.map"),
            *([linked_field("Source", "map.png", source)] if source else []),
        ],
        objects={"io.map": "A map of the line"},
    )
    document.update({"documentId": "abc", "tabId": "t.1", "suggestions": "rejected"})
    for object_id, uri in uris.items():
        properties = document["inlineObjects"][object_id]["inlineObjectProperties"]
        properties["embeddedObject"]["imageProperties"]["contentUri"] = uri
    return document


class Live:
    """The document as it is now, and the pictures its URIs serve."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.document = response(COMMITTED, {"io.card": CARD_URI, "io.map": MAP_URI})
        self.pictures = {
            CARD_URI: png((200, 30, 30)),
            CARD_FILE: png((200, 30, 30)),
            MAP_URI: png((20, 90, 160)),
        }

        def whole(doc_id: str, suggestions: str = "rejected") -> JsonObject:
            return {"tabs": []}

        def tab(whole: JsonObject, wanted: str | None) -> JsonObject:
            return self.document

        def get(session: object, url: str, **kwargs: object) -> requests.Response:
            answer = requests.Response()
            answer.status_code = 200 if url in self.pictures else 404
            answer._content = self.pictures.get(url, PAGE)
            answer.headers["content-type"] = "image/png"
            return answer

        def asked(*args: object, **kwargs: object) -> None:
            raise AssertionError("a build from what is committed asked about the text")

        monkeypatch.setattr("eta_publish.fetch.fetch_document", whole)
        monkeypatch.setattr("eta_publish.fetch.select_tab", tab)
        monkeypatch.setattr("eta_publish.fetch.modified_time", asked)
        monkeypatch.setattr("eta_publish.build.fetch", asked)
        monkeypatch.setattr("requests.Session.get", get)


def deploy(root: Path, *, offline: bool = False, images: bool = True) -> Site:
    return publish(
        [Publication(url=URL)],
        root,
        Suggestions.REJECTED,
        False,
        images,
        False,
        offline,
        archive=False,
        whole=True,
        hosts=HOSTS,
        committed=not offline,
    )


@pytest.fixture
def committed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Live]:
    """A site as a commit leaves it: the response saved, and `images.json` from a build of it."""
    live = Live(monkeypatch)
    dest = tmp_path / "site" / UNPUBLISHED_DIR / "reports" / "a-draft"
    dest.mkdir(parents=True)
    (dest / "doc.json").write_text(json.dumps(response(COMMITTED, {})))
    assert deploy(tmp_path / "site").failed == []
    return dest, live


def test_the_committed_text_is_built_with_the_same_pictures_encoded_differently(
    committed: tuple[Path, Live],
) -> None:
    """The deploy publishes what was reviewed, whatever the document says by then.

    Docs re-encodes a picture from one download to the next,
    so the same pixels in other bytes are the same picture, and pass.
    """
    dest, live = committed
    saved = (dest / "doc.json").read_bytes()
    recorded = (dest / IMAGES_JSON).read_bytes()
    live.document = response(LIVE, {"io.card": CARD_URI, "io.map": MAP_URI})
    reencoded = png((20, 90, 160), compress_level=0, pnginfo=PngInfo())
    assert reencoded != live.pictures[MAP_URI]
    live.pictures[MAP_URI] = reencoded

    site = deploy(dest.parents[2])

    assert site.failed == []
    page = (dest / "report.html").read_text()
    assert COMMITTED in page
    assert LIVE not in page
    assert (dest / "doc.json").read_bytes() == saved
    assert (dest / IMAGES_JSON).read_bytes() == recorded


def _pictures(dest: Path) -> dict[str, JsonObject]:
    """What `images.json` records of each picture, without what was wrong with its source,
    which is of the build that wrote it, as the warnings on its pages are."""
    entries: dict[str, JsonObject] = json.loads((dest / IMAGES_JSON).read_bytes())
    return {
        object_id: {key: value for key, value in entry.items() if key != "source_finding"}
        for object_id, entry in entries.items()
    }


def _said(site: Site, about: str) -> list[str]:
    """The warnings of the one publication `site` built that say `about`,
    in a build a deploy goes out from."""
    assert site.failed == []
    publication_outcome(site, deploying=True)
    (built,) = site.built
    return [said for said in map(str, built.doc.warnings) if about in said]


@pytest.mark.parametrize("change", ["repainted", "removed"])
def test_a_pasted_picture_changed_since_the_commit_is_published_as_the_cache_kept_it(
    committed: tuple[Path, Live], change: str
) -> None:
    dest, live = committed
    recorded = (dest / IMAGES_JSON).read_bytes()
    file = json.loads(recorded)["io.map"]["file"]
    page = (dest / "report.html").read_text()
    if change == "repainted":
        live.pictures[MAP_URI] = png((160, 160, 20))
    else:
        del live.document["inlineObjects"]["io.map"]

    assert _said(deploy(dest.parents[2]), "has changed since") == []

    assert (dest / "report.html").read_text() == page
    assert (dest / IMAGES_JSON).read_bytes() == recorded
    assert (dest / "images" / file).read_bytes() == png((20, 90, 160))


def test_a_pasted_picture_with_no_other_copy_is_published_as_it_is_now_with_a_warning(
    empty_build_cache: Path, committed: tuple[Path, Live]
) -> None:
    dest, live = committed
    file = json.loads((dest / IMAGES_JSON).read_bytes())["io.map"]["file"]
    live.pictures[MAP_URI] = png((160, 160, 20))
    _forget(empty_build_cache)

    assert len(_said(deploy(dest.parents[2]), "has changed since `site/` was committed")) == 1

    assert (dest / "images" / file).read_bytes() == png((160, 160, 20))


def test_every_picture_there_is_no_copy_of_is_named_in_the_failure(
    empty_build_cache: Path, committed: tuple[Path, Live]
) -> None:
    dest, live = committed
    live.document["inlineObjects"].clear()
    live.pictures.clear()
    _forget(empty_build_cache)

    (failed,) = deploy(dest.parents[2]).failed

    assert failed.error.startswith("there is no copy to publish of image ")
    assert "(`io.card`): its source could not be had (404" in failed.error
    assert "(`io.map`): it is gone from the document" in failed.error


CHART = "https://files.invalid/chart.svg"
DRAWN = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 30"><path d="M0 0h9v9z"/></svg>'


@pytest.mark.parametrize("now", ["kept", "nowhere", "redrawn"])
def test_a_linked_svg_that_is_down_or_changed_stops_a_deploy_only_if_it_is_nowhere(
    empty_build_cache: Path, committed: tuple[Path, Live], now: str
) -> None:
    dest, live = committed
    line = linked_field("SVG", "chart.svg", CHART)
    uris = {"io.card": CARD_URI, "io.map": MAP_URI}
    live.document = response(COMMITTED, uris)
    live.document["body"]["content"].append(line)
    saved = response(COMMITTED, {})
    saved["body"]["content"].append(line)
    (dest / "doc.json").write_text(json.dumps(saved))
    (dest / IMAGES_JSON).unlink()
    live.pictures[CHART] = DRAWN
    assert deploy(dest.parents[2]).failed == []
    file = dest / "images" / "chart.svg"
    before = file.read_bytes()

    if now == "redrawn":
        live.pictures[CHART] = DRAWN.replace(b"h9v9", b"h8v8")
    else:
        del live.pictures[CHART]
    if now == "nowhere":
        _forget(empty_build_cache)
    site = deploy(dest.parents[2])

    if now == "nowhere":
        with pytest.raises(typer.Exit):
            publication_outcome(site, deploying=True)
        return
    about = {
        "kept": "the copy kept from the last build is published instead",
        "redrawn": "has changed since `site/` was committed",
    }
    assert len(_said(site, about[now])) == 1
    assert (file.read_bytes() == before) == (now == "kept")


def test_an_embed_with_no_record_is_not_looked_up_and_embeds_json_stays_as_committed(
    committed: tuple[Path, Live], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A lookup that found something would change what was reviewed, with nobody editing the doc."""
    dest, live = committed
    line = rich(
        ("Video", {"underline": True}),
        (": ", {}),
        (VIDEO, {"link": {"url": VIDEO}}),
    )
    (dest / "doc.json").write_text(json.dumps(response(COMMITTED, {}, line)))
    live.document = response(COMMITTED, {"io.card": CARD_URI, "io.map": MAP_URI}, line)

    def asked(*args: object, **kwargs: object) -> None:
        raise AssertionError("a build from what is committed looked up an embed")

    monkeypatch.setattr("eta_publish.build.look_up", asked)

    site = deploy(dest.parents[2])

    assert site.failed == []
    assert not (dest / EMBEDS_JSON).exists()
    assert VIDEO in (dest / "report.html").read_text()


ORIGINAL = png((20, 90, 160), size=(80, 60))
"""The map's file, which Docs shrank to make the document's copy of it."""

REPLACED = png((160, 160, 20), size=(80, 60))
"""What is behind the same link once somebody has replaced the file."""


@pytest.fixture
def sourced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, empty_build_cache: Path
) -> tuple[Path, Live, Path]:
    """A site as a commit leaves it, with the map published from the file its `Source:` links,
    and the build cache, which has the pictures as they were published."""
    live = Live(monkeypatch)
    live.pictures[SOURCE] = ORIGINAL
    live.document = response(COMMITTED, {"io.card": CARD_URI, "io.map": MAP_URI}, source=SOURCE)
    dest = tmp_path / "site" / UNPUBLISHED_DIR / "reports" / "a-draft"
    dest.mkdir(parents=True)
    (dest / "doc.json").write_text(json.dumps(response(COMMITTED, {}, source=SOURCE)))
    (dest / "archives.json").write_text(
        json.dumps(
            {
                SOURCE: {
                    "snapshot": f"https://web.archive.org/web/20260101000000/{SOURCE}",
                    "timestamp": "20260101000000",
                }
            }
        )
    )
    assert deploy(tmp_path / "site").failed == []
    return dest, live, empty_build_cache


def _forget(cache: Path) -> None:
    for kept in (cache / "images" / "recorded").iterdir():
        kept.unlink()


@pytest.mark.parametrize(
    ("source", "archived", "kept", "instead"),
    [
        (ORIGINAL, None, False, ""),
        (None, ORIGINAL, False, "its archived copy is published instead"),
        (PAGE, PAGE, True, "the copy kept from the last build is published instead"),
    ],
)
def test_a_picture_gone_from_the_document_is_published_as_it_was_reviewed(
    sourced: tuple[Path, Live, Path],
    source: bytes | None,
    archived: bytes | None,
    kept: bool,
    instead: str,
) -> None:
    """From the first of its file, the file's archived copy, and the build's own,
    that is the picture that was reviewed."""
    dest, live, cache = sourced
    recorded = _pictures(dest)
    file = dest / "images" / "map.png"
    assert file.read_bytes() == ORIGINAL
    file.unlink()
    del live.document["inlineObjects"]["io.map"]
    for url, data in {SOURCE: source, CAPTURE: archived}.items():
        live.pictures.pop(url, None)
        if data is not None:
            live.pictures[url] = data
    if not kept:
        _forget(cache)

    site = deploy(dest.parents[2])

    assert site.failed == []
    assert file.read_bytes() == ORIGINAL
    assert _pictures(dest) == recorded
    (built,) = site.built
    said = [str(w) for w in built.doc.warnings if "from its source" in str(w)]
    assert len(said) == bool(instead)
    assert all(instead in w for w in said)


@pytest.mark.parametrize("pasted", [True, False])
def test_a_file_replaced_behind_its_link_is_published_with_a_warning(
    sourced: tuple[Path, Live, Path], pasted: bool
) -> None:
    """Though its archived copy and the cache still have the one that was committed."""
    dest, live, _ = sourced
    live.pictures |= {SOURCE: REPLACED, CAPTURE: ORIGINAL}
    if not pasted:
        del live.document["inlineObjects"]["io.map"]

    assert len(_said(deploy(dest.parents[2]), "has changed since `site/` was committed")) == 1

    assert (dest / "images" / "map.png").read_bytes() == REPLACED


SMALLER = png((20, 90, 160), size=(20, 15))


@pytest.mark.parametrize(
    ("archived", "instead"),
    [
        (REPLACED, "its archived copy is published instead"),
        (None, "the copy in the document is published instead"),
    ],
)
def test_any_copy_is_published_where_none_is_the_one_committed(
    sourced: tuple[Path, Live, Path], archived: bytes | None, instead: str
) -> None:
    dest, live, cache = sourced
    del live.pictures[SOURCE]
    live.pictures[MAP_URI] = SMALLER
    if archived is not None:
        live.pictures[CAPTURE] = archived
    _forget(cache)

    site = deploy(dest.parents[2])

    assert len(_said(site, instead)) == 1
    assert len(_said(site, "has changed since `site/` was committed")) == 1
    assert (dest / "images" / "map.png").read_bytes() == (archived or SMALLER)


def test_a_sourced_picture_that_is_nowhere_fails_its_publication_by_name(
    sourced: tuple[Path, Live, Path],
) -> None:
    dest, live, cache = sourced
    del live.pictures[SOURCE]
    del live.document["inlineObjects"]["io.map"]
    _forget(cache)

    (failed,) = deploy(dest.parents[2]).failed

    assert "image `map` (`io.map`)" in failed.error
    assert "404" in failed.error


def test_a_jpeg_source_is_the_same_jpeg_in_every_build_from_what_is_committed(
    sourced: tuple[Path, Live, Path],
) -> None:
    """Though the document's copy is a PNG,
    and builds that published other copies left files of the same name."""
    dest, live, _ = sourced
    images = dest / "images"
    (dest / IMAGES_JSON).unlink()
    live.pictures |= {SOURCE: photo(), MAP_URI: photo(photo())}
    assert deploy(dest.parents[2]).failed == []
    recorded = (dest / IMAGES_JSON).read_bytes()
    assert json.loads(recorded)["io.map"]["file"] == "map.jpg"

    live.pictures[MAP_URI] = REPLACED
    for offline in (False, True):
        for extension in ("gif", "png", "webp"):
            (images / f"map.{extension}").write_bytes(REPLACED)
        assert deploy(dest.parents[2], offline=offline).failed == []
        assert (images / "map.jpg").read_bytes() == live.pictures[SOURCE]
        assert (dest / IMAGES_JSON).read_bytes() == recorded
        page = (dest / "report.html").read_text()
        assert "images/map.jpg" in page
        assert "images/map.png" not in page


def test_a_jpeg_source_recorded_as_the_documents_png_is_still_published_as_one(
    committed: tuple[Path, Live],
) -> None:
    dest, live = committed
    source = photo()
    live.pictures[MAP_URI] = photo(source)
    live.document = response(COMMITTED, {"io.card": CARD_URI, "io.map": MAP_URI}, source=SOURCE)
    (dest / "doc.json").write_text(json.dumps(response(COMMITTED, {}, source=SOURCE)))
    (dest / IMAGES_JSON).unlink()
    assert deploy(dest.parents[2]).failed == []
    recorded = _pictures(dest)
    assert recorded["io.map"]["file"] == "map.png"

    live.pictures[SOURCE] = source
    del live.document["inlineObjects"]["io.map"]
    (dest / "images" / "map.png").unlink()

    assert deploy(dest.parents[2]).failed == []
    with Pillow.open(dest / "images" / "map.png") as written:
        assert written.format == "PNG"
    assert _pictures(dest) == recorded


def test_a_picture_recorded_from_the_document_stays_the_documents(
    committed: tuple[Path, Live],
) -> None:
    """What was reviewed is what is published, where the source could not be had for the commit
    and can be now, or the commit was made before the picture had one."""
    dest, live = committed
    file = json.loads((dest / IMAGES_JSON).read_bytes())["io.map"]["file"]
    (dest / "doc.json").write_text(json.dumps(response(COMMITTED, {}, source=SOURCE)))
    live.pictures[SOURCE] = ORIGINAL

    site = deploy(dest.parents[2])

    assert site.failed == []
    assert file != "map.png"
    assert (dest / "images" / "map.png").read_bytes() == live.pictures[MAP_URI]


def test_a_larger_copy_in_the_document_is_published_over_the_same_picture_at_its_source(
    committed: tuple[Path, Live],
) -> None:
    """With the same warning in the build that records it and in the deploy."""
    dest, live = committed
    with Pillow.open(io.BytesIO(photo())) as gradient:
        small = io.BytesIO()
        gradient.resize((gradient.width // 2, gradient.height // 2)).save(small, "JPEG")
    larger = photo(photo())
    live.pictures |= {MAP_URI: larger, SOURCE: small.getvalue()}
    live.document = response(COMMITTED, {"io.card": CARD_URI, "io.map": MAP_URI}, source=SOURCE)
    (dest / "doc.json").write_text(json.dumps(response(COMMITTED, {}, source=SOURCE)))
    (dest / IMAGES_JSON).unlink()

    pages = []
    for _ in range(2):
        site = deploy(dest.parents[2])
        assert (dest / "images" / "map.png").read_bytes() == larger
        assert len(_said(site, "is larger in the document than its source")) == 1
        pages.append((dest / "report.html").read_text())
    assert pages[0] == pages[1]


def _halved(picture: bytes) -> bytes:
    """The JPEG `picture` at half its width and height."""
    out = io.BytesIO()
    with Pillow.open(io.BytesIO(picture)) as opened:
        opened.resize((opened.width // 2, opened.height // 2)).save(out, "JPEG")
    return out.getvalue()


@pytest.mark.parametrize("images", [True, False])
@pytest.mark.parametrize(
    ("source", "warning"),
    [
        (_halved(photo()), "is larger in the document than its source"),
        (REPLACED, "differs from its source"),
        (None, "could not publish image"),
    ],
)
def test_an_offline_build_warns_of_a_pictures_source_as_the_last_download_did(
    committed: tuple[Path, Live], source: bytes | None, warning: str, images: bool
) -> None:
    """Or the warning would come and go between the daily pull and the builds committed after it."""
    dest, live = committed
    live.document = response(COMMITTED, {"io.card": CARD_URI, "io.map": MAP_URI}, source=SOURCE)
    (dest / "doc.json").write_text(json.dumps(response(COMMITTED, {}, source=SOURCE)))
    (dest / IMAGES_JSON).unlink()
    live.pictures[MAP_URI] = photo(photo())
    if source is not None:
        live.pictures[SOURCE] = source
    written = [dest / f"report.{suffix}" for suffix in ("html", "partial.html", "md", "typ")]
    written.append(dest / IMAGES_JSON)

    assert len(_said(deploy(dest.parents[2]), warning)) == 1
    online = [path.read_text() for path in written]

    for _ in range(2):
        assert len(_said(deploy(dest.parents[2], offline=True, images=images), warning)) == 1
        assert [path.read_text() for path in written] == online
