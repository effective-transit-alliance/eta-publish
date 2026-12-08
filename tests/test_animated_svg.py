"""An animated SVG, placed in the document as a GIF with an `SVG:` line under it."""

import json
from pathlib import Path

import pytest
from docs_json import drafted, field, image, para
from paths import FIXTURE, HOSTS
from PIL import Image as Pillow

from eta_publish.build import IMAGES_JSON, BuildOptions, build_one
from eta_publish.docs_json import JsonObject
from eta_publish.nodes import Document

ANIMATED = (FIXTURE / "animated.svg").read_bytes()
"""A square sliding every 0.5 s by SMIL and a circle pulsing every 0.75 s by CSS."""

DRIVE_ID = "SVG123"


def animated_document() -> JsonObject:
    """A publication with one figure: a GIF in the document, and the SVG it was drawn from."""
    document = drafted(
        [
            para("Riders board a three-door bus."),
            image("io.gif"),
            {
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {"textRun": {"content": "SVG", "textStyle": {"underline": True}}},
                        {"textRun": {"content": ": ", "textStyle": {}}},
                        {
                            "richLink": {
                                "richLinkProperties": {
                                    "title": "boarding.svg",
                                    "uri": f"https://drive.google.com/file/d/{DRIVE_ID}/view",
                                    "mimeType": "image/svg+xml",
                                }
                            }
                        },
                    ],
                }
            },
            para("Riders boarding through three doors."),
            field("Credit: ETA"),
        ],
        objects={"io.gif": "A bus boarding"},
    )
    # The GIF's own address, which nothing may fetch: the SVG is the picture that publishes.
    gif = document["inlineObjects"]["io.gif"]["inlineObjectProperties"]["embeddedObject"]
    gif["imageProperties"]["contentUri"] = "https://x.invalid/boarding.gif"
    return document


def build_animated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Document, Path]:
    """Build `animated_document` online, with Drive serving `ANIMATED` as the linked SVG.

    The social card is the one a last build left on disk, since it has no address to fetch.
    """
    asked: list[str] = []

    def drive(file_id: str) -> bytes:
        asked.append(file_id)
        return ANIMATED

    monkeypatch.setattr("eta_publish.images.download_drive_file", drive)
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(animated_document()))
    out = tmp_path / "site"
    dest = out / "reports" / "a-draft"
    (dest / "images").mkdir(parents=True)
    Pillow.new("RGB", (1200, 628), "white").save(dest / "images" / "card.png")
    (dest / IMAGES_JSON).write_text(json.dumps({"io.card": {"file": "card.png"}}))
    options = BuildOptions(
        archive=False, unpublished_url=HOSTS.unpublished, published_url=HOSTS.published
    )
    doc, path = build_one(str(saved), out, options)
    assert asked == [DRIVE_ID]
    return doc, out / path


def test_a_gif_with_an_svg_line_publishes_the_svg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The GIF is only what the document's editors see, since Docs cannot place an SVG;
    the SVG is what every output shows, the GIF is never fetched,
    and the build says nothing about it."""
    doc, dest = build_animated(tmp_path, monkeypatch)
    assert [str(w) for w in doc.warnings] == []
    assert doc.image_files["io.gif"] == "boarding.svg"
    page = (dest / "report.html").read_text()
    assert '<img src="images/boarding.svg"' in page
    assert ".gif" not in page
    assert (
        "![A square sliding and a circle pulsing](images/boarding.svg)"
        in (dest / "report.md").read_text()
    )
    assert '"print/boarding.svg"' in (dest / "report.typ").read_text()
    # Recorded, so a build without the SVG still knows it moves.
    assert json.loads((dest / IMAGES_JSON).read_text())["io.gif"]["animated"] is True
