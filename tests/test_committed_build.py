"""Building from what is committed, as the deploy does: the saved text, the document's images.

Through `publish`, as `eta-publish all --committed` reaches it,
with the document's live copy served by fakes of the Docs API and of the image host.
"""

import io
import json
from pathlib import Path

import pytest
import requests
from docs_json import drafted, image, para, rich
from paths import HOSTS
from PIL import Image as Pillow
from PIL.PngImagePlugin import PngInfo

from eta_publish.build import IMAGES_JSON
from eta_publish.docs_json import JsonObject
from eta_publish.embeds import EMBEDS_JSON
from eta_publish.naming import UNPUBLISHED_DIR
from eta_publish.publish import Suggestions, publish
from eta_publish.site import Publication, Site

URL = "https://docs.google.com/document/d/abc/edit?tab=t.1"
COMMITTED = "The sentence that was committed and reviewed."
LIVE = "A sentence written in the document since."
MAP_URI = "https://x.invalid/map"
CARD_URI = "https://x.invalid/card"
VIDEO = "https://www.youtube.com/watch?v=KDaRRmUWUZI"


def png(color: tuple[int, int, int], **save: object) -> bytes:
    """A small picture of one color, encoded as `save` says."""
    out = io.BytesIO()
    Pillow.new("RGB", (40, 30), color).save(out, "PNG", **save)
    return out.getvalue()


def response(sentence: str, uris: dict[str, str], *more: JsonObject) -> JsonObject:
    """The publication, with `sentence` and then `more` in its body.

    Each image's `contentUri` is from `uris`.
    """
    document = drafted(
        [para(sentence), *more, image("io.map")], objects={"io.map": "A map of the line"}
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
        self.pictures = {CARD_URI: png((200, 30, 30)), MAP_URI: png((20, 90, 160))}

        def whole(doc_id: str, suggestions: str = "rejected") -> JsonObject:
            return {"tabs": []}

        def tab(whole: JsonObject, wanted: str | None) -> JsonObject:
            return self.document

        def get(session: object, url: str, **kwargs: object) -> requests.Response:
            answer = requests.Response()
            answer.status_code = 200
            answer._content = self.pictures[url]
            answer.headers["content-type"] = "image/png"
            return answer

        def asked(*args: object, **kwargs: object) -> None:
            raise AssertionError("a build from what is committed asked about the text")

        monkeypatch.setattr("eta_publish.fetch.fetch_document", whole)
        monkeypatch.setattr("eta_publish.fetch.select_tab", tab)
        monkeypatch.setattr("eta_publish.fetch.modified_time", asked)
        monkeypatch.setattr("eta_publish.build.fetch", asked)
        monkeypatch.setattr("requests.Session.get", get)


def deploy(root: Path) -> Site:
    return publish(
        [Publication(url=URL)],
        root,
        Suggestions.REJECTED,
        False,
        True,
        False,
        archive=False,
        whole=True,
        hosts=HOSTS,
        committed=True,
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


@pytest.mark.parametrize("change", ["repainted", "removed"])
def test_a_picture_changed_since_the_commit_fails_its_publication_by_name(
    committed: tuple[Path, Live], change: str
) -> None:
    """A deploy that published it would publish a picture nobody reviewed."""
    dest, live = committed
    recorded = (dest / IMAGES_JSON).read_bytes()
    file = json.loads(recorded)["io.map"]["file"]
    if change == "repainted":
        live.pictures[MAP_URI] = png((160, 160, 20))
    else:
        del live.document["inlineObjects"]["io.map"]

    site = deploy(dest.parents[2])

    assert [failed.error for failed in site.failed] == [
        f"{IMAGES_JSON} records other pixels for {file} (io.map) than the document has now: "
        "the document has changed since site/ was committed; rebuild site/ and commit it first"
        if change == "repainted"
        else "image io.map is in the committed doc.json and not an image in the document: "
        "the document has changed since site/ was committed; rebuild site/ and commit it first"
    ]
    assert (dest / IMAGES_JSON).read_bytes() == recorded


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
