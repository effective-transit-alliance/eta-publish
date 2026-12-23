"""Subway routes in brackets, `[7]`, as route bullets, from the document to every format."""

import re
import shutil
from pathlib import Path

import pytest
from docs_json import build, cites, drafted, field, footnote, image, link, para, rich, warned
from PIL import Image as Pillow
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
from pypdf.generic import Destination

from eta_publish.assets import read
from eta_publish.docs_json import JsonObject
from eta_publish.fonts import fonts
from eta_publish.nodes import Text
from eta_publish.parse import parse
from eta_publish.pdf import compile_pdf, install_template

needs_typst = pytest.mark.skipif(shutil.which("typst") is None, reason="typst is not installed")


def cell(text: str) -> JsonObject:
    return {"content": [rich(text + "\n")]}


def row(*cells: str) -> JsonObject:
    return {"tableCells": [cell(text) for text in cells]}


PUBLICATION = drafted(
    [
        para("The [7] to Flushing", "HEADING_1"),
        rich("Without a bullet, this line is as tall as any other."),
        rich("Take the [7], the [7X], or the [SIR], but a reminder[s] on the [8] is [sic]."),
        rich("Split ", ("[", {"bold": True}), "7", ("]", {"italic": True}), " by an edit."),
        rich("Bold ", ("take the [A] train", {"bold": True}), "."),
        rich("See ", ("the [G] timetable", link("https://example.org/a[7]")), "."),
        rich("The address is https://example.org/[7] as typed."),
        rich("Broadway has the [N][Q][R][W]", cites("a"), "."),
        rich("As ", ("The [7] to Flushing", {"italic": True}), " says."),
        image(),
        field("Source: [E]_train.jpg"),
        para("An [E] train at Court Sq"),
        {"table": {"tableRows": [row("Route", "Cars"), row("[L]", "8")]}},
    ],
    footnotes={"a": footnote("Not the [S].")},
    objects={"io.1": ""},
)


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    site, out = build(
        tmp_path_factory.mktemp("routes"), PUBLICATION, images={"io.1": {"file": "train.jpg"}}
    )
    assert not [warning for warning in warned(site) if "unfinished" in warning]
    (out / "print").mkdir(exist_ok=True)
    for name in ("images/train.jpg", "print/train.jpg", "images/card.png", "print/card.png"):
        Pillow.new("RGB", (60, 20)).save(out / name)
    return out


def test_markdown_says_each_route(built: Path) -> None:
    markdown = (built / "report.md").read_text()
    for line in (
        '## <a id="the-7-to-flushing"></a>The 7 to Flushing',
        r"Take the 7, the 7 express, or the SIR, but a reminder\[s\] on the \[8\] is \[sic\].",
        "Split 7 by an edit.",
        "Bold **take the A train**.",
        "See [the G timetable](<https://example.org/a[7]>)",
        r"The address is https://example.org/\[7\] as typed.",
        "Broadway has the N Q R W[^1].",
        "As [The 7 to Flushing](<#the-7-to-flushing>) says.",
        "![An E train at Court Sq](images/train.jpg)",
        r"<!-- Source: \[E\]\_train.jpg -->",
        "| L     | 8    |",
        "[^1]: Not the S.",
    ):
        assert line in markdown


@pytest.mark.parametrize("name", ["report.html", "report.squarespace.html"])
def test_a_page_draws_each_route_in_a_line_no_taller_than_the_rest(built: Path, name: str) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(color_scheme="dark", viewport={"width": 1200, "height": 900})
        # The stylesheet a published page links is this one once it is deployed.
        page.route("https://**", lambda route: route.abort())
        page.goto((built / name).as_uri())
        page.add_style_tag(content=read("publication.css"))
        lines: dict[str, float] = dict(
            page.eval_on_selector_all(
                ".eta-report p",
                "(ps) => ps.map((p) => [p.innerText, p.getBoundingClientRect().height])",
            )
        )
        bullets: list[list[str | float]] = list(
            page.eval_on_selector_all(
                ".eta-report p .route",
                """(bullets) => bullets.map((bullet) => {
                const style = getComputedStyle(bullet);
                const box = bullet.getBoundingClientRect();
                const shape = box.width / box.height;
                return [bullet.textContent, style.backgroundColor, style.color, shape];
            })""",
            )
        )
        link = page.locator(".eta-report a[href='https://example.org/a[7]']").first.inner_text()
        contents = page.locator(".toc a .route").all_text_contents()
        browser.close()
    plain = lines["Without a bullet, this line is as tall as any other."]
    said = "Take the 7, the 7 express, or the SIR, but a reminder[s] on the [8] is [sic]."
    assert lines[said] == lines["Bold take the A train."] == plain
    assert bullets[:3] == [
        ["7", "rgb(154, 56, 161)", "rgb(255, 255, 255)", 1],
        ["7 express", "rgb(154, 56, 161)", "rgb(255, 255, 255)", 1],
        ["SIR", "rgb(8, 23, 156)", "rgb(255, 255, 255)", 1],
    ]
    assert ["N", "rgb(246, 188, 38)", "rgb(0, 0, 0)", 1] in bullets
    assert link == "the G timetable"
    assert contents == ["7"]


def test_a_link_with_a_route_in_it_is_one_citation_of_its_source(built: Path) -> None:
    page = (built / "report.html").read_text()
    assert re.findall(r'id="(srcref1-\d+)"', page) == ["srcref1-1"]
    assert re.findall(r'href="#(srcref1-\d+)"', page) == ["srcref1-1"]


@needs_typst
def test_the_pdf_writes_each_route_as_text(built: Path) -> None:
    install_template(built)
    pdf = PdfReader(compile_pdf(built / "report.typ", fonts(offline=True)))
    text = " ".join(" ".join(page.extract_text() for page in pdf.pages).split())
    assert "Take the 7 , the 7 , or the SIR , but a reminder[s] on the [8] is [sic]." in text
    assert "Broadway has the N Q R W" in text
    assert "The 7 to Flushing" in [
        item.title for item in pdf.outline if isinstance(item, Destination)
    ]


def test_a_header_field_keeps_its_brackets() -> None:
    doc = parse(drafted([para("The [7]")], changes={"SEO Description": "Faster [7] trains."}))
    assert doc.meta["SEO Description"] == "Faster [7] trains."


def test_the_page_is_titled_with_what_a_bullet_in_the_headline_says() -> None:
    content = drafted([para("Text.")])
    for item in content["body"]["content"]:
        if item["paragraph"]["paragraphStyle"]["namedStyleType"] == "TITLE":
            item["paragraph"]["elements"][0]["textRun"]["content"] = "More [7X] Trains\n"
    doc = parse(content)
    assert doc.title == "More 7 express Trains"
    assert doc.headline == [
        Text("More "),
        Text("7 express", bullet="7X"),
        Text(" Trains"),
    ]
