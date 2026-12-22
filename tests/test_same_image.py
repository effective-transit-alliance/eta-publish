"""One picture placed twice in a document is one file, under the name its `Source:` line gives.

Known by its pixels, which a build that downloads the pictures hashes before naming them,
and which `images.json` records for a build that does not.
Not by the address Docs serves it from, which is not the same from one fetch to the next,
nor by its bytes, which Docs re-encodes from one download to the next.
Different pictures that claim one file name still get a hash each to tell them apart.

Through `publish`, as `eta-publish` reaches it,
with the document served by fakes of the Docs API and of the image host.
"""

import copy
import io
import json
from pathlib import Path

import pytest
import requests
from docs_json import CARD_FILE, drafted, field, image, para
from paths import HOSTS
from PIL import Image as Pillow
from PIL.PngImagePlugin import PngInfo

from eta_publish.build import IMAGES_JSON
from eta_publish.docs_json import JsonObject
from eta_publish.naming import UNPUBLISHED_DIR
from eta_publish.nodes import Figure
from eta_publish.publish import Suggestions, publish
from eta_publish.site import Publication, Site

URL = "https://docs.google.com/document/d/abc/edit?tab=t.1"

PLACED = {
    # One picture placed twice, and a different one claiming its name.
    "io.hero": ("interlining.png", (200, 30, 30)),
    "io.graph": ("interlining.png", (200, 30, 30)),
    "io.other": ("interlining.png", (20, 90, 160)),
    # One picture placed twice, claimed by nothing else.
    "io.plan": ("plan.png", (30, 160, 30)),
    "io.plan2": ("plan.png", (30, 160, 30)),
    # One picture placed twice with no name, which nothing says is one file.
    "io.unnamed": ("", (90, 90, 90)),
    "io.unnamed2": ("", (90, 90, 90)),
}

NAMES = {
    "io.hero": "interlining-f0fc7909",
    "io.graph": "interlining-f0fc7909",
    "io.other": "interlining-4921ace2",
    "io.plan": "plan",
    "io.plan2": "plan",
    "io.unnamed": "img-eb22f532",
    "io.unnamed2": "img-604601af",
}


def png(color: tuple[int, int, int], **save: object) -> bytes:
    """A small picture of one color, encoded as `save` says."""
    out = io.BytesIO()
    Pillow.new("RGB", (40, 30), color).save(out, "PNG", **save)
    return out.getvalue()


def placed(object_id: str, source: str) -> list[JsonObject]:
    """A heading, a picture, and its `Source:` line if it has one."""
    return [
        para(object_id, "HEADING_2"),
        image(object_id),
        *([field(f"Source: {source}")] if source else []),
    ]


class Live:
    """The document as it is now, and the pictures its URIs serve.

    Each fetch serves every picture from an address of its own,
    as Docs does: a new address for every fetch, and for every placement.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.document = drafted(
            [
                part
                for object_id, (source, _) in PLACED.items()
                for part in placed(object_id, source)
            ],
            objects={object_id: f"Alt text for {object_id}" for object_id in PLACED},
        )
        self.document.update({"documentId": "abc", "tabId": "t.1", "suggestions": "rejected"})
        self.colors = {"io.card": (250, 250, 0)} | {
            object_id: color for object_id, (_, color) in PLACED.items()
        }
        self.reencoded = False
        self.fetches = 0
        self.pictures: dict[str, bytes] = {}

        def fetched(*args: object, **kwargs: object) -> JsonObject:
            self.fetches += 1
            document = copy.deepcopy(self.document)
            for object_id, color in self.colors.items():
                uri = f"https://x.invalid/{self.fetches}/{object_id}"
                save: dict[str, object] = {}
                if self.reencoded:
                    save = {"compress_level": 0, "pnginfo": PngInfo()}
                self.pictures[uri] = png(color, **save)
                properties = document["inlineObjects"][object_id]["inlineObjectProperties"]
                properties["embeddedObject"]["imageProperties"]["contentUri"] = uri
            return document

        def get(session: object, url: str, **kwargs: object) -> requests.Response:
            answer = requests.Response()
            answer.status_code = 200
            answer._content = (
                png(self.colors["io.card"]) if url == CARD_FILE else self.pictures[url]
            )
            answer.headers["content-type"] = "image/png"
            return answer

        def whole(doc_id: str, suggestions: str = "rejected") -> JsonObject:
            return {"tabs": []}

        def tab(whole: JsonObject, wanted: str | None) -> JsonObject:
            return fetched()

        monkeypatch.setattr("eta_publish.build.fetch", fetched)
        monkeypatch.setattr("eta_publish.fetch.fetch_document", whole)
        monkeypatch.setattr("eta_publish.fetch.select_tab", tab)
        monkeypatch.setattr("requests.Session.get", get)


def build(root: Path, *, offline: bool = False, committed: bool = False) -> Site:
    return publish(
        [Publication(url=URL)],
        root,
        Suggestions.REJECTED,
        False,
        True,
        False,
        offline=offline,
        archive=False,
        whole=True,
        hosts=HOSTS,
        committed=committed,
    )


SVG_URL = "https://raw.githubusercontent.com/kkysen/automated-metro-data/main/charts/share.svg"


def svg(color: str) -> bytes:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30">'
        f'<rect width="40" height="30" fill="{color}"/></svg>'
    ).encode()


@pytest.mark.usefixtures("empty_build_cache")
def test_an_offline_build_uses_the_pictures_its_branch_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not the ones last downloaded, which are not committed and so are shared by every branch."""
    live = Live(monkeypatch)
    linked = field("SVG: share.svg")
    linked["paragraph"]["elements"][-1]["textRun"]["textStyle"] = {"link": {"url": SVG_URL}}
    live.document["body"]["content"] += [para("Share", "HEADING_2"), image("io.svg"), linked]
    live.document["inlineObjects"]["io.svg"] = copy.deepcopy(
        live.document["inlineObjects"]["io.unnamed"]
    )
    live.colors["io.svg"] = (1, 2, 3)
    live.pictures[SVG_URL] = svg("#c81e1e")
    root = tmp_path / "site"
    dest = root / UNPUBLISHED_DIR / "reports" / "a-draft"
    assert build(root).failed == []
    ours = outputs(dest)

    # Another branch pulls the document with both pictures replaced under the same names.
    live.colors["io.plan"] = live.colors["io.plan2"] = (160, 30, 160)
    live.pictures[SVG_URL] = svg("#1e1ec8")
    assert build(root).failed == []
    theirs = outputs(dest)
    before, after = (json.loads(built[IMAGES_JSON]) for built in (ours, theirs))
    changed = {object_id for object_id in before if before[object_id] != after[object_id]}
    assert changed == {"io.plan", "io.plan2", "io.svg"}
    assert all(before[object_id]["file"] == after[object_id]["file"] for object_id in changed)

    # Switching branches changes only what is committed.
    for committed in (ours, theirs, ours):
        for name, data in committed.items():
            (dest / name).write_bytes(data)
        assert build(root, offline=True).failed == []
        assert outputs(dest) == committed


def names(site: Site) -> dict[str, str]:
    doc = site.built[0].doc
    return {b.image.object_id: b.image.filename for b in doc.blocks if isinstance(b, Figure)}


def outputs(dest: Path) -> dict[str, bytes]:
    """What a build writes that is committed."""
    return {
        name: (dest / name).read_bytes()
        for name in ("doc.json", IMAGES_JSON, "report.html", "report.md")
    }


def test_one_picture_placed_twice_is_one_file_in_every_kind_of_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = Live(monkeypatch)
    root = tmp_path / "site"
    dest = root / UNPUBLISHED_DIR / "reports" / "a-draft"

    site = build(root)

    assert site.failed == []
    assert names(site) == NAMES
    recorded = json.loads((dest / IMAGES_JSON).read_text())
    assert {object_id: recorded[object_id]["file"] for object_id in NAMES} == {
        object_id: f"{name}.png" for object_id, name in NAMES.items()
    }
    # Written once, whichever placement's copy came down first.
    pictures = {path.name for path in (dest / "images").glob("*.png")}
    assert pictures == {f"{name}.png" for name in NAMES.values()} | {recorded["io.card"]["file"]}
    html = (dest / "report.html").read_text()
    ids = [part.split('"', 1)[0] for part in html.split(' id="')[1:]]
    assert len(ids) == len(set(ids))
    # Each placement opens its own lightbox, the second counted as a second file would be.
    assert [i for i in ids if i.startswith("/media/File:plan")] == [
        "/media/File:plan.png",
        "/media/File:plan-2.png",
    ]
    first = outputs(dest)

    # Fetched again, every picture from a new address and in other bytes, and nothing moves.
    live.reencoded = True
    assert build(root).failed == []
    assert outputs(dest) == first

    # Nor does a build that downloads nothing, or one from what is committed.
    assert build(root, offline=True).failed == []
    assert outputs(dest) == first
    assert build(root, committed=True).failed == []
    assert outputs(dest) == first


def test_a_placement_repainted_since_the_last_build_is_its_own_file_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`images.json` says the two placements were one picture; the bytes now say otherwise."""
    live = Live(monkeypatch)
    root = tmp_path / "site"
    dest = root / UNPUBLISHED_DIR / "reports" / "a-draft"
    assert build(root).failed == []

    live.colors["io.plan2"] = (160, 30, 160)
    site = build(root)

    assert site.failed == []
    plans = {object_id: name for object_id, name in names(site).items() if "plan" in object_id}
    assert plans == {"io.plan": "plan-a3394cef", "io.plan2": "plan-cd05def7"}
    recorded = json.loads((dest / IMAGES_JSON).read_text())
    assert [recorded[object_id]["file"] for object_id in plans] == [
        "plan-a3394cef.png",
        "plan-cd05def7.png",
    ]
    assert all((dest / "images" / f"{name}.png").is_file() for name in plans.values())
