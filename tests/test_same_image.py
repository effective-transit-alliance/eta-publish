"""One picture placed twice in a document is one file, under the name its `Source:` line gives.

Docs gives a pasted picture one address, so two placements of it have the same
`contentHash` in a saved response, which is what a build from one goes by.
Different pictures that claim one file name still get a hash each to tell them apart.
"""

from pathlib import Path
from typing import Any, override

import requests
from docs_json import build, drafted, field, image, para, warned

from eta_publish.images import download
from eta_publish.nodes import Figure
from eta_publish.parse import parse


def placed(object_id: str, source: str) -> list[dict[str, object]]:
    """A heading, a picture, and its `Source:` line if it has one."""
    return [
        para(object_id, "HEADING_2"),
        image(object_id),
        *([field(f"Source: {source}")] if source else []),
    ]


def test_one_picture_placed_twice_is_one_file(tmp_path: Path) -> None:
    document = drafted(
        [
            *placed("io.hero", "interlining.png"),
            *placed("io.graph", "interlining.png"),
            *placed("io.other", "interlining.png"),
            *placed("io.plan", "plan.png"),
            *placed("io.plan2", "plan.png"),
            *placed("io.unnamed", ""),
            *placed("io.unnamed2", ""),
        ],
        objects={
            object_id: f"Alt text for {object_id}"
            for object_id in (
                "io.hero",
                "io.graph",
                "io.other",
                "io.plan",
                "io.plan2",
                "io.unnamed",
                "io.unnamed2",
            )
        },
    )
    hashes = {
        "io.hero": "same",
        "io.graph": "same",
        "io.other": "different",
        "io.plan": "plan",
        "io.plan2": "plan",
        "io.unnamed": "shared",
        "io.unnamed2": "shared",
    }
    for object_id, content in hashes.items():
        properties = document["inlineObjects"][object_id]["inlineObjectProperties"]
        properties["embeddedObject"]["imageProperties"]["contentHash"] = content
    expected = {
        # Two pictures claim `interlining.png`: the one placed twice and the other differ by a hash.
        "io.hero": "interlining-f0fc7909",
        "io.graph": "interlining-f0fc7909",
        "io.other": "interlining-4921ace2",
        # One picture placed twice, claimed by nothing else.
        "io.plan": "plan",
        "io.plan2": "plan",
        # No name, so nothing to share.
        "io.unnamed": "img-eb22f532",
        "io.unnamed2": "img-604601af",
    }
    site, dest = build(
        tmp_path,
        document,
        images={object_id: {"file": f"{name}.png"} for object_id, name in expected.items()},
    )
    doc = site.built[0].doc
    names = {b.image.object_id: b.image.filename for b in doc.blocks if isinstance(b, Figure)}
    assert names == expected
    assert warned(site) == [
        *(
            f"the image `{name}` has no {what}"
            for name in expected.values()
            for what in ("caption", "`Credit:` line")
        ),
        "2 images are unnamed, so each publishes under a hash; "
        "give each a `Source:` line naming its file:\n"
        "- `img-eb22f532`: Alt text for io.unnamed\n"
        "- `img-604601af`: Alt text for io.unnamed2",
    ]
    html = (dest / "report.html").read_text()
    assert html.count("images/interlining-f0fc7909.png") >= 2
    assert (dest / "report.md").read_text().count("interlining-f0fc7909.png") == 2
    ids = [part.split('"', 1)[0] for part in html.split(' id="')[1:]]
    assert len(ids) == len(set(ids))
    # Each placement opens its own lightbox, the second counted as a second file would be.
    assert [i for i in ids if i.startswith("/media/File:plan")] == [
        "/media/File:plan.png",
        "/media/File:plan-2.png",
    ]


class Serving(requests.Session):
    """Answers every address with a picture, and remembers which were asked."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    @override
    def get(self, url: str | bytes, **kwargs: Any) -> requests.Response:
        self.asked.append(str(url))
        response = requests.Response()
        response.status_code = 200
        response._content = b"\x89PNG"
        response.headers["content-type"] = "image/png"
        return response


def test_a_picture_placed_twice_is_downloaded_and_written_once(tmp_path: Path) -> None:
    """The address Docs gives a placement changes in its signature on every fetch,
    and not in the picture it names."""
    document = drafted(
        [
            *placed("io.hero", "interlining.png"),
            *placed("io.graph", "interlining.png"),
            *placed("io.other", "other.png"),
        ],
        objects={
            "io.hero": "A graph",
            "io.graph": "A graph",
            "io.other": "Another graph",
        },
    )
    addresses = {
        "io.hero": "https://lh7-rt.googleusercontent.com/docsz/AD_4nX?key=first",
        "io.graph": "https://lh7-rt.googleusercontent.com/docsz/AD_4nX?key=second",
        "io.other": "https://lh7-rt.googleusercontent.com/docsz/AD_5mY?key=third",
    }
    for object_id, address in addresses.items():
        properties = document["inlineObjects"][object_id]["inlineObjectProperties"]
        properties["embeddedObject"]["imageProperties"]["contentUri"] = address
    doc = parse(document)
    session = Serving()
    written = download(doc, tmp_path, session=session)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["interlining.png", "other.png"]
    assert sorted(session.asked) == sorted([addresses["io.hero"], addresses["io.other"]])
    assert doc.image_files["io.hero"] == doc.image_files["io.graph"] == "interlining.png"
    assert written["io.hero"] == written["io.graph"] == tmp_path / "interlining.png"
