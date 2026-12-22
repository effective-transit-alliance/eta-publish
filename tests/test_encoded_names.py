"""A `Source:` name copied out of a URL, from the document to the files and the links to them."""

import json
from pathlib import Path

import pytest
from docs_json import drafted, field, image, para, serve_card
from paths import HOSTS
from PIL import Image as Pillow

from eta_publish.build import IMAGES_JSON, BuildOptions, build_one
from eta_publish.published import referenced


def test_a_character_a_source_name_percent_encoded_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`%2C` is a comma to its author: the file and the figure's id have the comma,
    and every link to either has `%2C`, as the URL the name was copied out of does.
    What a file name or an id cannot hold is still `_`, encoded or not,
    and so is a comma that was never encoded."""
    document = drafted(
        [
            para("Streetcars", "HEADING_2"),
            image("io.witt"),
            field("Source: Interior_of_a_Peter_Witt_streetcar_of_the_TTC%2C_showing_the_exit.jpg"),
            para("A Peter Witt streetcar."),
            field("Credit: TTC"),
            para("Its riders waited here."),
            image("io.platform"),
            field("Source: Platform, %231%20%28east%2Fwest%29.jpg"),
            para("A platform."),
            field("Credit: TTC"),
        ],
        objects={"io.witt": "A streetcar", "io.platform": "A platform"},
    )
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(document))
    out = tmp_path / "site"
    images = out / "reports" / "a-draft" / "images"
    images.mkdir(parents=True)
    # Under the names an earlier build gave them, since a saved response downloads nothing.
    for name in ("card", "witt", "platform"):
        Pillow.new("RGB", (1200, 628), "teal").save(images / f"{name}.jpg")
    (images.parent / IMAGES_JSON).write_text(
        json.dumps({f"io.{n}": {"file": f"{n}.jpg"} for n in ("card", "witt", "platform")})
    )
    serve_card(monkeypatch)
    options = BuildOptions(
        archive=False, unpublished_url=HOSTS.unpublished, published_url=HOSTS.published
    )
    doc, path = build_one(str(saved), out, options)
    dest = out / path

    assert [str(w) for w in doc.warnings] == []
    witt = "Interior_of_a_Peter_Witt_streetcar_of_the_TTC,_showing_the_exit"
    linked = witt.replace(",", "%2C")
    assert doc.image_files["io.witt"] == f"{witt}.jpg"
    assert doc.image_files["io.platform"] == "Platform__#1_(east_west).jpg"
    assert (images / f"{witt}.jpg").is_file()

    hosted = f"{HOSTS.unpublished}/reports/a-draft/"
    for output, base in (("report.html", ""), ("report.squarespace.html", hosted)):
        page = (dest / output).read_text()
        assert f'<figure id="{witt}"' in page
        assert f'href="#{linked}"' in page
        assert f'href="#/media/File:{linked}.jpg"' in page
        assert f'href="{base}images/{linked}.jpg"' in page
        # A `srcset` would end a URL at a bare comma.
        assert f"{base}images/web/{linked}-800w.avif 800w" in page
        assert f"images/{witt}" not in page
    # Every file the page links is one the build wrote.
    page = (dest / "report.html").read_text()
    pictures = {f for f in referenced(page, path, HOSTS.unpublished) if "/images/" in f}
    assert f"{path}/images/web/Platform__#1_(east_west)-1200w.avif" in pictures
    assert [f for f in sorted(pictures) if not (out / f).is_file()] == []

    assert f"](images/{linked}.jpg)" in (dest / "report.md").read_text()
    # The PDF opens the file by its own name, and links the lightbox by its URL.
    typst = (dest / "report.typ").read_text()
    assert f'"print/{witt}.jpg"' in typst
    assert f"#/media/File:{linked}.jpg" in typst
    assert (dest / "print" / f"{witt}.jpg").is_file()
