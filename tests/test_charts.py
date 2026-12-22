"""A table drawn as a chart where the line under it says `Chart: bar` or `Chart: line`.

The tables are the three in Three Door Buses, as the document writes them.
"""

import json
from dataclasses import replace
from io import BytesIO
from math import radians, sin
from pathlib import Path
from typing import Any, Literal, override
from xml.etree import ElementTree

import pytest
import requests
from docs_json import cites, drafted, field, footnote, para, rich
from paths import HOST, HOSTS
from PIL import Image as Pillow
from playwright.sync_api import Route, sync_playwright

from eta_publish import branding
from eta_publish.assets import read
from eta_publish.branding import draw_svg
from eta_publish.build import IMAGES_JSON, BuildOptions, build_one
from eta_publish.charts import (
    CHARTS_KIND,
    FONT_SIZE,
    MIN_LABEL_SIZE,
    SERIES_COLORS,
    chart_svg,
    number,
)
from eta_publish.dark import LIGHTEST, LOGO_CLASS, with_dark_mode
from eta_publish.docs_json import JsonObject
from eta_publish.emit.base import Emitter
from eta_publish.emit.html import HtmlEmitter, publication_page
from eta_publish.emit.markdown import MarkdownEmitter
from eta_publish.emit.typst import TypstEmitter
from eta_publish.fetch import FetchFailed
from eta_publish.images import download, draw_charts, original_name, svg_description
from eta_publish.nodes import (
    Chart,
    ChartKind,
    Document,
    Paragraph,
    Plot,
    Reference,
    Series,
    Table,
    Unit,
    plain_text,
)
from eta_publish.parse import parse
from eta_publish.site import Publication, build_site
from eta_publish.squarespace import squarespace_page


def cell(text: str, bold: bool = False) -> JsonObject:
    run = {"textRun": {"content": text + "\n", "textStyle": {"bold": True} if bold else {}}}
    return {
        "content": [
            {"paragraph": {"paragraphStyle": {"namedStyleType": "NORMAL_TEXT"}, "elements": [run]}}
        ]
    }


def table(*rows: list[str], bold_header: bool = False) -> JsonObject:
    """A Docs table of these rows, the first in bold if `bold_header`."""
    return {
        "table": {
            "tableRows": [
                {"tableCells": [cell(text, bold=bold_header and not n) for text in row]}
                for n, row in enumerate(rows)
            ]
        }
    }


ACTIONS = table(
    ["Passenger Action", "Seconds per Passenger per Channel"],
    ["Boarding with offboard or no fare payment", "1.75"],
    ["Boarding with onboard contactless payment", "2.75"],
    ["Alighting (front door)", "2.5"],
    ["Alighting (center/rear door)", "1.75"],
    bold_header=True,
)

BUSIEST = table(
    ["Available Door Channels", "Proportion of passengers through busiest door channel", ""],
    ["", "Boarding", "Alighting"],
    ["2", "60%", "75%"],
    ["3", "45%", "45%"],
    ["4", "35%", "35%"],
    ["6", "25%", "25%"],
)


def combined(table: JsonObject, reaches: dict[str, tuple[int, int]]) -> JsonObject:
    """`table` with cells combined as Docs has them:
    `reaches` says how many columns and rows each takes, by what it says."""
    cells = [cell for row in table["table"]["tableRows"] for cell in row["tableCells"]]
    for cell in cells:
        text = cell["content"][0]["paragraph"]["elements"][0]["textRun"]["content"].strip()
        columns, rows = reaches.get(text, (1, 1))
        cell["tableCellStyle"] = {"columnSpan": columns, "rowSpan": rows}
    return table


BY_STOP = combined(
    table(
        ["Door channels", "Off-board fares", "", "Front boarding", ""],
        ["", "Separate stops", "Same stops", "Separate stops", "Same stops"],
        ["2", "2.36 s", "2.1 s", "4.06 s", "2.75 s"],
        ["8", "0.65 s", "0.53 s", "3.08 s", "1.38 s"],
    ),
    {"Door channels": (1, 2), "Off-board fares": (2, 1), "Front boarding": (2, 1)},
)
"""Its header in two rows, with cells combined across and down, as Three Door Buses' tables are."""

TIMES = table(
    ["Door channels", "Off-board fares", "All-door boarding, on-board tap", "Front boarding"],
    ["2", "2.36 s", "2.81 s", "4.06 s"],
    ["3", "1.58 s", "2.03 s", "3.54 s"],
    ["6", "0.88 s", "1.13 s", "3.19 s"],
    ["8", "0.65 s", "0.85 s", "3.08 s"],
)


def charted(*content: JsonObject) -> Document:
    return parse(drafted(list(content)))


SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def only_chart(doc: Document) -> Chart:
    [chart] = [block for block in doc.blocks if isinstance(block, Chart)]
    return chart


def chart_warnings(doc: Document) -> list[str]:
    return [str(w) for w in doc.warnings if "chart" in str(w).casefold() or "Chart" in str(w)]


def test_a_bar_chart_is_drawn_from_a_bold_headed_table() -> None:
    chart = only_chart(charted(ACTIONS, field("Chart: bar")))
    plot = chart.plot
    assert plot.kind is ChartKind.BAR
    assert plot.categories[0] == "Boarding with offboard or no fare payment"
    assert plot.series == (Series("Seconds per Passenger per Channel", (1.75, 2.75, 2.5, 1.75)),)
    assert plot.category_title == "Passenger Action"
    assert plot.value_title == "Seconds per Passenger per Channel"
    assert plot.xs is None
    assert chart.figure.image.alt == (
        "Bar chart of Seconds per Passenger per Channel for each Passenger Action."
    )


def test_a_stacked_bar_chart_keeps_its_kind_under_a_title() -> None:
    shares = table(["Route", "Announcements", "Quiet"], ["7", "25%", "75%"])
    doc = charted(
        shares,
        field("Chart: stacked bar"),
        field("Title: Announcements as a Percentage of Trip"),
    )
    chart = only_chart(doc)
    assert not chart_warnings(doc)
    assert chart.plot.kind is ChartKind.STACKED_BAR
    assert chart.plot.categories == ("7",)
    assert chart.plot.series == (Series("Announcements", (25,)), Series("Quiet", (75,)))
    assert "Stacked bar chart" in chart.figure.image.alt


RED = {"red": 0.8}
BLUE = {"red": 0.23921569, "green": 0.52156866, "blue": 0.7764706}


def shaded(table: JsonObject, *shades: JsonObject | None, row: int = 0) -> JsonObject:
    """`table` with the cells of a header row shaded, as Docs has them:
    the last ones, an `rgbColor` for each, or `None` for one with no shading."""
    cells = table["table"]["tableRows"][row]["tableCells"]
    for each, shade in zip(cells[-len(shades) :], shades, strict=True):
        background: JsonObject = {} if shade is None else {"color": {"rgbColor": shade}}
        each.setdefault("tableCellStyle", {})["backgroundColor"] = background
    return table


def painted(plot: Plot, *colors: str) -> list[int]:
    """How many shapes of the chart of `plot` are filled or stroked in each of `colors`."""
    root = ElementTree.fromstring(chart_svg(plot))
    styles = [element.get("style") or "" for element in root.iter()]
    return [sum(color in style for style in styles) for color in colors]


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize("kind", ["bar", "stacked bar", "column", "line"])
def test_a_shaded_header_cell_colors_its_series_and_its_legend(kind: str) -> None:
    def shares(*shades: JsonObject | None) -> Plot:
        rows = [["Route", "Announcements", "Quiet"], ["7", "25%", "75%"], ["A", "10%", "90%"]]
        return only_chart(charted(shaded(table(*rows), *shades), field(f"Chart: {kind}"))).plot

    first, second = SERIES_COLORS[:2]
    unshaded = painted(shares(None, None), first, second)
    # Each value's mark, and the legend's sample.
    assert min(unshaded) >= 2
    assert painted(shares(RED, BLUE), "#cc0000", "#3d85c6", first, second) == [*unshaded, 0, 0]
    # The one with no shading keeps its color.
    assert painted(shares(None, BLUE), first, "#3d85c6", second) == [*unshaded, 0]


def test_a_header_with_no_shading_or_a_white_one_draws_the_same_chart() -> None:
    def named(*shades: JsonObject | None) -> str:
        rows = table(["Route", "Announcements", "Quiet"], ["7", "25%", "75%"])
        doc = charted(shaded(rows, *shades), field("Chart: stacked bar"))
        return only_chart(doc).figure.image.filename

    plain = only_chart(
        charted(
            table(["Route", "Announcements", "Quiet"], ["7", "25%", "75%"]),
            field("Chart: stacked bar"),
        )
    )
    white = {"red": 1, "green": 1, "blue": 1}
    assert named(None, white) == plain.figure.image.filename
    assert named(None, RED) != plain.figure.image.filename


def test_the_cell_that_names_a_series_is_the_one_whose_shading_counts() -> None:
    """Not the cell spanning every series above it, nor a cell of values."""
    rows = table(["Channels", "Share", ""], ["", "Boarding", "Alighting"], ["2", "60%", "75%"])
    shaded(rows, BLUE, BLUE, BLUE)
    shaded(rows, RED, None, row=1)
    shaded(rows, BLUE, BLUE, row=2)
    plot = only_chart(charted(rows, field("Chart: column"))).plot
    assert [series.color for series in plot.series] == ["#cc0000", ""]


def icon(color: str) -> bytes:
    """An SVG of a disk of `color` on a transparent background, wider than it is tall."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200">'
        f'<circle cx="150" cy="100" r="100" fill="{color}"/></svg>'
    ).encode()


def png() -> bytes:
    """What Docs has of any picture."""
    out = BytesIO()
    Pillow.new("RGBA", (3, 2), "green").save(out, "PNG")
    return out.getvalue()


def pictured(table: JsonObject, *object_ids: str) -> JsonObject:
    """`table` with a picture before the name in each of the last cells of its first row,
    one for each of `object_ids`, or none where it is empty, each linking its SVG."""
    cells = table["table"]["tableRows"][0]["tableCells"]
    for each, object_id in zip(cells[-len(object_ids) :], object_ids, strict=True):
        if object_id:
            elements = each["content"][0]["paragraph"]["elements"]
            link = {"link": {"url": f"https://svgs.invalid/{object_id}.svg"}}
            elements.insert(
                0, {"inlineObjectElement": {"inlineObjectId": object_id, "textStyle": link}}
            )
    return table


class Pictures(requests.Session):
    """Serves each linked SVG what it is given for it, or else a white icon,
    and a PNG for each inline object."""

    def __init__(self, **pictures: bytes) -> None:
        super().__init__()
        self.pictures = pictures

    @override
    def get(self, url: str | bytes, **kwargs: Any) -> requests.Response:
        response = requests.Response()
        response.status_code = 200
        name = str(url).rpartition("/")[2]
        if name.endswith(".svg"):
            response._content = self.pictures.get(name.removesuffix(".svg"), icon("white"))
            response.headers["content-type"] = "image/svg+xml"
        else:
            response._content = png()
            response.headers["content-type"] = "image/png"
        return response


def with_pictures(*content: JsonObject, objects: tuple[str, ...], uris: bool = True) -> JsonObject:
    """The response for `content` with `objects` in it, none with alt text,
    each picture with somewhere to download it from if `uris`."""
    response = drafted(list(content), objects=dict.fromkeys(objects, ""))
    if uris:
        for object_id, inline in response["inlineObjects"].items():
            embedded = inline["inlineObjectProperties"]["embeddedObject"]
            embedded["imageProperties"]["contentUri"] = f"https://pictures.invalid/{object_id}"
    return response


def announcements(*, uris: bool = True, kind: str = "stacked bar") -> JsonObject:
    """The 7's announcements, red and blue, with a picture beside each name."""
    shares = table(["Route", "Announcements", "Quiet"], ["7", "25%", "75%"])
    return with_pictures(
        pictured(shaded(shares, RED, BLUE), "ear", "mute"),
        field(f"Chart: {kind}"),
        field("Title: Announcements on the 7"),
        objects=("ear", "mute"),
        uris=uris,
    )


def across(root: ElementTree.Element, color: str) -> tuple[float, float]:
    """Where the first shape filled in `color` starts and ends across the chart."""
    path = next(e for e in root.iter() if (e.get("style") or "") == f"fill: {color}")
    xs = [float(part) for part in path.attrib["d"].split() if part not in "MLzQC"][::2]
    return min(xs), max(xs)


def picture_middles(root: ElementTree.Element) -> list[float]:
    """The middle of each picture across the chart, in order, each of which is an SVG."""
    images = list(root.iter(f"{{{SVG_NAMESPACE}}}image"))
    assert all(image.attrib["href"].startswith("data:image/svg+xml;") for image in images)
    return [float(i.attrib["x"]) + float(i.attrib["width"]) / 2 for i in images]


@pytest.mark.usefixtures("empty_build_cache")
def test_a_picture_in_a_header_cell_is_drawn_on_its_series_bars(tmp_path: Path) -> None:
    doc = parse(announcements())
    chart = only_chart(doc)
    assert [s.name for s in chart.plot.series] == ["Announcements", "Quiet"]
    session = Pictures(ear=icon("white"), mute=icon("white"))
    drawn = download(doc, tmp_path, session=session)[chart.figure.image.object_id]
    # The chart is the one figure: neither picture is one, or is warned about as one.
    assert [figure.image for figure in doc.figures] == [chart.figure.image]
    assert not [w for w in doc.warnings if "ear" in str(w) or "mute" in str(w)]
    root = ElementTree.fromstring(drawn.read_bytes())
    middles = picture_middles(root)
    bars = [across(root, "#cc0000"), across(root, "#3d85c6")]
    assert middles == pytest.approx([(start + end) / 2 for start, end in bars], abs=0.5)

    # A saved response has no URIs, and draws the same chart from the files.
    offline = parse(announcements(uris=False))
    again = download(offline, tmp_path, offline=True)[chart.figure.image.object_id]
    assert again.read_bytes() == drawn.read_bytes()


def in_drive(document: JsonObject) -> JsonObject:
    """`document` with each picture in a header cell linking an SVG in Drive."""
    [shares] = [item for item in document["body"]["content"] if "table" in item]
    for each in shares["table"]["tableRows"][0]["tableCells"][1:]:
        picture = each["content"][0]["paragraph"]["elements"][0]["inlineObjectElement"]
        url = f"https://drive.google.com/file/d/{picture['inlineObjectId']}/view?usp=drivesdk"
        picture["textStyle"]["link"]["url"] = url
    return document


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize(
    "names", [{"ear": "ears.svg", "mute": "mute.svg"}, {"ear": "icon.svg", "mute": "icon.svg"}, {}]
)
def test_a_picture_in_drive_is_named_as_drive_names_it_in_every_build(
    names: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its link ends in `view`, as every Drive file's does, so does not say.

    Two with one name, or that Drive does not answer for, are still two files.
    """

    def name(file_id: str) -> str:
        if file_id not in names:
            raise FetchFailed("Drive is down")
        return names[file_id]

    def unasked(file_id: str) -> str:
        raise AssertionError(f"asked Drive about {file_id}")

    files = {"ear": icon("white"), "mute": icon("yellow")}
    monkeypatch.setattr("eta_publish.images.download_drive_file", files.__getitem__)
    monkeypatch.setattr("eta_publish.images._session", Pictures)
    monkeypatch.setattr("eta_publish.build.drive_file_name", name)
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(in_drive(announcements())))
    options = BuildOptions(
        archive=False, unpublished_url=HOSTS.unpublished, published_url=HOSTS.published
    )
    out = tmp_path / "site"
    _, path = build_one(str(saved), out, options)
    index = (out / path / IMAGES_JSON).read_bytes()
    recorded = json.loads(index)
    published = {each: recorded[each]["file"] for each in files}
    if len(set(names.values())) == len(files):
        assert published == names
    assert len(set(published.values())) == len(files)
    for each, color in {"ear": "white", "mute": "yellow"}.items():
        assert color in (out / path / "images" / published[each]).read_text()

    monkeypatch.setattr("eta_publish.build.drive_file_name", unasked)
    doc, _ = build_one(str(out / path / "doc.json"), out, replace(options, offline=True))
    assert (out / path / IMAGES_JSON).read_bytes() == index
    assert {each: doc.image_files[each] for each in files} == published


@pytest.mark.usefixtures("empty_build_cache")
def test_a_replaced_picture_draws_the_chart_again(tmp_path: Path) -> None:
    """Its address stays the same, so only the file says it is another."""

    def drawn(ear: bytes) -> bytes:
        doc = parse(announcements())
        session = Pictures(ear=ear, mute=icon("white"))
        written = download(doc, tmp_path, session=session)
        return written[only_chart(doc).figure.image.object_id].read_bytes()

    assert drawn(icon("white")) != drawn(icon("yellow"))


def test_a_picture_that_links_no_svg_is_not_drawn_with_a_warning(tmp_path: Path) -> None:
    document = announcements()
    [shares] = [item for item in document["body"]["content"] if "table" in item]
    ear = shares["table"]["tableRows"][0]["tableCells"][1]["content"][0]["paragraph"]["elements"][0]
    del ear["inlineObjectElement"]["textStyle"]
    doc = parse(document)
    chart = only_chart(doc).figure.image.object_id
    drawn = download(doc, tmp_path, session=Pictures())[chart]
    assert len(picture_middles(ElementTree.fromstring(drawn.read_bytes()))) == 1
    assert [str(w) for w in doc.warnings if "in the header of" in str(w)] == [
        "a picture in the header of the table headed `Route | Announcements | Quiet` is not drawn "
        "on its chart, since it links no SVG; link the picture to the SVG it is a copy of"
    ]


@pytest.mark.usefixtures("empty_build_cache")
def test_a_picture_too_close_to_its_bars_color_is_drawn_on_a_circle(tmp_path: Path) -> None:
    def backed(ear: str) -> int:
        doc = parse(announcements())
        session = Pictures(ear=icon(ear), mute=icon("white"))
        written = download(doc, tmp_path, session=session)
        return written[only_chart(doc).figure.image.object_id].read_text().count("fill: #fffff0")

    assert backed("white") == 0
    assert backed("#aa0000") == 1


@pytest.mark.parametrize("kind", ["bar", "column", "line"])
def test_a_picture_on_another_kind_of_chart_is_not_drawn_with_a_warning(kind: str) -> None:
    doc = parse(announcements(kind=kind))
    chart = only_chart(doc)
    assert [s.name for s in chart.plot.series] == ["Announcements", "Quiet"]
    assert {image.object_id for image in doc.images} == {"io.card", chart.figure.image.object_id}
    warning = (
        "a picture in the header of the table headed `Route | Announcements | Quiet` is not drawn; "
        "only a `Chart: stacked bar` draws them, one for each series, "
        "from the cell that names the series"
    )
    assert [str(w) for w in doc.warnings if "in the header of" in str(w)] == [warning, warning]


def test_a_picture_in_a_table_with_no_chart_line_is_a_figure() -> None:
    shares = pictured(table(["Route", "Quiet"], ["7", "75%"]), "mute")
    doc = parse(with_pictures(shares, para("Prose."), objects=("mute",)))
    assert [figure.image.object_id for figure in doc.figures] == ["mute"]


def test_a_picture_on_a_chart_is_not_published_as_a_figure(tmp_path: Path) -> None:
    """Built offline, from the picture the last download wrote and recorded."""
    publication = Publication(
        url="https://docs.google.com/document/d/abc/edit?tab=t.1",
        name="A Draft About Tunnels",
        tab="",
    )
    written = tmp_path / "site" / "reports" / "a-draft"
    (written / "images").mkdir(parents=True)
    saved = announcements(uris=False)
    (written / "doc.json").write_text(
        json.dumps({**saved, "documentId": "abc", "tabId": "t.1", "suggestions": "rejected"})
    )
    index: dict[str, dict[str, str]] = {}
    for image in parse(saved).images:
        if image.plot is None:
            name = image.vector.filename if image.vector else f"{image.filename}.png"
            index[image.object_id] = {"file": name}
            file = written / "images" / (original_name(image) or name)
            file.parent.mkdir(exist_ok=True)
            file.write_bytes(icon("white") if image.vector else png())
    assert sorted(index) == ["ear", "io.card", "mute"]
    (written / "images.json").write_text(json.dumps(index))
    site = build_site(
        [publication],
        tmp_path / "site",
        BuildOptions(
            images=False,
            offline=True,
            comments=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert [failed.error for failed in site.failed] == []
    [chart] = (tmp_path / "site").rglob("Announcements_on_the_7.svg")
    assert chart.read_text().count("<image") == 2
    pages = [
        page.read_text() for end in ("html", "md", "typ") for page in written.rglob(f"*.{end}")
    ]
    assert any("Announcements_on_the_7.svg" in page for page in pages)
    assert not [page for page in pages for name in ("ear", "mute") if index[name]["file"] in page]


@pytest.mark.parametrize(
    "row",
    [
        ["7", "20%", "75%"],
        ["7", "-5%", "105%"],
        ["7", "25", "75"],
        ["7", "", "100%"],
    ],
)
def test_invalid_stacked_bar_keeps_the_table(row: list[str]) -> None:
    shares = table(["Route", "Announcements", "Quiet"], row)
    doc = charted(shares, field("Chart: stacked bar"))
    assert isinstance(doc.blocks[0], Table)
    assert "cannot be drawn" in chart_warnings(doc)[0]


@pytest.mark.parametrize("kind", ["stacked bar", "bar", "column", "line"])
def test_a_route_in_a_chart_label_is_drawn_as_its_bullet(kind: str) -> None:
    shares = table(
        ["Route", "Announcements", "Quiet on the [SIR]"],
        ["[7]", "25%", "75%"],
        ["[7X]", "45%", "55%"],
        ["[N] to Astoria", "50%", "50%"],
    )
    doc = charted(shares, field(f"Chart: {kind}"), field("Title: Quiet on the [7]"))
    chart = only_chart(doc)
    assert not chart_warnings(doc)
    assert chart.figure.image.alt.startswith("Quiet on the 7: ")
    assert "Announcements and Quiet on the SIR" in chart.figure.image.alt
    svg = chart_svg(chart.plot)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        # As the page shows it, to a reader in the dark.
        page = browser.new_page(color_scheme="dark")
        page.set_content(with_dark_mode(svg, svg).decode())
        page.evaluate("document.fonts.ready")
        # What each bullet says, its colors, and how far its letters are from its middle.
        bullets: list[tuple[str, str, str, float]] = [
            (said, color, letters, off)
            for said, color, letters, off in page.eval_on_selector_all(
                "svg :is(circle, polygon)",
                """(shapes) => shapes.map((shape) => {
                    const text = shape.nextElementSibling;
                    const [a, b] = [shape, text].map((e) => e.getBoundingClientRect());
                    const off = Math.abs(a.x + a.width / 2 - b.x - b.width / 2);
                    return [
                        `${shape.tagName} ${text.textContent}`,
                        getComputedStyle(shape).fill,
                        getComputedStyle(text).fill,
                        off,
                    ];
                })""",
            )
        ]
        texts = page.locator("svg text").all_text_contents()
        browser.close()
    assert sorted(bullet[:3] for bullet in bullets) == [
        ("circle 7", "rgb(154, 56, 161)", "rgb(255, 255, 255)"),
        ("circle N", "rgb(246, 188, 38)", "rgb(0, 0, 11)"),
        ("circle SIR", "rgb(8, 23, 156)", "rgb(255, 255, 255)"),
        ("polygon 7", "rgb(154, 56, 161)", "rgb(255, 255, 255)"),
    ]
    # Within the pixel that Chrome rounds the box of a text to.
    assert max(bullet[3] for bullet in bullets) < 1
    assert {"to Astoria", "Quiet on the", "Quiet on the 7"} <= set(texts)


def test_a_line_chart_places_its_x_values_by_value() -> None:
    """2, 3, 6, and 8 door channels are not evenly spaced,
    and the chart does not pretend they are."""
    plot = only_chart(charted(TIMES, field("Chart: line"))).plot
    assert plot.kind is ChartKind.LINE
    assert plot.xs == (2.0, 3.0, 6.0, 8.0)
    assert [s.name for s in plot.series] == [
        "Off-board fares",
        "All-door boarding, on-board tap",
        "Front boarding",
    ]
    assert plot.series[0].values == (2.36, 1.58, 0.88, 0.65)
    assert plot.unit == Unit("s", spaced=True)
    assert plot.value_title == ""


def test_a_line_chart_of_words_places_them_evenly() -> None:
    words = table(["Year", "Riders"], ["Before", "10"], ["After", "12"])
    plot = only_chart(charted(words, field("Chart: line"))).plot
    assert plot.xs is None
    assert plot.categories == ("Before", "After")


def test_a_second_header_row_names_the_series_under_the_header_spanning_them() -> None:
    plot = only_chart(charted(BUSIEST, field("Chart: line"))).plot
    assert [s.name for s in plot.series] == ["Boarding", "Alighting"]
    assert plot.value_title == "Proportion of passengers through busiest door channel"
    assert plot.category_title == "Available Door Channels"
    assert plot.categories == ("2", "3", "4", "6")
    assert plot.series[1].values == (75.0, 45.0, 35.0, 25.0)
    assert plot.unit == Unit("%")


@pytest.mark.parametrize(
    ("written", "read"),
    [
        ("60%", (60.0, Unit("%"))),
        ("2.36 s", (2.36, Unit("s", spaced=True))),
        ("1,250", (1250.0, Unit(grouped=True))),
        ("$1,500,000", (1500000.0, Unit("$", before=True, grouped=True))),
        ("-$5", (-5.0, Unit("$", before=True))),
        ("€ 12.50", (12.5, Unit("€", spaced=True, before=True))),
        ("-0.5", (-0.5, Unit())),
        ("12 %", (12.0, Unit("%", spaced=True))),
        ("about 5", None),
        ("nan", None),
        ("1_000", None),
        ("", None),
    ],
)
def test_a_cell_is_read_as_a_number_and_its_unit(
    written: str, read: tuple[float, Unit] | None
) -> None:
    assert number(written) == read


def test_a_unit_is_written_back_on_the_axis() -> None:
    assert Unit("%").written(60) == "60%"
    assert Unit("s", spaced=True).written(2.5) == "2.5 s"
    assert Unit().written(3) == "3"


@pytest.mark.usefixtures("empty_build_cache")
def test_a_chart_of_dollars_is_labeled_in_dollars() -> None:
    """Read past the `$` and the commas, and written back with both,
    the commas on `$900` too, since it is in the same unit as `$1,500,000`:
    not `1.5e+06`, nor `900` beside `$1,500,000`."""
    costs = table(["Bus", "Cost"], ["Diesel", "$900"], ["Battery", "$1,500,000"])
    plot = only_chart(charted(costs, field("Chart: bar"))).plot
    assert plot.series[0].values == (900.0, 1500000.0)
    texts = ElementTree.fromstring(chart_svg(plot)).iter(f"{{{SVG_NAMESPACE}}}text")
    written = [text.text or "" for text in texts]
    assert {"$900", "$1,500,000", "$0", "$1,000,000"} <= set(written)
    assert not [text for text in written if "e+" in text]


def test_a_table_with_no_chart_line_is_the_table_it_was() -> None:
    doc = charted(ACTIONS, para("After the table."))
    assert isinstance(doc.blocks[0], Table)
    assert not any(isinstance(block, Chart) for block in doc.blocks)
    assert not chart_warnings(doc)


def test_a_chart_line_is_not_published() -> None:
    doc = charted(ACTIONS, field("Chart: bar"), para("After the table."))
    assert isinstance(doc.blocks[0], Chart)
    [after] = doc.blocks[1:]
    assert isinstance(after, Paragraph)
    assert plain_text(after.content) == "After the table."


def test_combined_cells_are_one_cell_where_the_format_has_them() -> None:
    """Markdown has no such cell, so it keeps the empty ones that are covered."""
    doc = charted(BY_STOP)
    page = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    heads = page[page.index("<table>") : page.index(">2.36 s<")]
    assert heads.count("<td") == 9
    assert heads.count('<td rowspan="2">') == 1
    assert heads.count('<td colspan="2">') == 2
    typst = TypstEmitter(site_url=HOST).emit(doc)
    assert "  table.cell(rowspan: 2)[Door channels],\n  table.cell(colspan: 2)[Off-board" in typst
    assert "[Front boarding],\n  [Separate stops],\n  [Same stops]," in typst
    markdown = MarkdownEmitter().emit(doc)
    assert "| Door channels | Off-board fares |  | Front boarding |  |" in markdown


def test_a_header_cell_combined_over_some_of_the_series_is_part_of_their_names() -> None:
    """As over every series it is what the values are, and titles their axis.
    Named by the second row alone, the two pairs here would be one pair of names twice."""
    plot = only_chart(charted(BY_STOP, field("Chart: line"))).plot
    assert [series.name for series in plot.series] == [
        "Off-board fares: Separate stops",
        "Off-board fares: Same stops",
        "Front boarding: Separate stops",
        "Front boarding: Same stops",
    ]
    assert plot.value_title == ""
    assert plot.category_title == "Door channels"
    over_all = "Proportion of passengers"
    shares = table(["Doors", over_all, ""], ["", "Boarding", "Alighting"], ["2", "60%", "75%"])
    combined(shares, {"Doors": (1, 2), over_all: (2, 1)})
    plot = only_chart(charted(shares, field("Chart: line"))).plot
    assert [series.name for series in plot.series] == ["Boarding", "Alighting"]
    assert plot.value_title == over_all


def test_a_chart_kind_this_does_not_draw_is_warned_about_and_left_a_table() -> None:
    doc = charted(ACTIONS, field("Chart: pie"))
    assert isinstance(doc.blocks[0], Table)
    [warning] = chart_warnings(doc)
    assert warning == (
        "the `Chart: pie` line under the table headed "
        "`Passenger Action | Seconds per Passenger per Channel` names no chart this draws, "
        "so it is published as a table; write `Chart: bar`, `Chart: stacked bar`, "
        "`Chart: column`, or `Chart: line`"
    )


def test_a_cell_that_is_not_a_number_is_warned_about_and_left_a_table() -> None:
    doc = charted(table(["Year", "Riders"], ["2024", "about 5"]), field("Chart: line"))
    assert isinstance(doc.blocks[0], Table)
    [warning] = chart_warnings(doc)
    assert warning == (
        "the table headed `Year | Riders` cannot be drawn as a chart, "
        "so it is published as a table: the table has `about 5` in it, which is not a number; "
        "write every cell after the first column as one, like `60%` or `2.36 s`"
    )


def test_numbers_in_different_units_are_warned_about_and_left_a_table() -> None:
    doc = charted(table(["Year", "Share", "Time"], ["2024", "5%", "2 s"]), field("Chart: bar"))
    assert isinstance(doc.blocks[0], Table)
    [warning] = chart_warnings(doc)
    assert "written with different units, `%, s`" in warning


def test_a_chart_line_under_no_table_is_dropped_with_a_warning() -> None:
    doc = charted(para("Prose."), field("Chart: bar"))
    [prose] = doc.blocks
    assert isinstance(prose, Paragraph)
    assert plain_text(prose.content) == "Prose."
    [warning] = chart_warnings(doc)
    assert warning == "`Chart:` line not directly under a table, dropped: `Chart: bar`"


def test_an_unchanged_table_names_the_same_file() -> None:
    """Named by what it is drawn from, so a rebuild publishes it at the same URL."""
    first = only_chart(charted(ACTIONS, field("Chart: bar"))).figure.image.filename
    again = only_chart(charted(ACTIONS, field("Chart: bar"))).figure.image.filename
    other = only_chart(charted(ACTIONS, field("Chart: line"))).figure.image.filename
    assert first == again
    assert first.startswith("chart-")
    assert other != first


EMITTERS = [
    pytest.param(HtmlEmitter(inline_css=False, site_url=HOST), id="html"),
    pytest.param(MarkdownEmitter(), id="markdown"),
    pytest.param(TypstEmitter(site_url=HOST), id="typst"),
]


@pytest.mark.parametrize("emitter", EMITTERS)
def test_every_format_shows_the_chart_then_its_table(emitter: Emitter) -> None:
    doc = charted(ACTIONS, field("Chart: bar"))
    image = only_chart(doc).figure.image
    doc.image_files[image.object_id] = f"{image.filename}.svg"
    out = emitter.emit(doc)
    picture = out.index(f"{image.filename}.svg")
    assert image.alt in out
    assert out.index("Boarding with onboard contactless payment", picture) > picture


def test_the_page_closes_the_table_under_the_chart() -> None:
    doc = charted(ACTIONS, field("Chart: bar"))
    image = only_chart(doc).figure.image
    doc.image_files[image.object_id] = f"{image.filename}.svg"
    out = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    details = out.index('<details class="chart-data"><summary>Data Table</summary>')
    assert out.index(f'<figure id="{image.filename}"') < details
    assert out.index("<table>", details) > details
    assert "<details open" not in out


def test_a_chart_is_drawn_the_same_every_time(empty_build_cache: Path) -> None:
    """Byte for byte, so a rebuild changes nothing: no date, and ids from a constant salt."""
    plot = only_chart(charted(BUSIEST, field("Chart: line"))).plot
    first = chart_svg(plot)
    for kept in (empty_build_cache / CHARTS_KIND).glob("*.svg"):
        kept.unlink()
    assert chart_svg(plot) == first
    svg = first.decode()
    assert "<dc:date>" not in svg
    assert "font-family: 'Yaldevi'" in svg
    assert "@font-face{font-family:Yaldevi;src:url(data:font/woff2;base64," in svg
    assert ">Boarding</text>" in svg
    assert svg_description(first) == plot.description


@pytest.mark.usefixtures("empty_build_cache")
def test_a_line_chart_labels_the_x_values_between_its_rows_evenly() -> None:
    """4, 5, and 7 door channels have no row, but are labeled where they fall,
    as the values axis labels values no cell holds."""
    plot = only_chart(charted(TIMES, field("Chart: line"))).plot
    texts = ElementTree.fromstring(chart_svg(plot)).iter(f"{{{SVG_NAMESPACE}}}text")
    rows: dict[str | None, list[str | None]] = {}
    for text in texts:
        rows.setdefault(text.get("y"), []).append(text.text)
    assert ["2", "3", "4", "5", "6", "7", "8"] in rows.values()


@pytest.mark.usefixtures("empty_build_cache")
def test_two_lines_that_are_one_are_both_seen() -> None:
    """Three Door Buses' boarding and alighting shares are the same from 3 channels on,
    where only the last drawn was seen."""
    plot = only_chart(charted(BUSIEST, field("Chart: line"))).plot
    drawn = draw_svg(chart_svg(plot).decode())
    # Between the last two values, under the legend, where the two lines are all there is.
    width, height = drawn.size
    raw = drawn.crop((width * 2 // 3, height // 2, width * 9 // 10, height)).tobytes()
    colors = {f"#{raw[at : at + 3].hex()}" for at in range(0, len(raw), 4)}
    assert set(SERIES_COLORS) & colors == set(SERIES_COLORS[:2])


@pytest.mark.usefixtures("empty_build_cache")
def test_series_that_are_a_grid_have_a_legend_that_is_one() -> None:
    """A row for each group, in its color, and a column for each name, centered over its lines,
    rather than each of the pairs listed as if it had nothing to do with the rest."""
    plot = only_chart(charted(BY_STOP, field("Chart: line"))).plot
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_content(chart_svg(plot).decode())
        page.evaluate("document.fonts.ready")
        # Where the middle of each text and each series' line is, by what it says or its color.
        middles = """(elements) => elements.map((element) => {
            const box = element.getBoundingClientRect();
            const said = element.style.stroke || element.textContent;
            return [said, box.x + box.width / 2, box.y + box.height / 2];
        })"""
        texts = {said: (x, y) for said, x, y in page.eval_on_selector_all("svg text", middles)}
        lines = page.eval_on_selector_all("svg path[style*='stroke-width: 2']", middles)
        browser.close()
    fares = ["Off-board fares", "Front boarding"]
    stops = ["Separate stops", "Same stops"]
    under = max(texts[fare][1] for fare in fares) + 10
    samples = sorted((y, x, color) for color, x, y in lines if y < under)
    cells = [(fare, stop) for fare in fares for stop in stops]
    for (y, x, _), (fare, stop) in zip(samples, cells, strict=True):
        assert y == pytest.approx(texts[fare][1], abs=3)
        assert x == pytest.approx(texts[stop][0], abs=1)
    colors = [color for _, _, color in samples]
    assert colors[0] == colors[1] != colors[2] == colors[3]


@pytest.mark.usefixtures("empty_build_cache")
def test_a_grid_too_wide_for_the_chart_is_listed() -> None:
    long = "Off-board fares, paid at a machine on the sidewalk before the bus comes"
    wide = combined(
        table(
            ["Door channels", long, "", "Front boarding", ""],
            ["", "Separate stops", "Same stops", "Separate stops", "Same stops"],
            ["2", "2.36 s", "2.1 s", "4.06 s", "2.75 s"],
        ),
        {"Door channels": (1, 2), long: (2, 1), "Front boarding": (2, 1)},
    )
    svg = chart_svg(only_chart(charted(wide, field("Chart: line"))).plot).decode()
    assert "Front boarding: Same stops" in svg


@pytest.mark.usefixtures("empty_build_cache")
def test_a_column_chart_stands_its_categories_along_the_bottom() -> None:
    """Upright, unlike a bar chart: its categories in one row, left to right."""
    costs = table(
        ["Fuel Type", "Europe", "North America"],
        ["BEB", "$1,000,000", "$1,400,000"],
        ["CNG", "$500,000", "$900,000"],
        ["Diesel", "$400,000", ""],
    )
    plot = only_chart(charted(costs, field("Chart: column"))).plot
    assert plot.kind is ChartKind.COLUMN
    texts = list(ElementTree.fromstring(chart_svg(plot)).iter(f"{{{SVG_NAMESPACE}}}text"))
    rows: dict[str | None, list[str | None]] = {}
    for text in texts:
        rows.setdefault(text.get("y"), []).append(text.text)
    assert ["BEB", "CNG", "Diesel"] in rows.values()


CITIES = [
    "Prague", "Berlin", "Lisbon", "Barcelona", "Porto", "Bologna", "Nuremberg", "Oslo", "Zurich",
    "Linz", "Vienna", "Graz", "Turin", "Genoa", "Milan", "Helsinki", "Palermo", "Rome", "Naples",
    "Salzburg", "Stockholm", "Warsaw", "Québec City", "Montréal", "Chicago", "San Francisco",
    "Calgary", "The Hague", "Washington", "Boston", "Edmonton", "Lyon", "Bari", "Paris",
    "Portland", "Seattle", "Tokyo", "Atlanta", "Amsterdam", "Philadelphia",
    "New York (MetroCard Monthly)", "Vancouver", "Toronto", "New York", "London",
]  # fmt: skip
"""The 45 cities Monthly Passes compares, in its chart's order."""


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize(("cities", "smaller"), [(CITIES[:15], False), (CITIES, True)])
def test_crowded_categories_are_all_kept_slanted_and_apart(
    cities: list[str], smaller: bool
) -> None:
    """Too many to fit side by side, every one is still labeled, slanted to read up to the right,
    each line of text far enough from the next not to run into it:
    15 cities fit slanted as they are, and Monthly Passes' 45 only set smaller."""
    rows = [["City", "Pass Ratio"]] + [[city, str(12 + at)] for at, city in enumerate(cities)]
    plot = only_chart(charted(table(*rows), field("Chart: column"))).plot
    labels = [
        text
        for text in ElementTree.fromstring(chart_svg(plot)).iter(f"{{{SVG_NAMESPACE}}}text")
        if text.text in cities
    ]
    assert [text.text for text in labels] == cities
    assert {text.get("transform", "").split()[0] for text in labels} == {"rotate(-45"}
    [size] = {
        float(text.get("style", "").partition("font-size: ")[2].partition("px")[0])
        for text in labels
    }
    assert (size < FONT_SIZE) is smaller
    assert size >= MIN_LABEL_SIZE
    # Parallel at 45°, each line is as far from the next as the evenly spaced ticks are apart
    # times sin 45°, which must at least clear one line of text, a font size tall.
    xs = [float(text.get("x", "")) for text in labels]
    apart = (xs[-1] - xs[0]) / (len(xs) - 1) * sin(radians(45))
    assert apart >= size


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize("kind", ["bar", "column", "line"])
def test_nothing_in_a_chart_runs_past_its_edge(kind: str) -> None:
    """However long its names are: Three Door Buses' boarding times chart had a legend of six
    in one row, wider than the chart, which cut the names off and squeezed the plot to half."""
    names = [
        f"{fares}, with the bus and the streetcar each at {stops} as they are on Broadway today"
        for fares in ("Off-board fares", "All-door boarding and on-board tap", "Front boarding")
        for stops in ("separate stops", "the same stops")
    ]
    channel = "Door channels of the bus and the streetcar, counting each of the doors that is open"
    times = table(
        [channel, *names],
        ["2", "2.36 s", "2.1 s", "2.81 s", "2.75 s", "4.06 s", "2.75 s"],
        ["8", "0.65 s", "0.53 s", "0.85 s", "0.83 s", "3.08 s", "1.38 s"],
    )
    plot = only_chart(charted(times, field(f"Chart: {kind}"), field(f"Title: {channel}"))).plot
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_content(chart_svg(plot).decode())
        page.evaluate("document.fonts.ready")
        # The names of what is outside the chart, and how much of its width the plot's axis takes.
        outside, across = page.evaluate(
            """() => {
                const svg = document.querySelector("svg");
                const chart = svg.getBoundingClientRect();
                const outside = [...svg.querySelectorAll("text")].filter((text) => {
                    const box = text.getBoundingClientRect();
                    return box.left < chart.left || box.right > chart.right
                        || box.top < chart.top || box.bottom > chart.bottom;
                });
                const axis = svg.querySelector("#patch_2").getBoundingClientRect();
                return [outside.map((text) => text.textContent), axis.width / chart.width];
            }"""
        )
        browser.close()
    assert outside == []
    assert across > 0.6


def test_a_charts_table_is_as_wide_as_its_values() -> None:
    """A header wraps to its column, one or several, rather than widening it:
    each column is its values' width, or its header's longest word if that is wider."""
    long = "Proportion of passengers through the busiest of the door channels"
    shares = table(["Doors", long, ""], ["", "Boarding", "Off"], ["2", "60%", "1,234,567,890%"])
    combined(shares, {"Doors": (1, 2), long: (2, 1)})
    doc = charted(shares, field("Chart: line"))
    doc.image_files[only_chart(doc).figure.image.object_id] = "chart.svg"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1000, "height": 800})
        page.set_content(HtmlEmitter(site_url=HOST).emit(doc))
        # How much wider each column is than what is in it, and whether anything overflows its cell.
        spare, overflows = page.evaluate(
            """() => {
                document.querySelector(".chart-data").open = true;
                const [top, names, values] = document.querySelector(".chart-data table").rows;
                const padding = (cell) => {
                    const style = getComputedStyle(cell);
                    return parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
                };
                const text = (cell) => {
                    const copy = document.createElement("span");
                    copy.textContent = cell.textContent;
                    cell.querySelector("p").append(copy);
                    const { width } = copy.getBoundingClientRect();
                    copy.remove();
                    return width;
                };
                const [boarding, off] = names.cells;
                const [, , longest] = values.cells;
                return [
                    [[boarding, text(boarding)], [off, text(longest)]].map(
                        ([cell, needed]) => cell.offsetWidth - padding(cell) - needed,
                    ),
                    [...top.cells, ...names.cells].some((c) => c.scrollWidth > c.clientWidth),
                ];
            }"""
        )
        browser.close()
    # The borders, and what rounding adds.
    assert all(0 <= extra < 4 for extra in spare)
    assert not overflows


@pytest.mark.parametrize("width", [1000, 200])
def test_a_charts_table_is_centered_under_it(width: int) -> None:
    """Its label and title too, but not what its cells say;
    and one wider than the page starts at its edge, where scrolling reaches all of it."""
    shares = table(["Doors", "Boarding"], ["2", "60%"], ["3", "1,234,567,890,123,456,789,012,345%"])
    doc = charted(shares, field("Chart: line"), field("Title: By door"))
    doc.image_files[only_chart(doc).figure.image.object_id] = "chart.svg"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 800})
        page.set_content(HtmlEmitter(site_url=HOST).emit(doc))
        # How far each is from the chart's center, how far a cell's text is from its left edge,
        # and how far the table starts from where it scrolls.
        off_center, indent, start = page.evaluate(
            """() => {
                const data = document.querySelector(".chart-data");
                data.open = true;
                const box = (node) => {
                    const range = document.createRange();
                    range.selectNodeContents(node);
                    return range.getBoundingClientRect();
                };
                const center = ({ left, right }) => (left + right) / 2;
                const figure = data.previousElementSibling.getBoundingClientRect();
                const table = data.querySelector("table").getBoundingClientRect();
                const cell = data.querySelector("tbody td");
                return [
                    [table, box(data.querySelector("summary")), box(data.querySelector("caption"))]
                        .map((each) => Math.abs(center(each) - center(figure))),
                    box(cell.querySelector("p")).left - cell.getBoundingClientRect().left,
                    table.left - data.querySelector(".table-scroll").getBoundingClientRect().left,
                ];
            }"""
        )
        browser.close()
    table_off, label_off, title_off = off_center
    # Its triangle is centered with it, which this does not measure.
    assert label_off < 10
    assert indent < 12
    if width == 1000:
        assert table_off < 1
        assert title_off < 1
        assert start > 100
    else:
        assert table_off > 1
        assert start == 0


@pytest.mark.parametrize(
    ("system", "theme", "wrapped", "light"),
    [
        ("light", "", True, True),
        ("dark", "", True, False),
        ("light", "white", True, True),
        ("dark", "white", True, True),
        ("dark", "white", False, True),
        ("dark", "bright-inverse", True, True),
        ("light", "bright", True, False),
        ("light", "dark", True, False),
        ("light", "black-bold", True, False),
        ("light", "black-bold", False, False),
        ("dark", "black-bold", True, False),
    ],
)
def test_a_chart_is_as_light_as_its_page(
    tmp_path: Path, system: Literal["light", "dark"], theme: str, wrapped: bool, light: bool
) -> None:
    """The preview page, with no `theme`, follows the reader's system;
    on Squarespace, a section is as light as its theme, whatever the system is set to,
    and whether or not its Embed block is one that wraps what is pasted into it."""
    doc = charted(ACTIONS, field("Chart: bar"))
    (drawn,) = draw_charts(doc, tmp_path).values()
    doc.image_files["io.card"] = "card.png"
    fragment = HtmlEmitter(site_url=HOST).emit(doc)
    white = 'data-section-theme="white"'
    html = squarespace_page(fragment, "Title", HOST)
    assert html.count(white) == 1
    if not wrapped:
        before, after = html.split(fragment)
        before, wrapper, _ = before.rpartition('<div class="intrinsic"')
        assert wrapper
        # Without the two `div`s around it, and their ends.
        html = f"{before}{fragment}{after.split('</div>', 2)[2]}"
        assert 'class="embed-block-wrapper' not in html
    html = (
        html.replace(white, f'data-section-theme="{theme}"')
        if theme
        else publication_page(doc, site_url=HOST)
    )

    def serve(route: Route) -> None:
        """The page, its chart, and our stylesheets: etany.org's are not the test's to fetch."""
        name = route.request.url.rpartition("/")[2]
        if name == "":
            route.fulfill(body=html, content_type="text/html")
        elif name == drawn.name:
            route.fulfill(path=drawn)
        elif name in ("page.css", "publication.css"):
            route.fulfill(body=read(name), content_type="text/css")
        else:
            route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(color_scheme=system)
        page.route("**/*", serve)
        page.goto(f"{HOST}/")
        chart = page.locator(".eta-report figure img").first
        chart.scroll_into_view_if_needed()
        page.wait_for_function("(img) => img.naturalWidth > 0", arg=chart.element_handle())
        corner = Pillow.open(BytesIO(chart.screenshot())).convert("L").getpixel((5, 5))
        background = page.evaluate("getComputedStyle(document.body).backgroundColor")
        browser.close()
    assert corner == (0xFF if light else LIGHTEST)
    if not theme:
        assert background == f"rgb({corner}, {corner}, {corner})"


@pytest.mark.parametrize("site_css", ["", "summary { display: block; }"])
def test_a_charts_table_has_a_triangle_that_turns_as_it_opens(site_css: str) -> None:
    """On etany.org too, whose `display: block` leaves a `summary` without the browser's."""
    doc = charted(ACTIONS, field("Chart: bar"))
    doc.image_files[only_chart(doc).figure.image.object_id] = "chart.svg"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_content(f"<style>{site_css}</style>{HtmlEmitter(site_url=HOST).emit(doc)}")
        label = page.locator(".chart-data summary")
        closed = label.evaluate(
            """(summary) => {
                const { content, width, transform } = getComputedStyle(summary, "::after");
                return [content, parseFloat(width) > 0, transform];
            }"""
        )
        assert closed == ['"\u25b8"', True, "none"]
        label.click()
        # A quarter turn, pointing down at the table, once its transition ends.
        page.wait_for_function(
            """(summary) => {
                const { transform } = getComputedStyle(summary, "::after");
                return summary.parentElement.open && new DOMMatrix(transform).b > 0.99;
            }""",
            arg=label.element_handle(),
        )
        browser.close()


@pytest.mark.parametrize("opened", [False, True])
def test_a_charts_table_is_closer_to_it_than_to_the_text_after(opened: bool) -> None:
    doc = charted(ACTIONS, field("Chart: bar"), para("After the chart."))
    doc.image_files[only_chart(doc).figure.image.object_id] = "chart.svg"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.set_content(HtmlEmitter(site_url=HOST).emit(doc))
        above, below = page.evaluate(
            """(opened) => {
                const data = document.querySelector(".chart-data");
                data.open = opened;
                const { top, bottom } = data.getBoundingClientRect();
                return [
                    top - data.previousElementSibling.getBoundingClientRect().bottom,
                    data.nextElementSibling.getBoundingClientRect().top - bottom,
                ];
            }""",
            opened,
        )
        browser.close()
    assert 0 < above < below


@pytest.mark.usefixtures("empty_build_cache")
def test_a_chart_is_drawn_in_an_offline_build_that_skips_the_images(tmp_path: Path) -> None:
    """A chart is drawn from the document, so no download or image index is needed to name it."""
    publication = Publication(
        url="https://docs.google.com/document/d/abc/edit?tab=t.1",
        name="A Draft About Tunnels",
        tab="",
    )
    site_dir = tmp_path / "site"
    written = site_dir / "reports" / "a-draft"
    written.mkdir(parents=True)
    # What a fetch saved: the response, and the index of the one picture here,
    # the social card, which is not a chart and so is named by what a download wrote.
    (written / "doc.json").write_text(
        json.dumps(
            {
                **drafted([BUSIEST, field("Chart: line")]),
                "documentId": "abc",
                "tabId": "t.1",
                "suggestions": "rejected",
            }
        )
    )
    (written / "images.json").write_text(json.dumps({"io.card": {"file": "card.png"}}))
    site = build_site(
        [publication],
        site_dir,
        BuildOptions(
            images=False,
            offline=True,
            comments=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert [failed.error for failed in site.failed] == []
    [chart] = site_dir.rglob("chart-*.svg")
    assert "<svg" in chart.read_text()


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize(
    ("credit", "logo"),
    [
        pytest.param("Credit: Someone Else", False, id="someone-else"),
        pytest.param("Credit: ETA", True, id="eta"),
    ],
)
def test_a_credit_under_a_charted_table_is_the_charts_and_decides_the_logo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, credit: str, logo: bool
) -> None:
    monkeypatch.setattr(branding, "_fonts_draw", lambda: True)
    doc = charted(ACTIONS, field("Chart: bar"), field(credit))
    assert [block for block in doc.blocks if not isinstance(block, Chart)] == []
    [written] = draw_charts(doc, tmp_path).values()
    assert (b"etany.org" in written.read_bytes()) is logo
    image = only_chart(doc).figure.image
    doc.image_files[image.object_id] = written.name
    for emitter in (HtmlEmitter(inline_css=False, site_url=HOST), MarkdownEmitter()):
        out = emitter.emit(doc)
        assert out.index(credit) > out.index(written.name)
    typst = TypstEmitter(site_url=HOST).emit(doc)
    assert credit in typst
    assert [str(w) for w in doc.warnings if "credit" in str(w).casefold()] == []


TITLE = "Seconds per passenger, by action"


@pytest.mark.usefixtures("empty_build_cache")
def test_a_titled_chart_has_the_logo_beside_its_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not in a strip above it: Three Door Buses' bar chart had a gridline up into the corner
    the logo goes in, which put the logo above the whole chart, title and all."""
    monkeypatch.setattr(branding, "_fonts_draw", lambda: True)
    doc = charted(ACTIONS, field("Chart: bar"), field(f"Title: {TITLE}"))
    [written] = draw_charts(doc, tmp_path).values()
    root = ElementTree.parse(written).getroot()
    assert root.get("viewBox", "").startswith("0 0 ")
    (logo,) = [svg for svg in root if svg.get("class") == LOGO_CLASS]
    top = float(logo.get("y", ""))
    (title,) = [text for text in root.iter(f"{{{SVG_NAMESPACE}}}text") if text.text == TITLE]
    assert top < float(title.get("y", "")) < top + float(logo.get("height", ""))


def test_a_title_line_under_a_table_is_its_caption_in_every_format() -> None:
    doc = parse(drafted([ACTIONS, field(f"Title: {TITLE}"), para("After the table.")]))
    assert [str(w) for w in doc.warnings] == []
    [titled, after] = doc.blocks
    assert isinstance(titled, Table)
    assert plain_text(titled.title) == TITLE
    assert isinstance(after, Paragraph)
    assert plain_text(after.content) == "After the table."
    html = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    assert f"<table><caption>{TITLE}</caption><tr>" in html
    markdown = MarkdownEmitter().emit(doc)
    assert f"\n\n{TITLE}\n\n| **Passenger Action** |" in markdown
    typst = TypstEmitter(site_url=HOST).emit(doc)
    assert (
        f"  ),\n  caption: figure.caption(position: top)[{TITLE}],\n  numbering: none,\n)" in typst
    )
    for out in (html, markdown, typst):
        assert "Title:" not in out


@pytest.mark.parametrize("chart", [[], [field("Chart: bar")]], ids=["table", "chart"])
def test_a_link_in_a_tables_title_is_a_source_in_every_format(chart: list[JsonObject]) -> None:
    """Numbered where it is read, above the table's cells and the text after it."""
    cited = "https://nationalacademies.org/read/29449"
    later = "https://example.org/later"
    titled = rich(
        ("Title:", {"underline": True}), " ", ("Passengers by Door", {"link": {"url": cited}})
    )
    after = rich("After, ", ("a later source", {"link": {"url": later}}), ".")
    doc = charted(ACTIONS, *chart, titled, after)
    if chart:
        doc.image_files[only_chart(doc).figure.image.object_id] = "chart.svg"
    assert doc.sources == [cited, later]
    html = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    caption = html.partition("<caption>")[2].partition("</caption>")[0]
    assert 'id="srcref1-1"' in caption
    assert 'href="#src1"' in caption
    assert 'href="#srcref1-1"' in html.partition('id="src1"')[2]
    assert rf"[Passengers by Door](<{cited}>)<sup>\[1\]</sup>" in MarkdownEmitter().emit(doc)
    assert "[Passengers by Door]#super[#link(<src1>)" in TypstEmitter(site_url=HOST).emit(doc)


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize(
    "lines",
    [
        pytest.param(["Chart: bar", f"Title: {TITLE}", "Credit: ETA"], id="after-chart"),
        pytest.param([f"Title: {TITLE}", "Chart: bar", "Credit: ETA"], id="before-chart"),
        pytest.param(["Chart: bar", "Credit: ETA", f"Title: {TITLE}"], id="after-credit"),
    ],
)
def test_a_title_under_a_charted_table_titles_the_chart_and_its_table(
    tmp_path: Path, lines: list[str]
) -> None:
    doc = charted(ACTIONS, *(field(line) for line in lines))
    assert [str(w) for w in doc.warnings] == []
    chart = only_chart(doc)
    assert doc.blocks == [chart]
    assert chart.plot.title == TITLE
    assert plain_text(chart.figure.credit) == "Credit: ETA"
    assert chart.figure.image.alt == (
        f"{TITLE}: Bar chart of Seconds per Passenger per Channel for each Passenger Action."
    )
    # Named for its title, as a chart linked from Sheets is, so its id is its title too.
    assert chart.figure.image.filename == "Seconds_per_passenger__by_action"
    [written] = draw_charts(doc, tmp_path).values()
    assert written.name == "Seconds_per_passenger__by_action.svg"
    assert f">{TITLE}</text>" in written.read_text()
    doc.image_files[chart.figure.image.object_id] = written.name
    html = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    assert '<figure id="Seconds_per_passenger__by_action"' in html
    details = html.index('<details class="chart-data"><summary>Data Table</summary>')
    assert html.index(f"<table><caption>{TITLE}</caption>", details) > details


def test_an_italicized_chart_title_becomes_a_link_to_the_chart() -> None:
    """As an italicized section name does, above the chart or below it or in a footnote;
    a title that is also a section's name is the section's.
    The Markdown marks each place linked to, once, in lowercase as GitHub makes an `id`."""
    italic = {"italic": True}
    document = drafted(
        [
            rich(
                "See ", (TITLE, italic), ", or ", ("Times", italic), ", ", ("slowly", italic), "."
            ),
            rich("A note.", cites("fn.1"), " "),
            ACTIONS,
            field("Chart: bar"),
            field(f"Title: {TITLE}"),
            para("Times", "HEADING_2"),
            TIMES,
            field("Chart: line"),
            field("Title: Times"),
            rich(("seconds per  passenger,", italic), (" by action", {"bold": True, **italic})),
        ],
        footnotes={"fn.1": footnote("As in ", (TITLE, italic), ".")},
    )
    doc = parse(document)
    for image in doc.images:
        doc.image_files[image.object_id] = f"{image.filename}.svg"
    html = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    href = 'href="#Seconds_per_passenger__by_action"'
    assert f'See <a {href}>{TITLE}</a>, or <a href="#times">Times</a>, <em>slowly</em>.' in html
    assert f"<a {href}>seconds per  passenger,</a><a {href}><strong> by action</strong></a>" in html
    assert f"As in <a {href}>{TITLE}</a>." in html
    markdown = MarkdownEmitter().emit(doc)
    to = "(<#seconds_per_passenger__by_action>)"
    assert f"See [{TITLE}]{to}, or [Times](<#times>), _slowly_." in markdown
    assert f"As in [{TITLE}]{to}." in markdown
    assert '\n<a id="seconds_per_passenger__by_action"></a>![' in markdown
    assert '\n### <a id="times"></a>Times\n' in markdown
    assert markdown.count("<a id=") == 2


def test_two_charts_with_one_title_keep_it_and_are_told_apart_by_a_hash() -> None:
    """As two images whose `Source:` lines name one file are,
    so which comes first does not decide which keeps the bare name."""
    doc = charted(
        ACTIONS,
        field("Chart: bar"),
        field(f"Title: {TITLE}"),
        TIMES,
        field("Chart: line"),
        field(f"Title: {TITLE}"),
    )
    names = [c.figure.image.filename for c in doc.blocks if isinstance(c, Chart)]
    assert len(set(names)) == 2
    assert all(name.startswith("Seconds_per_passenger__by_action-") for name in names)


def test_a_chart_drawn_from_a_table_with_no_title_is_warned_about() -> None:
    """Only a drawn chart: a table published as a table needs no title."""
    doc = charted(
        ACTIONS,
        field("Chart: bar"),
        TIMES,
        field("Chart: line"),
        field(f"Title: {TITLE}"),
        BUSIEST,
    )
    assert [str(w) for w in doc.warnings] == [
        "the chart drawn from the table headed "
        "`Passenger Action | Seconds per Passenger per Channel` has no title, "
        "so it is drawn without one; add a `Title:` line directly under the table"
    ]


STATIONS = table(
    ["Station", "Station length as a percentage of platform length"],
    ["Bergen St", "96%"],
    ["Smith St", "101%"],
    ["Carroll St", "88%"],
)


def drawn_texts(plot: Plot) -> list[str]:
    """What the chart's SVG writes, in its text."""
    root = ElementTree.fromstring(chart_svg(plot))
    return [t.text or "" for t in root.iter(f"{{{SVG_NAMESPACE}}}text")]


def reference_path(plot: Plot, number: int | str) -> list[tuple[float, float]]:
    """The points of the path the chart draws a reference as, in the SVG's own units."""
    root = ElementTree.fromstring(chart_svg(plot))
    [group] = [
        g for g in root.iter(f"{{{SVG_NAMESPACE}}}g") if g.get("id") == f"reference-{number}"
    ]
    [path] = group.iter(f"{{{SVG_NAMESPACE}}}path")
    # `matplotlib` writes a path as `M x y L x y` or `M x y L x y L x y L x y z`.
    steps = (path.get("d") or "").replace("M", " ").replace("L", " ").replace("z", " ").split()
    return [(float(x), float(y)) for x, y in zip(steps[::2], steps[1::2], strict=True)]


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize("order", ["reference-first", "title-after"])
def test_a_reference_range_is_drawn_as_two_lines_across_a_column_chart_and_listed_in_its_legend(
    order: str,
) -> None:
    """Best practice for a station's length is 105% to 120% of its platform's,
    a range the chart shows as a line at each end, over the columns, as wide as the plot."""
    lines = ["Chart: column", "Reference: Best practice, 105%–120%", "Title: Station lengths"]
    if order == "title-after":
        lines = ["Chart: column", "Title: Station lengths", "Reference: Best practice, 105%–120%"]
    doc = charted(STATIONS, *(field(line) for line in lines))
    assert [str(w) for w in doc.warnings] == []
    plot = only_chart(doc).plot
    assert plot.title == "Station lengths"
    assert plot.references == (Reference("Best practice", 105.0, 120.0),)
    assert only_chart(doc).figure.image.alt == (
        "Station lengths: Column chart of Station length as a percentage of platform length "
        "for each Station with a reference range, Best practice, from 105% to 120%."
    )
    texts = drawn_texts(plot)
    assert "Best practice" in texts
    # The value axis reaches the top of the range, which the tallest column does not.
    assert max(float(t.removesuffix("%")) for t in texts if t.endswith("%")) >= 120
    low, high = reference_path(plot, 1), reference_path(plot, "1-high")
    for line in (low, high):
        assert len({y for _, y in line}) == 1
        assert len({x for x, _ in line}) == 2
    # The pixel rows grow downward, so the line at 120% is above the one at 105%.
    assert high[0][1] < low[0][1]
    assert stroke(plot, 1) == stroke(plot, "1-high")


@pytest.mark.usefixtures("empty_build_cache")
def test_a_reference_line_runs_along_a_bar_charts_values_and_a_column_charts_alike() -> None:
    """Values run along the bottom of a bar chart, so its line stands up;
    a column chart's run up the side, so its line lies across."""
    bar = only_chart(charted(ACTIONS, field("Chart: bar"), field("Reference: Goal, 3"))).plot
    column = only_chart(charted(ACTIONS, field("Chart: column"), field("Reference: Goal, 3"))).plot
    upright, lying = reference_path(bar, 1), reference_path(column, 1)
    assert len({x for x, _ in upright}) == 1
    assert len({y for _, y in upright}) == 2
    assert len({y for _, y in lying}) == 1
    assert len({x for x, _ in lying}) == 2
    # The tallest value is 2.75, and the axis is drawn up to the line.
    for plot in (bar, column):
        assert "Goal" in drawn_texts(plot)
        assert max(float(t) for t in drawn_texts(plot) if t.replace(".", "").isdigit()) >= 3
    assert only_chart(
        charted(ACTIONS, field("Chart: bar"), field("Reference: Goal, 3"))
    ).figure.image.alt.endswith("for each Passenger Action with a reference line, Goal, at 3.")


@pytest.mark.usefixtures("empty_build_cache")
def test_columns_beside_a_combined_cell_are_labeled_short_under_its_name() -> None:
    """`72 St` under its column, and `SAS Phase 1`, combined beside three stations,
    once under all three; `SAS Phase 2` beside one is a group of one.
    The same table without combined cells is a chart of two columns of values, as before."""
    rows = [
        ["Project", "Station", "Station length as a percentage of platform length"],
        ["SAS Phase 1", "72 St", "218%"],
        ["", "86 St", "162%"],
        ["", "96 St", "265%"],
        ["SAS Phase 2", "Average", "167%"],
        ["SAS West", "Lenox Ave", "125%"],
        ["", "Broadway", "133%"],
    ]
    lengths = combined(table(*rows), {"SAS Phase 1": (1, 3), "SAS West": (1, 2)})
    doc = charted(lengths, field("Chart: column"), field("Title: Station lengths"))
    assert [str(w) for w in doc.warnings] == []
    chart = only_chart(doc)
    texts = drawn_texts(chart.plot)
    for name in ("72 St", "86 St", "96 St", "Average", "Lenox Ave", "Broadway", "Station"):
        assert texts.count(name) == 1
    for group in ("SAS Phase 1", "SAS Phase 2", "SAS West"):
        assert texts.count(group) == 1
    assert "Project" not in texts
    assert chart.figure.image.alt == (
        "Station lengths: Column chart of Station length as a percentage of platform length "
        "for each Station by Project."
    )
    bars = drawn_texts(only_chart(charted(lengths, field("Chart: bar"))).plot)
    assert "Broadway (SAS West)" in bars
    assert "SAS West" not in bars
    # Uncombined, the empty cells under `SAS Phase 1` are rows with no label, as before.
    plain = charted(table(*rows), field("Chart: column"))
    assert "has nothing in its first column" in str(plain.warnings[0])


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize("kind", ["bar", "column", "line"])
@pytest.mark.parametrize(
    ("cells", "mean", "written"),
    [
        # Between two whole numbers, which rounds away from zero, and an empty cell left out.
        (["12", "", "17"], 14.5, "15"),
        (["$1,000.50", "$2,000", "$3,000"], 6000.5 / 3, "$2,000.2"),
        (["1.25 s", "1.5 s", "2 s"], 4.75 / 3, "1.58 s"),
    ],
)
def test_an_average_is_drawn_at_the_mean_and_written_as_the_values_are(
    kind: str, cells: list[str], mean: float, written: str
) -> None:
    rows = [["City", "Trips"], *([city, cell] for city, cell in zip("ABC", cells, strict=True))]
    doc = charted(
        table(*rows), field(f"Chart: {kind}"), field("Title: Trips"), field("Reference: aVERAGE")
    )
    assert [str(w) for w in doc.warnings] == []
    chart = only_chart(doc)
    [drawn] = chart.plot.references
    assert drawn.low == pytest.approx(mean, abs=1e-12)
    assert f"Average ({written})" in drawn_texts(chart.plot)
    assert chart.figure.image.alt.endswith(f"with a reference line, Average, at {written}.")
    # The same picture as with the exact value written out, but for how the legend writes it.
    exact = replace(chart.plot, references=(Reference("Average", drawn.low),))
    assert reference_path(chart.plot, 1) == reference_path(exact, 1)


def test_an_average_leaves_out_a_series_with_no_values() -> None:
    doc = charted(
        table(["City", "Trips", "Later"], ["A", "1", ""], ["B", "3", ""]),
        field("Chart: column"),
        field("Title: Trips"),
        field("Reference: Average"),
    )
    assert [str(w) for w in doc.warnings] == []
    [drawn] = only_chart(doc).plot.references
    assert drawn.low == 2


def test_an_average_of_several_series_is_warned_about_and_left_off_the_chart() -> None:
    doc = charted(
        table(["City", "Trips", "Passes"], ["A", "1", "2"]),
        field("Chart: column"),
        field("Title: Trips"),
        field("Reference: Average"),
        field("Reference: Average, 2"),
    )
    assert only_chart(doc).plot.references == (Reference("Average", 2.0),)
    assert [str(w) for w in doc.warnings] == [
        "the `Reference:` line under the chart headed `City | Trips | Passes` cannot be read, "
        "so the chart is drawn without it: an average needs a chart of one series, "
        "and this one has `2`; write the value out, like `Reference: Average, 30`"
    ]


def test_a_reference_that_cannot_be_read_is_warned_about_and_left_off_the_chart() -> None:
    doc = charted(
        STATIONS,
        field("Chart: column"),
        field("Title: Station lengths"),
        field("Reference: Best practice 105%"),
        field("Reference: Best practice, lots"),
        field("Reference: Best practice, 105"),
        field("Reference: Best practice, 105%-120%"),
        field("Reference: Best practice, 120%–105%"),
        field("Reference: Best practice, 100%–110%–120%"),
        field("Reference: Fine, $1,500"),
        field("Reference: Kept, 110%"),
        para("Text."),
        field("Reference: Late, 110%"),
    )
    assert only_chart(doc).plot.references == (Reference("Kept", 110.0),)
    assert [str(w) for w in doc.warnings] == [
        "the `Reference:` line under the chart headed `Station | Station length as a percentage "
        "of platform length` cannot be read, so the chart is drawn without it: "
        "write it as a name and a value, like `Reference: Goal, 30` or `Reference: Goal, 20–30`, "
        "and this says `Best practice 105%`",
        "the `Reference:` line under the chart headed `Station | Station length as a percentage "
        "of platform length` cannot be read, so the chart is drawn without it: "
        "`lots` is not a number; write one value, like `30`, or a range, like `20–30`",
        "the `Reference:` line under the chart headed `Station | Station length as a percentage "
        "of platform length` cannot be read, so the chart is drawn without it: "
        "`105` is not in the chart's unit, `%`; write each value in it, both ends of a range too",
        "the `Reference:` line under the chart headed `Station | Station length as a percentage "
        "of platform length` cannot be read, so the chart is drawn without it: "
        "`105%-120%` is not a number; write a range with an en dash, `–`, like `20–30`",
        "the `Reference:` line under the chart headed `Station | Station length as a percentage "
        "of platform length` cannot be read, so the chart is drawn without it: "
        "a range runs from its lower end to its higher, and `120%–105%` does not",
        "the `Reference:` line under the chart headed `Station | Station length as a percentage "
        "of platform length` cannot be read, so the chart is drawn without it: "
        "a range has two ends, and `100%–110%–120%` has `3`",
        "the `Reference:` line under the chart headed `Station | Station length as a percentage "
        "of platform length` cannot be read, so the chart is drawn without it: "
        "`$1,500` is not in the chart's unit, `%`; "
        "write each value in it, both ends of a range too",
        "`Reference:` line not directly under a chart, dropped: `Reference: Late, 110%`",
    ]


@pytest.mark.usefixtures("empty_build_cache")
def test_a_grid_of_lines_keeps_its_legend_and_lists_its_reference_beside_it() -> None:
    """Two fares' separate and same stops are a grid with a row for each fare,
    and a goal line across them is one more column of it, not a reason to list every pair."""
    doc = charted(
        BY_STOP, field("Chart: line"), field("Title: Fares"), field("Reference: Goal, 3 s")
    )
    assert [str(w) for w in doc.warnings] == []
    texts = drawn_texts(only_chart(doc).plot)
    for kept in ("Off-board fares", "Front boarding", "Separate stops", "Same stops", "Goal"):
        assert kept in texts
    # A listed legend would name each line, such as `Off-board fares: Separate stops`.
    assert not any(": Same stops" in text for text in texts)


def stroke(plot: Plot, number: int | str) -> str:
    """The color the line of reference `number` is drawn in, as the SVG writes it."""
    root = ElementTree.fromstring(chart_svg(plot))
    [group] = [
        g for g in root.iter(f"{{{SVG_NAMESPACE}}}g") if g.get("id") == f"reference-{number}"
    ]
    [path] = group.iter(f"{{{SVG_NAMESPACE}}}path")
    return next(
        (
            part.split(":")[1].strip()
            for part in (path.get("style") or "").split(";")
            if part.strip().startswith("stroke:")
        ),
        "",
    )


@pytest.mark.usefixtures("empty_build_cache")
def test_several_references_are_all_drawn_each_in_its_own_color_and_listed_in_order() -> None:
    """Two lines and a range, written with the range between them:
    each is in a color of its own, none a series', and the legend lists the series
    and then all three, as they are written."""
    doc = charted(
        STATIONS,
        field("Chart: column"),
        field("Title: Station lengths"),
        field("Reference: Minimum, 90%"),
        field("Reference: Best practice, 105%–120%"),
        field("Reference: Maximum, 130%"),
    )
    assert [str(w) for w in doc.warnings] == []
    plot = only_chart(doc).plot
    assert [r.name for r in plot.references] == ["Minimum", "Best practice", "Maximum"]
    assert only_chart(doc).figure.image.alt.endswith(
        "with a reference line, Minimum, at 90%, a reference range, Best practice, "
        "from 105% to 120%, and a reference line, Maximum, at 130%."
    )
    texts = drawn_texts(plot)
    legend = [texts.index(name) for name in ("Minimum", "Best practice", "Maximum")]
    assert texts.index("Station length as a percentage of platform length") < legend[0]
    assert legend == sorted(legend)
    colors = [stroke(plot, 1), stroke(plot, 2), stroke(plot, 3)]
    assert "" not in colors
    assert len(set(colors)) == 3
    assert stroke(plot, "2-high") == colors[1]
    assert not set(colors) & set(SERIES_COLORS[:1])
    assert len({y for _, y in reference_path(plot, 2)}) == 1
    assert len({y for _, y in reference_path(plot, "2-high")}) == 1
    assert reference_path(plot, 2) != reference_path(plot, "2-high")
    assert len({y for _, y in reference_path(plot, 1)}) == 1
    assert len({y for _, y in reference_path(plot, 3)}) == 1
