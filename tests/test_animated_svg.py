"""An animated SVG, placed in the document as a GIF with an `SVG:` line under it."""

import json
import subprocess
from pathlib import Path
from typing import cast

import pytest
from docs_json import drafted, field, image, para
from paths import FIXTURE, HOSTS
from PIL import Image as Pillow
from PIL import ImageSequence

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
    # The only GIF the page names is the one drawn from the SVG, offered in its lightbox
    # with the MP4 in place of the PNG a still SVG has, which would show it stopped.
    assert page.count(".gif") == 1
    links = (
        '<a href="{}images/boarding.svg" download>SVG</a> · '
        '<a href="{}images/web/boarding.gif" download>GIF</a> · '
        '<a href="{}images/web/boarding.mp4" download>MP4</a>'
    )
    assert f'"lightbox-download">Download: {links.format("", "", "")}</span>' in page
    hosted = f"{HOSTS.unpublished}/reports/a-draft/"
    squarespace = (dest / "report.squarespace.html").read_text()
    assert links.format(hosted, hosted, hosted) in squarespace
    assert not (dest / "images" / "web" / "boarding.png").exists()
    assert (
        "![A square sliding and a circle pulsing](images/boarding.svg)"
        in (dest / "report.md").read_text()
    )
    assert '"print/boarding.svg"' in (dest / "report.typ").read_text()
    # Recorded, so a build without the SVG still knows it moves.
    assert json.loads((dest / IMAGES_JSON).read_text())["io.gif"]["animated"] is True


@pytest.mark.usefixtures("empty_build_cache")
def test_an_animated_svg_is_drawn_as_a_gif_and_an_mp4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Chromium draws one whole loop, moving the SMIL square and fading the CSS circle,
    and `ffmpeg` encodes it as a GIF and an MP4 beside the page's copies;
    a rebuild of the same SVG links them from the cache rather than starting Chromium."""
    _, dest = build_animated(tmp_path, monkeypatch)
    web = dest / "images" / "web"
    with Pillow.open(web / "boarding.gif") as gif:
        frames = [frame.convert("RGB") for frame in ImageSequence.Iterator(gif)]
    # 1.5 s, where the 0.5 s square and the 0.75 s circle both come round, at 15 a second.
    assert (frames[0].size, len(frames)) == ((936, 624), 23)
    # Where the square is 0.2 s in, 7.8 pixels to the SVG's one, and the middle of the circle.
    square, circle = (655, 312), (468, 117)
    assert frames[0].getpixel(square) == (255, 255, 255)
    assert frames[3].getpixel(square) == (31, 78, 121)
    red, green, _ = cast(tuple[int, int, int], frames[0].getpixel(circle))
    assert red > 150 > green
    # 0.6 s in, the circle has faded most of the way to white.
    assert cast(tuple[int, int, int], frames[9].getpixel(circle))[1] > 150
    probed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_frames",
            "-show_entries",
            "stream=codec_name,width,height,nb_read_frames",
            "-of",
            "json",
            str(web / "boarding.mp4"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(probed.stdout)["streams"] == [
        {"codec_name": "h264", "width": 1080, "height": 720, "nb_read_frames": "45"}
    ]

    def no_browser() -> None:
        raise AssertionError("Chromium started for an SVG already drawn")

    monkeypatch.setattr("eta_publish.motion.async_playwright", no_browser)
    (tmp_path / "again").mkdir()
    _, again = build_animated(tmp_path / "again", monkeypatch)
    assert (again / "images" / "web" / "boarding.gif").read_bytes() == (
        web / "boarding.gif"
    ).read_bytes()
