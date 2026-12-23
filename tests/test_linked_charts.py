"""A chart linked from Google Sheets, fetched with its values and drawn as a `Chart:` table is.

One document with a chart of each kind of layout, and one of each kind that cannot be drawn,
fetched against a fake Sheets and a fake `.xlsx` export from Drive, which names the series,
saved, and built offline from what was saved,
as `eta-publish all` and then `eta-publish all --offline` would.
Then the same document fetched again, as Drive says it is unedited,
while Sheets has edited some charts and cannot answer for others.
"""

import copy
import json
from io import BytesIO
from itertools import takewhile
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import escape
from zipfile import ZipFile

import pytest
from docs_json import build, drafted, field, image, para, rich, warned
from googleapiclient.errors import HttpError
from httplib2 import Response
from paths import HOST

from eta_publish.charts import chart_svg, plot_key
from eta_publish.check_names import Check
from eta_publish.checks import check
from eta_publish.docs_json import JsonObject
from eta_publish.emit.html import HtmlEmitter
from eta_publish.emit.markdown import MarkdownEmitter
from eta_publish.emit.typst import TypstEmitter
from eta_publish.fetch import RESPONSE_FORMAT, fetch, linked_charts
from eta_publish.nodes import Document, Figure, Paragraph, Plot, Reference, Text
from eta_publish.parse import parse

SVG_NAMESPACE = "http://www.w3.org/2000/svg"

COSTS = "costs-spreadsheet"
LOCKED = "locked-spreadsheet"


def grid(sheet: int, rows: tuple[int, int], columns: tuple[int, int]) -> JsonObject:
    return {
        "sheetId": sheet,
        "startRowIndex": rows[0],
        "endRowIndex": rows[1],
        "startColumnIndex": columns[0],
        "endColumnIndex": columns[1],
    }


def down(sheet: int, first_row: int, column: int) -> JsonObject:
    """A column from `first_row` to the bottom of the sheet, which has no `endRowIndex`."""
    return {
        "sheetId": sheet,
        "startRowIndex": first_row,
        "startColumnIndex": column,
        "endColumnIndex": column + 1,
    }


def basic(
    kind: str,
    domain: JsonObject,
    *series: JsonObject,
    headers: int | None = 1,
    axes: dict[str, str] | None = None,
    title: str = "",
    stacked: str | None = None,
    right_axis: bool = False,
    hidden: str | None = None,
) -> JsonObject:
    """A chart's spec, as `spreadsheets.get` answers it."""
    chart: JsonObject = {
        "chartType": kind,
        "axis": [{"position": p, "title": t} for p, t in (axes or {}).items()],
        "domains": [{"domain": {"sourceRange": {"sources": [domain]}}}],
        "series": [
            {
                "series": {"sourceRange": {"sources": [s]}},
                **({"targetAxis": "RIGHT_AXIS"} if right_axis else {}),
            }
            for s in series
        ],
    }
    if headers is not None:
        chart["headerCount"] = headers
    if stacked is not None:
        chart["stackedType"] = stacked
    spec: JsonObject = {"title": title, "basicChart": chart}
    if hidden is not None:
        spec["hiddenDimensionStrategy"] = hidden
    return spec


def combo(*types: str, column: int = 5, title: str, placement: str = "OUTSIDE_END") -> JsonObject:
    """A combination chart's spec, with no domain, a series of each of `types`
    down the column `column` and those after it, the first setting two columns apart."""
    series: list[JsonObject] = [
        {"series": {"sourceRange": {"sources": [grid(7, (0, 8), (at, at + 1))]}}, "type": kind}
        for at, kind in enumerate(types, start=column)
    ]
    empty: JsonObject = {}
    # The columns write their values in bold, above each; the line, as Sheets says, none.
    series[0]["dataLabel"] = {
        "type": "DATA",
        "textFormat": {"fontFamily": "Roboto", "bold": True},
        "placement": placement,
    }
    for each in series[1:]:
        each["dataLabel"] = {"type": "NONE"}
    series[0]["styleOverrides"] = [
        {"index": 1, "colorStyle": {"rgbColor": {"red": 0.6}}},
        # With the deprecated `color` Sheets also writes, empty where the theme sets the color.
        {"index": 3, "colorStyle": {"themeColor": "ACCENT2"}, "color": empty},
    ]
    return {"title": title, "basicChart": {"chartType": "COMBO", "series": series}}


BOOK = {
    "sheets": [
        {
            "properties": {"sheetId": 7, "title": "Sheet2"},
            "charts": [
                {
                    # Series along rows, as the real one is.
                    "chartId": 101,
                    "spec": basic(
                        "COLUMN",
                        grid(7, (0, 1), (0, 4)),
                        grid(7, (1, 2), (0, 4)),
                        grid(7, (2, 3), (0, 4)),
                        axes={"BOTTOM_AXIS": "Fuel Type", "LEFT_AXIS": "Median Cost per Bus"},
                        title="Cost of 12 Meter Buses by Fuel Type",
                    ),
                },
                {
                    "chartId": 103,
                    "spec": {
                        "title": "Share by Mode",
                        "pieChart": {"legendPosition": "RIGHT_LEGEND"},
                    },
                },
                {
                    "chartId": 104,
                    "spec": basic(
                        "COLUMN", grid(7, (5, 6), (0, 3)), grid(7, (6, 7), (0, 3)), title="Fares"
                    ),
                },
                {
                    "chartId": 105,
                    "spec": basic(
                        "LINE", grid(7, (9, 10), (0, 3)), grid(7, (10, 12), (0, 3)), title="Block"
                    ),
                },
                {
                    "chartId": 106,
                    "spec": basic(
                        "COLUMN",
                        grid(7, (13, 14), (0, 3)),
                        grid(7, (14, 15), (0, 3)),
                        stacked="STACKED",
                        title="Stacked",
                    ),
                },
                {
                    "chartId": 107,
                    "spec": basic(
                        "COLUMN",
                        grid(7, (15, 16), (0, 3)),
                        grid(7, (16, 17), (0, 3)),
                        stacked="NOT_STACKED",
                        right_axis=True,
                        title="Right",
                    ),
                },
                {
                    # The series' row, the one after the domain's, is hidden in the sheet.
                    "chartId": 108,
                    "spec": basic(
                        "COLUMN", grid(7, (17, 18), (0, 3)), grid(7, (18, 19), (0, 3)), title="Hid"
                    ),
                },
                {
                    # The same ranges, but the chart plots hidden rows too.
                    "chartId": 111,
                    "spec": basic(
                        "COLUMN",
                        grid(7, (17, 18), (0, 3)),
                        grid(7, (18, 19), (0, 3)),
                        hidden="SHOW_ALL",
                        title="Shown",
                    ),
                },
                {
                    "chartId": 109,
                    "spec": basic(
                        "BAR",
                        grid(7, (19, 20), (0, 3)),
                        grid(7, (20, 21), (0, 3)),
                        axes={"LEFT_AXIS": "Mode", "BOTTOM_AXIS": "Riders"},
                        title="Riders by Mode",
                    ),
                },
                {
                    "chartId": 110,
                    "spec": basic(
                        "COLUMN",
                        grid(7, (21, 22), (0, 3)),
                        grid(7, (22, 23), (0, 3)),
                        title="Mixed",
                    ),
                },
                # Columns and lines, with no domain, as a combination chart's spec may have none,
                # down columns that run past the rows they fill,
                # and two columns set apart: one by its color, one by a color of the theme,
                # which only the export says the color of.
                {"chartId": 114, "spec": combo("COLUMN", "LINE", title="Monthly Passes")},
                {"chartId": 115, "spec": combo("COLUMN", "AREA", title="Area")},
                {"chartId": 116, "spec": combo("COLUMN", column=7, title="Unlabeled")},
                {
                    "chartId": 117,
                    "spec": combo("COLUMN", "LINE", title="Centered", placement="CENTER"),
                },
            ],
        },
        {
            # A title that has to be quoted in A1 notation, its quote doubled.
            "properties": {"sheetId": 8, "title": "Riders' Log"},
            "charts": [
                {
                    # Series down columns, with no `headerCount`, so the header is guessed.
                    "chartId": 102,
                    "spec": basic(
                        "LINE",
                        grid(8, (0, 4), (0, 1)),
                        grid(8, (0, 4), (1, 2)),
                        grid(8, (0, 4), (2, 3)),
                        headers=None,
                    ),
                },
                {
                    # Columns that run to the bottom of the sheet, past the four rows they fill,
                    # where a row, far below, is hidden.
                    "chartId": 112,
                    "spec": basic("LINE", down(8, 0, 0), down(8, 0, 1), title="Open"),
                },
                {
                    # A row for the domain and a column for the series, both starting at `A30`;
                    # the column has a hidden row and the row has none.
                    "chartId": 113,
                    "spec": basic(
                        "COLUMN",
                        grid(8, (29, 30), (0, 3)),
                        grid(8, (29, 32), (0, 1)),
                        title="Turned",
                    ),
                },
            ],
        },
    ]
}

VALUES = {
    "'Sheet2'!A1:D1": [["Cost/Meter", "BEB", "CNG", "Diesel"]],
    "'Sheet2'!A2:D2": [["EU", "$802,293", "$457,044", "$352,615"]],
    # Sheets leaves off the empty cell at the end of a row.
    "'Sheet2'!A3:D3": [["NA", "$1,168,006", "$703,618"]],
    "'Sheet2'!A6:C6": [["Year", "2024", "2025"]],
    "'Sheet2'!A7:C7": [["Fare", "$2.90", "n/a"]],
    "'Sheet2'!A14:C14": [["Year", "2024", "2025"]],
    "'Sheet2'!A15:C15": [["Fare", "$2.90", "$3.10"]],
    "'Sheet2'!A16:C16": [["Year", "2024", "2025"]],
    "'Sheet2'!A17:C17": [["Fare", "$2.90", "$3.10"]],
    "'Sheet2'!A18:C18": [["Year", "2024", "2025"]],
    "'Sheet2'!A19:C19": [["Fare", "$2.90", "$3.10"]],
    "'Sheet2'!A20:C20": [["Mode", "Bus", "Rail"]],
    "'Sheet2'!A21:C21": [["Riders", "1,200", "3,400"]],
    "'Sheet2'!A22:C22": [["Kind", "Share", "Growth"]],
    "'Sheet2'!A23:C23": [["Fare", "$5", "7%"]],
    # The combination chart's, with nothing in their last two rows.
    "'Sheet2'!E1:E8": [["City"], ["Prague"], ["Berlin"], ["Oslo"], ["New York"], ["London"]],
    "'Sheet2'!F1:F8": [["Pass Ratio"], ["12"], ["16"], ["18"], ["50"], ["50"]],
    "'Sheet2'!G1:G8": [["Average"], ["29"], ["29"], ["29"], ["29"], ["29"]],
    "'Sheet2'!H1:H8": [["Riders"], ["5"]],
    "'Sheet2'!F1": [["Pass Ratio"]],
    "'Sheet2'!G1": [["Average"]],
    "'Riders'' Log'!A1:A4": [["Year"], ["2022"], ["2023"], ["2025"]],
    "'Riders'' Log'!B1:B4": [["Weekday"], ["1,200"], ["1,350"], ["1,500"]],
    # And the empty rows at the end of a column.
    "'Riders'' Log'!C1:C4": [["Weekend"], ["800"], ["950"]],
    "'Riders'' Log'!A1:A": [["Year"], ["2022"], ["2023"], ["2025"]],
    "'Riders'' Log'!B1:B": [["Weekday"], ["1,200"], ["1,350"], ["1,500"]],
    "'Riders'' Log'!A30:C30": [["Year", "2024", "2025"]],
    "'Riders'' Log'!A30:A32": [["Fare"], ["$3"], ["$4"]],
    # The cells the export names the series by: one the series' own first cell, one not.
    "'Riders'' Log'!C1": [["Weekend"]],
    "'Riders'' Log'!E1:F1": [["Weekday", "riders"]],
}


HIDDEN_ROWS = {("Sheet2", 18), ("Riders' Log", 30), ("Riders' Log", 50)}
"""The rows of the sheets, from 0, that the user hid."""

GRID_ROWS = 100
"""How many rows the sheets have, where a range runs to the bottom."""


def spreadsheet_charts(spreadsheet_id: str) -> object:
    if spreadsheet_id == LOCKED:
        raise HttpError(Response({"status": "403"}), b"", uri="https://sheets.example")
    assert spreadsheet_id == COSTS
    return BOOK


def formatted_values(spreadsheet_id: str, ranges: list[str]) -> object:
    assert spreadsheet_id == COSTS
    return {"valueRanges": [{"range": r, "values": VALUES[r]} for r in ranges]}


def column_index(letters: str) -> int:
    index = 0
    for letter in letters:
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def hidden_dimensions(spreadsheet_id: str, ranges: list[str]) -> object:
    """Which rows and columns are hidden, as Sheets answers: a block per range, by sheet."""
    assert spreadsheet_id == COSTS
    ids = {"Sheet2": 7, "Riders' Log": 8}
    answer: dict[int, list[JsonObject]] = {}
    for where in ranges:
        quoted, cells = where.rsplit("!", 1)
        title = quoted[1:-1].replace("''", "'")
        corners = []
        for cell in cells.split(":"):
            letters = "".join(takewhile(str.isalpha, cell))
            digits = cell.removeprefix(letters)
            # A range with no last row runs to the edge of the sheet, and Sheets answers to there.
            corners.append((int(digits) - 1 if digits else GRID_ROWS - 1, column_index(letters)))
        (first_row, first_column), (last_row, last_column) = corners
        rows = [
            {"hiddenByUser": True} if (title, row) in HIDDEN_ROWS else {}
            for row in range(first_row, last_row + 1)
        ]
        columns: list[JsonObject] = [{} for _ in range(first_column, last_column + 1)]
        block: JsonObject = {"rowMetadata": rows, "columnMetadata": columns}
        # Sheets leaves off a start of 0.
        if first_row:
            block["startRow"] = first_row
        if first_column:
            block["startColumn"] = first_column
        answer.setdefault(ids[title], []).append(block)
    return {
        "sheets": [
            {"properties": {"sheetId": sheet}, "data": data} for sheet, data in answer.items()
        ]
    }


def exported_series(
    order: int,
    values: str,
    categories: str,
    name: str = "",
    name_cell: str = "",
    colors: dict[int, str] | None = None,
) -> str:
    """A series as the `.xlsx` export writes it, named in its own words or by a cell, or not,
    with the color of each value it sets apart."""
    if name:
        tx = f"<c:tx><c:v>{escape(name)}</c:v></c:tx>"
    elif name_cell:
        tx = f"<c:tx><c:strRef><c:f>{escape(name_cell)}</c:f></c:strRef></c:tx>"
    else:
        tx = ""
    points = "".join(
        f'<c:dPt><c:idx val="{at}"/><c:spPr><a:solidFill><a:srgbClr val="{color}"/>'
        "</a:solidFill></c:spPr></c:dPt>"
        for at, color in (colors or {}).items()
    )
    return (
        f'<c:ser><c:idx val="{order}"/><c:order val="{order}"/>{tx}{points}'
        f"<c:cat><c:strRef><c:f>{escape(categories)}</c:f></c:strRef></c:cat>"
        f"<c:val><c:numRef><c:f>{escape(values)}</c:f><c:numCache/></c:numRef></c:val></c:ser>"
    )


def exported_chart(*series: str, lines: tuple[str, ...] = ()) -> str:
    """A chart as the export writes it, a combination chart's lines apart from its columns."""
    plotted = f"<c:barChart>{''.join(series)}</c:barChart>"
    if lines:
        plotted += f"<c:lineChart>{''.join(lines)}</c:lineChart>"
    return (
        '<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f"<c:chart><c:plotArea>{plotted}</c:plotArea></c:chart></c:chartSpace>"
    )


EXPORTED_CHARTS = [
    # The bus chart's legend, typed in the chart editor, in place of its cells' `EU` and `NA`;
    # each series without the cell at its start, which the export writes as its name instead.
    exported_chart(
        exported_series(0, "Sheet2!$B$2:$D$2", "Sheet2!$B$1:$D$1", name="Europe"),
        exported_series(1, "Sheet2!$B$3:$D$3", "Sheet2!$B$1:$D$1", name="North America"),
    ),
    # Written in the order it plots them, which is not the order of the file.
    exported_chart(
        exported_series(
            1,
            "'Riders'' Log'!$C$2:$C$4",
            "'Riders'' Log'!$A$2:$A$4",
            name_cell="'Riders'' Log'!$C$1",
        ),
        exported_series(
            0,
            "'Riders'' Log'!$B$2:$B$4",
            "'Riders'' Log'!$A$2:$A$4",
            # Two cells, which name it together.
            name_cell="'Riders'' Log'!$E$1:$F$1",
        ),
    ),
    # Another chart, of the last column of the bus chart's rows, starting 3 cells after them,
    # not the 1 its `headerCount` says: it would match the bus chart, were any offset enough.
    exported_chart(
        exported_series(0, "Sheet2!$D$2:$D$2", "Sheet2!$D$1:$D$1", name="Diesel in Europe"),
        exported_series(1, "Sheet2!$D$3:$D$3", "Sheet2!$D$1:$D$1", name="Diesel in North America"),
    ),
    exported_chart(
        exported_series(0, "Sheet2!$B$7:$C$7", "Sheet2!$B$6:$C$6", name="Fare in dollars")
    ),
    # Two charts of the same ranges, `hid` and `shown`, which the export cannot tell apart.
    exported_chart(exported_series(0, "Sheet2!$B$19:$C$19", "Sheet2!$B$18:$C$18", name="Old")),
    exported_chart(exported_series(0, "Sheet2!$B$19:$C$19", "Sheet2!$B$18:$C$18", name="New")),
    # The combination charts' columns and lines, and what they are for, which only this says.
    exported_chart(
        exported_series(
            0,
            "Sheet2!$F$2:$F$8",
            "Sheet2!$E$2:$E$8",
            name_cell="Sheet2!$F$1",
            colors={1: "990000", 3: "FF0000"},
        ),
        lines=(
            exported_series(1, "Sheet2!$G$2:$G$8", "Sheet2!$E$2:$E$8", name_cell="Sheet2!$G$1"),
        ),
    ),
    # A range that runs to the bottom of the sheet, which the export ends somewhere, unnamed.
    exported_chart(
        exported_series(0, "'Riders'' Log'!$B$2:$B$1000", "'Riders'' Log'!$A$2:$A$1000")
    ),
]
"""The charts in the costs spreadsheet's export; it has none of `mode`'s ranges."""


def spreadsheet_export(spreadsheet_id: str) -> bytes:
    """The spreadsheet as Drive exports it, an `.xlsx` file with each chart in its own part."""
    assert spreadsheet_id == COSTS
    out = BytesIO()
    with ZipFile(out, "w") as book:
        book.writestr("xl/workbook.xml", "<workbook/>")
        for number, chart in enumerate(EXPORTED_CHARTS, start=1):
            book.writestr(f"xl/charts/chart{number}.xml", chart)
    return out.getvalue()


LINKED = {
    "io.cost": (COSTS, 101),
    "io.riders": (COSTS, 102),
    "io.pie": (COSTS, 103),
    "io.fares": (COSTS, 104),
    "io.block": (COSTS, 105),
    "io.gone": (COSTS, 999),
    "io.locked": (LOCKED, 1),
    "io.old": (COSTS, 101),
    "io.stacked": (COSTS, 106),
    "io.right": (COSTS, 107),
    "io.hid": (COSTS, 108),
    "io.shown": (COSTS, 111),
    "io.mode": (COSTS, 109),
    "io.mixed": (COSTS, 110),
    "io.open": (COSTS, 112),
    "io.turned": (COSTS, 113),
    "io.combo": (COSTS, 114),
    "io.area": (COSTS, 115),
    "io.centered": (COSTS, 117),
    "io.unlabeled": (COSTS, 116),
}

ALT = {"io.riders": "Weekday and weekend riders by year"}
"""What the writer described a picture as in Docs; the rest of the charts have no alt text."""


def second_image() -> JsonObject:
    """A paragraph of two pictures, the second a chart that cannot be drawn."""
    return {
        "paragraph": {
            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
            "elements": [
                {"inlineObjectElement": {"inlineObjectId": "io.beside"}},
                {"inlineObjectElement": {"inlineObjectId": "io.second"}},
            ],
        }
    }


CREDITS = {"io.mode": "Somebody Else"}
"""The charts credited to someone but ETA, which the others, credited to ETA, are not."""


def linked_document(sources: bool = True, *, captions: bool = True) -> JsonObject:
    """A draft with a figure for each linked chart, each captioned and credited,
    and named by a `Source:` line unless not `sources`."""
    content: list[JsonObject] = []
    for object_id in LINKED:
        name = object_id.removeprefix("io.")
        content += [
            para(f"About {name}", "HEADING_2"),
            image(object_id),
            *([field(f"Source: {name}.png")] if sources else []),
            *([para(f"What {name} shows.")] if captions else []),
            field(f"Credit: {CREDITS.get(object_id, 'ETA')}"),
        ]
    content += [
        para("About two", "HEADING_2"),
        second_image(),
        field("Source: two.png"),
        para("What two shows."),
        field("Credit: ETA"),
    ]
    objects = {object_id: ALT.get(object_id, "") for object_id in LINKED}
    document = drafted(
        content, objects={**objects, "io.beside": "A tram at a stop", "io.second": ""}
    )
    linked = {**LINKED, "io.second": (COSTS, 103)}
    for object_id, (spreadsheet_id, chart_id) in linked.items():
        embedded = document["inlineObjects"][object_id]["inlineObjectProperties"]
        embedded["embeddedObject"]["linkedContentReference"] = {
            "sheetsChartReference": {"spreadsheetId": spreadsheet_id, "chartId": chart_id}
        }
        # Docs titles every chart it links "Chart", which is not the writer's alt text.
        embedded["embeddedObject"]["title"] = "Chart"
    return document


def texts(svg: Path) -> list[str]:
    return [t.text or "" for t in ElementTree.parse(svg).iter(f"{{{SVG_NAMESPACE}}}text")]


@pytest.mark.usefixtures("empty_build_cache")
def test_linked_charts_are_fetched_saved_and_drawn_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each drawable chart is drawn from the sheet, its rows or its columns alike,
    and each other keeps Docs' picture, with a warning saying why.

    Built offline from the saved response alone, so the saved record is all a rebuild needs.
    The pictures are recorded as flat as a chart, as Docs' PNGs of these are,
    so the drawn ones are not then asked for an `SVG:` line, and the rest still are.

    Then fetched again with Drive saying the document is unedited, and the sheet changed:
    the charts are read again anyway, a chart Sheets answers for with a 404 is recorded unread,
    and one it cannot answer for at all, a timeout, keeps what the last fetch saved.
    """
    document = linked_document()
    document["format"] = RESPONSE_FORMAT

    def whole_document(doc_id: str, suggestions: str = "rejected") -> JsonObject:
        return {"tabs": []}

    def one_tab(whole: JsonObject, wanted: str | None) -> JsonObject:
        return document

    def unasked(doc_id: str) -> str | None:
        return "2026-01-01T00:00:00Z"

    monkeypatch.setattr("eta_publish.fetch._ambient_credentials", lambda: object())
    monkeypatch.setattr("eta_publish.fetch.fetch_document", whole_document)
    monkeypatch.setattr("eta_publish.fetch.select_tab", one_tab)
    monkeypatch.setattr("eta_publish.fetch.modified_time", unasked)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_charts", spreadsheet_charts)
    monkeypatch.setattr("eta_publish.fetch.formatted_values", formatted_values)
    monkeypatch.setattr("eta_publish.fetch.hidden_dimensions", hidden_dimensions)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_export", spreadsheet_export)
    capsys.readouterr()
    fetched = fetch("https://docs.google.com/document/d/abc/edit")
    # A refusal is how the chart is, so it is recorded unread without a word about it.
    assert "`io.locked`" not in capsys.readouterr().err
    saved = tmp_path / "saved-doc.json"
    saved.write_text(json.dumps(fetched))
    # As a response saved before charts were read from Sheets has nothing of one.
    del fetched["linkedCharts"]["io.old"]
    # And one saved before the spreadsheet's export was read has nothing of that.
    for key in ("exported", "exportFailed", "names"):
        del fetched["linkedCharts"]["io.open"][key]

    images: dict[str, dict[str, object]] = {
        object_id: {"file": f"{object_id.removeprefix('io.')}.png", "flatness": 0.99}
        for object_id in LINKED
    }
    images["io.beside"] = {"file": "two.png"}
    site, dest = build(tmp_path, fetched, images=images)

    published = "so the picture Docs has of it is published"
    refused = (
        "access denied. Either the account you authorized cannot open this, "
        "or an API is not enabled for the OAuth project.\nOk"
    )

    by_cells = (
        "is drawn with each series named by its cells, which may not be the names its legend has"
    )
    ambiguous = (
        f"the chart `shown` from Sheets {by_cells}, since the spreadsheet's export "
        "has 2 charts that plot the ranges this one does, so which of them is this one is not known"
    )

    area = (
        f"the chart `area` from Sheets cannot be drawn, {published}: its series `'Sheet2'!G1:G8` "
        "is drawn as `area`, and this draws a combination chart's series only as columns or lines"
    )

    centered = (
        f"the chart `centered` from Sheets cannot be drawn, {published}: its series "
        "`'Sheet2'!F1:F8` places its value labels `center`, "
        "which this does not draw for a `column` chart's series"
    )

    def unlabeled(why: str) -> str:
        return (
            f"the chart `unlabeled` from Sheets cannot be drawn, {published}: "
            "Sheets does not say what its values are for, which the spreadsheet's export would, "
            f"but it {why}"
        )

    def no_svg(name: str) -> str:
        return (
            f"the image `{name}` is credited to ETA and looks like a chart, "
            "but has no `SVG:` line; link the chart's SVG on one under it, "
            "so the SVG publishes instead of the raster"
        )

    untitled = (
        "the chart `riders` from Sheets has no title, so it is drawn without one; "
        "set the chart's title in Sheets"
    )
    assert warned(site) == [
        "2 images share one paragraph; only the first becomes a figure",
        untitled,
        f"the chart `pie` from Sheets cannot be drawn, {published}: "
        "it is a `pie` chart, and this draws only column, bar, and line charts, "
        "and combinations of columns and lines",
        f"the chart `fares` from Sheets cannot be drawn, {published}: "
        "`n/a` in `'Sheet2'!A7:C7` is not a number",
        f"the chart `block` could not be read from Sheets, {published}: "
        "the range 'Sheet2'!A11:C12 the chart plots is neither one row nor one column",
        f"the chart `gone` could not be read from Sheets, {published}: "
        "the spreadsheet has no such chart any more",
        f"the chart `locked` could not be read from Sheets, {published}: {refused}",
        "the chart `old` is linked from Sheets, but nothing was saved of it to draw it from, "
        f"{published}; build it online to read the chart",
        f"the chart `stacked` from Sheets cannot be drawn, {published}: "
        "it is stacked, and this draws only charts that are not",
        f"the chart `right` from Sheets cannot be drawn, {published}: "
        "it plots a series against its right axis, and this draws only one axis",
        f"the chart `hid` from Sheets cannot be drawn, {published}: "
        "it leaves out the hidden rows or columns of `'Sheet2'!A19:C19`, "
        "which this does not know to do",
        ambiguous,
        f"the chart `mode` from Sheets {by_cells}, since the spreadsheet's export "
        "has no chart that plots the ranges this one does",
        f"the chart `mixed` from Sheets cannot be drawn, {published}: "
        "its numbers are written with different units, `$, %`, which one axis cannot show",
        f"the chart `open` from Sheets {by_cells}, since the spreadsheet's export "
        "was not read when this was saved; build it online to read it",
        f"the chart `turned` from Sheets cannot be drawn, {published}: "
        "it leaves out the hidden rows or columns of `'Riders'' Log'!A30:A32`, "
        "which this does not know to do",
        area,
        centered,
        unlabeled("has no chart that plots the ranges this one does"),
        *[
            no_svg(name)
            for name in ("pie", "fares", "block", "gone", "locked", "old", "stacked", "right")
            + ("hid", "mixed", "turned", "area", "centered", "unlabeled")
        ],
    ]
    markdown = (dest / "report.md").read_text()
    for drawn in ("cost", "riders", "shown", "mode", "open"):
        assert f"](images/{drawn}.svg)" in markdown
    kept_as_pictures = ("pie", "fares", "block", "gone", "locked", "old", "stacked", "right")
    for kept in (*kept_as_pictures, "hid", "turned", "area", "centered", "unlabeled"):
        assert f"](images/{kept}.png)" in markdown
    # The writer's own alt text where Docs has it, and what is plotted where it has none,
    # even though Docs titles every linked chart "Chart".
    assert "![Weekday and weekend riders by year](images/riders.svg)" in markdown
    assert (
        "![Cost of 12 Meter Buses by Fuel Type: Column chart of Median Cost per Bus "
        "(Europe and North America) for each Fuel Type.](images/cost.svg)"
    ) in markdown

    cost = texts(dest / "images" / "cost.svg")
    assert "Cost of 12 Meter Buses by Fuel Type" in cost
    assert [t for t in cost if t and not t.startswith("$") and "Cost of" not in t] == [
        "BEB",
        "CNG",
        "Diesel",
        "Fuel Type",
        "Median Cost per Bus",
        "Europe",
        "North America",
        "etany.org",
    ]
    assert {"$0", "$1,000,000"} <= set(cost)

    riders = texts(dest / "images" / "riders.svg")
    # Placed by year, so 2024, which has no row, is labeled between 2023 and 2025;
    # and the riders' commas are on the axis.
    # Named as the export says, the one by a cell that is not the series' own first cell.
    assert {"Weekday riders", "Weekend", "Year", "2023", "2024", "2025", "1,000"} <= set(riders)
    assert "Weekday" not in riders
    # Named by its cell, as the export would, which has it unnamed.
    assert {"Open", "Weekday", "Year"} <= set(texts(dest / "images" / "open.svg"))

    # Bars lie flat: the categories are down the left axis, titled `Mode`, and the numbers across.
    mode = texts(dest / "images" / "mode.svg")
    assert {"Riders by Mode", "Mode", "Riders", "Bus", "Rail", "0", "3,000"} <= set(mode)
    # Credited to someone else, it is not given ETA's logo, as the ones credited to ETA are.
    assert "etany.org" not in mode
    assert "![Riders by Mode: Bar chart of Riders for each Mode.](images/mode.svg)" in markdown

    # Columns and a line, for the cities the export says they are for, the empty rows left out;
    # the two columns set apart in their colors, the theme's one as the export says it.
    assert (
        "![Monthly Passes: Column and line chart of Pass Ratio and Average for each City.]"
        "(images/combo.svg)"
    ) in markdown
    combo_svg = dest / "images" / "combo.svg"
    assert [t for t in texts(combo_svg) if t and not t.isdigit()] == [
        "Prague",
        "Berlin",
        "Oslo",
        "New York",
        "London",
        "City",
        "Pass Ratio",
        "Average",
        "Monthly Passes",
        "etany.org",
    ]
    drawn = combo_svg.read_text()
    assert "fill: #990000" in drawn
    assert "fill: #ff0000" in drawn
    # Each column's value written above it in bold, in the color of its bar: the two set apart
    # in theirs, the rest in the series'; and none on the line, which says it has none.
    labels = [
        (text.text, text.get("style", ""))
        for text in ElementTree.parse(combo_svg).iter(f"{{{SVG_NAMESPACE}}}text")
        if "text-anchor: middle" in text.get("style", "") and (text.text or "").isdigit()
    ]
    assert [(value, "font-weight: 700" in style) for value, style in labels] == [
        (value, True) for value in ("12", "16", "18", "50", "50")
    ]
    assert [style.rpartition("fill: ")[2] for _, style in labels] == [
        "#257de0",
        "#990000",
        "#257de0",
        "#ff0000",
        "#257de0",
    ]
    # And none beside the line's points, which write no values.
    assert "29" not in texts(combo_svg)
    # The average a line, in the second series' color, not a column, which has no stroke.
    assert "stroke: #f47230" in drawn

    # Hidden rows do not matter to a chart that plots them.
    assert {"Shown", "Fare", "2024", "2025"} <= set(texts(dest / "images" / "shown.svg"))

    # Drive says it is unedited, and the fares were corrected in the sheet since.
    def unedited(doc_id: str, suggestions: str = "rejected") -> JsonObject:
        raise AssertionError("a document Drive says is unedited is not fetched again")

    def edited_values(spreadsheet_id: str, ranges: list[str]) -> object:
        if "'Sheet2'!A1:D1" in ranges:
            raise HttpError(Response({"status": "404"}), b"", uri="https://sheets.example")
        if "'Riders'' Log'!A1:A4" in ranges:
            raise TimeoutError("timed out")
        if "'Sheet2'!A18:C18" in ranges:
            raise HttpError(Response({"status": "503"}), b"", uri="https://sheets.example")
        if "'Sheet2'!A20:C20" in ranges:
            # An answer that is not the one asked for will not be a better one next time.
            nothing: list[JsonObject] = []
            return {"valueRanges": nothing}
        return formatted_values(spreadsheet_id, ranges)

    monkeypatch.setattr("eta_publish.fetch.fetch_document", unedited)
    monkeypatch.setattr("eta_publish.fetch.formatted_values", edited_values)

    def flaky_charts(spreadsheet_id: str) -> object:
        # The spreadsheet the account was refused is down, which may pass, unlike the refusal.
        if spreadsheet_id == LOCKED:
            raise HttpError(Response({"status": "503"}), b"", uri="https://sheets.example")
        return spreadsheet_charts(spreadsheet_id)

    monkeypatch.setattr("eta_publish.fetch.spreadsheet_charts", flaky_charts)

    def slow_export(spreadsheet_id: str) -> bytes:
        raise TimeoutError("timed out")

    # Drive cannot answer for the export, which may pass, so each chart is matched again
    # to the chart in the export the last fetch matched it to.
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_export", slow_export)
    monkeypatch.setitem(VALUES, "'Sheet2'!A7:C7", [["Fare", "$2.90", "$3.20"]])
    capsys.readouterr()
    again = fetch("https://docs.google.com/document/d/abc/edit", cached=saved)
    told = capsys.readouterr().err
    assert (
        "could not read the chart `io.riders` from Sheets, so keeping what the last build "
        "read of it: timed out"
    ) in told
    assert "the chart `io.shown` from Sheets, so keeping what the last build read of it" in told
    # A chart the last build could not read either is not said to have been read.
    assert (
        "could not read the chart `io.locked` from Sheets, and the last build could not "
        "either, so it stays unread: the API returned 503"
    ) in told
    assert "`io.mode`" not in told
    assert (
        "could not read the export of the spreadsheet the chart `io.fares` is linked from, "
        "so matching it to what the last build read of it: timed out"
    ) in told

    (tmp_path / "again").mkdir()
    site, dest = build(tmp_path / "again", again, images=images)
    unread = f"{published}: not found, or the account you authorized cannot open it."
    assert warned(site) == [
        "2 images share one paragraph; only the first becomes a figure",
        f"the chart `cost` could not be read from Sheets, {unread}",
        untitled,
        f"the chart `pie` from Sheets cannot be drawn, {published}: "
        "it is a `pie` chart, and this draws only column, bar, and line charts, "
        "and combinations of columns and lines",
        f"the chart `block` could not be read from Sheets, {published}: "
        "the range 'Sheet2'!A11:C12 the chart plots is neither one row nor one column",
        f"the chart `gone` could not be read from Sheets, {published}: "
        "the spreadsheet has no such chart any more",
        f"the chart `locked` could not be read from Sheets, {published}: {refused}",
        f"the chart `old` could not be read from Sheets, {unread}",
        f"the chart `stacked` from Sheets cannot be drawn, {published}: "
        "it is stacked, and this draws only charts that are not",
        f"the chart `right` from Sheets cannot be drawn, {published}: "
        "it plots a series against its right axis, and this draws only one axis",
        f"the chart `hid` from Sheets cannot be drawn, {published}: "
        "it leaves out the hidden rows or columns of `'Sheet2'!A19:C19`, "
        "which this does not know to do",
        ambiguous,
        f"the chart `mode` could not be read from Sheets, {published}: "
        "asked for 2 ranges of values and was given 0",
        f"the chart `mixed` from Sheets cannot be drawn, {published}: "
        "its numbers are written with different units, `$, %`, which one axis cannot show",
        f"the chart `turned` from Sheets cannot be drawn, {published}: "
        "it leaves out the hidden rows or columns of `'Riders'' Log'!A30:A32`, "
        "which this does not know to do",
        area,
        centered,
        # Matched to nothing the last time either, so the export's failure is why this time.
        unlabeled("could not be read: timed out"),
        *[
            no_svg(name)
            for name in ("cost", "pie", "block", "gone", "locked", "old", "stacked", "right")
            + ("hid", "mixed", "turned", "area", "centered", "unlabeled")
        ],
    ]
    # The sheet's edit reached a chart it was read for, though the document was reused.
    assert "](images/fares.svg)" in (dest / "report.md").read_text()
    # Named as the export the last fetch read says, though it could not be read this time.
    assert "Fare in dollars" in texts(dest / "images" / "fares.svg")
    # And the one that could not be read is the chart the last fetch saved, drawn as before.
    assert texts(dest / "images" / "riders.svg") == riders


def fetched(document: JsonObject, monkeypatch: pytest.MonkeyPatch) -> JsonObject:
    """`document` as the fetch saves it, with what Sheets says of its charts."""
    document["format"] = RESPONSE_FORMAT

    def whole_document(doc_id: str, suggestions: str = "rejected") -> JsonObject:
        return {"tabs": []}

    def one_tab(whole: JsonObject, wanted: str | None) -> JsonObject:
        return document

    def unasked(doc_id: str) -> str | None:
        return "2026-01-01T00:00:00Z"

    monkeypatch.setattr("eta_publish.fetch._ambient_credentials", lambda: object())
    monkeypatch.setattr("eta_publish.fetch.fetch_document", whole_document)
    monkeypatch.setattr("eta_publish.fetch.select_tab", one_tab)
    monkeypatch.setattr("eta_publish.fetch.modified_time", unasked)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_charts", spreadsheet_charts)
    monkeypatch.setattr("eta_publish.fetch.formatted_values", formatted_values)
    monkeypatch.setattr("eta_publish.fetch.hidden_dimensions", hidden_dimensions)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_export", spreadsheet_export)
    return fetch("https://docs.google.com/document/d/abc/edit")


@pytest.mark.usefixtures("empty_build_cache")
def test_a_linked_chart_with_no_source_line_is_named_for_its_title_in_sheets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sheets says what the chart is called, so it needs no `Source:` line to be named,
    whether it can be drawn or only its picture published.
    One Sheets could not answer for, or gives no title, is still unnamed.
    Its title in italics links it, as a charted table's does."""
    document = linked_document(sources=False)
    italic: JsonObject = {"italic": True}
    document["body"]["content"].append(
        rich("See ", ("Riders by Mode", italic), " and ", ("Share by Mode", italic), ".")
    )
    doc = parse(fetched(document, monkeypatch))
    check(doc)
    figures = {b.image.object_id: b.image for b in doc.blocks if isinstance(b, Figure)}
    # Drawn, and only pictured, since a pie chart is not drawn.
    assert figures["io.mode"].filename == "Riders_by_Mode"
    assert figures["io.pie"].filename == "Share_by_Mode"
    # Untitled in Sheets, and three Sheets could not answer for.
    unnamed = ["io.riders", "io.block", "io.gone", "io.locked"]
    assert [i for i, image in figures.items() if not image.named] == unnamed
    [warning] = [str(w) for w in doc.warnings if w.check is Check.IMAGE_UNNAMED]
    assert warning.startswith("4 images are unnamed")
    assert all(f"`{figures[i].filename}`" in warning for i in unnamed)
    last = doc.blocks[-1]
    assert isinstance(last, Paragraph)
    assert [t.href for t in last.content if isinstance(t, Text) and t.href is not None] == [
        "#Riders_by_Mode",
        "#Share_by_Mode",
    ]


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize("read_sheets", [True, False])
def test_linked_charts_need_no_caption(monkeypatch: pytest.MonkeyPatch, read_sheets: bool) -> None:
    document = linked_document(captions=False)
    doc = parse(fetched(document, monkeypatch) if read_sheets else document)
    check(doc)

    assert not any(w.check is Check.IMAGE_WITHOUT_CAPTION for w in doc.warnings)


def test_a_linked_chart_has_its_values_in_a_table_under_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """As the sheet shows them, commas and all, with nothing for an empty cell,
    each series named as the chart names it, and nothing under a chart only pictured.
    Charts side by side have theirs after the row, not in it."""
    doc = parse(fetched(linked_document(), monkeypatch))
    figures = {b.image.object_id: b for b in doc.blocks if isinstance(b, Figure)}
    cost, riders, pie = (figures[f"io.{name}"] for name in ("cost", "riders", "pie"))
    doc.image_files = {i: f"{figure.image.filename}.png" for i, figure in figures.items()}

    doc.blocks = [cost, pie]
    table = """\
| Fuel Type | Europe | North America |
| --- | --- | --- |
| BEB | $802,293 | $1,168,006 |
| CNG | $457,044 | $703,618 |
| Diesel | $352,615 |  |
"""
    markdown = MarkdownEmitter().emit(doc)
    assert table in markdown
    assert markdown.count("| --- |\n") == 1
    assert "$1,168,006" in TypstEmitter(site_url=HOST).emit(doc).replace("\\", "")

    # After some text, since a first figure leads the page instead.
    doc.blocks = [Paragraph([Text("Two charts:")]), cost, riders]
    page = HtmlEmitter(inline_css=False, site_url=HOST).emit(doc)
    row = page.index('class="figure-row"')
    assert page.count("<figure", row) == 2
    assert page.count("Data Table") == 2
    assert page.rindex("</figure>") < page.index("Data Table")
    assert page.index("$802,293") < page.index("1,350")


def noted(
    monkeypatch: pytest.MonkeyPatch, notes: dict[str, list[JsonObject]], *, captions: bool = True
) -> Document:
    """The linked document as fetched and parsed, with `notes` right under each picture."""
    document = linked_document(captions=captions)
    content: list[JsonObject] = []
    for item in document["body"]["content"]:
        content.append(item)
        for element in item.get("paragraph", {}).get("elements", []):
            shown = element.get("inlineObjectElement", {}).get("inlineObjectId", "")
            content += notes.get(shown, [])
    document["body"]["content"] = content
    return parse(fetched(document, monkeypatch))


def linked_figure(doc: Document, object_id: str) -> tuple[Figure, Plot]:
    [figure] = [b for b in doc.blocks if isinstance(b, Figure) and b.image.object_id == object_id]
    assert figure.image.plot is not None
    return figure, figure.image.plot


@pytest.mark.usefixtures("empty_build_cache")
def test_reference_lines_under_a_linked_chart_are_drawn_across_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Beside the caption and credit, in a paragraph of their own or one they share;
    the columns set apart keep their colors, the table of values its columns,
    and alt text written in Docs its words."""
    plain = noted(monkeypatch, {}, captions=False)
    doc = noted(
        monkeypatch,
        {
            "io.combo": [
                field("Reference: Goal, 40"),
                field("Passes by city.\vReference: Usual, 20–30\vCredit: ETA"),
                field("Reference: Most, 60"),
            ],
            "io.riders": [field("Reference: Goal, 1,400")],
        },
        captions=False,
    )
    shared, *others = [str(w) for w in doc.warnings]
    assert "`Shift+Enter`" in shared
    assert others == [str(w) for w in plain.warnings]
    figure, plot = linked_figure(doc, "io.combo")
    before, bare = linked_figure(plain, "io.combo")
    assert plot.references == (
        Reference("Goal", 40.0),
        Reference("Usual", 20.0, 30.0),
        Reference("Most", 60.0),
    )
    assert [t.text for t in figure.caption if isinstance(t, Text)] == ["Passes by city."]
    assert "".join(t.text for t in figure.credit if isinstance(t, Text)).startswith("Credit: ETA")
    assert figure.image.filename == before.image.filename
    assert figure.data == before.data
    assert figure.image.alt == before.image.alt.removesuffix(".") + (
        " with a reference line, Goal, at 40, a reference range, Usual, from 20 to 30, "
        "and a reference line, Most, at 60."
    )
    drawn, undrawn = chart_svg(plot).decode(), chart_svg(bare).decode()
    for name in ("Goal", "Usual", "Most"):
        assert f">{name}<" in drawn
    assert 'id="reference-1"' in drawn
    for color in ("#990000", "#ff0000"):
        assert drawn.count(color) == undrawn.count(color) > 0
    assert "references" not in plot_key(bare)

    riders, plot = linked_figure(doc, "io.riders")
    assert plot.references == (Reference("Goal", 1400.0),)
    assert riders.image.alt == ALT["io.riders"]


def test_a_reference_line_a_linked_chart_cannot_draw_is_warned_about_and_never_its_caption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One that cannot be read, one under a chart only pictured,
    and one under an ordinary picture."""
    lines = [field("Reference: Goal, lots")]
    doc = noted(monkeypatch, {"io.combo": lines, "io.pie": lines, "io.beside": lines})
    assert [str(w) for w in doc.warnings if w.check.value.startswith("reference")] == [
        "`Reference:` line under a linked chart published as the picture Docs has of it, "
        "dropped: `Reference: Goal, lots`",
        "the `Reference:` line under the chart headed `City | Pass Ratio | Average` "
        "cannot be read, so the chart is drawn without it: "
        "`lots` is not a number; write one value, like `30`, or a range, like `20–30`",
        "`Reference:` line not directly under a chart, dropped: `Reference: Goal, lots`",
    ]
    captions = [
        "".join(t.text for t in b.caption if isinstance(t, Text))
        for b in doc.blocks
        if isinstance(b, Figure)
    ]
    assert len(captions) == len(LINKED) + 1
    assert all(c.startswith("What ") for c in captions)


@pytest.mark.usefixtures("empty_build_cache")
def test_the_average_of_a_linked_charts_one_series_is_computed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With nothing added to its table of values; a chart of two series says to write it out."""
    average = [field("Reference: Average")]
    doc = noted(monkeypatch, {"io.open": average, "io.combo": average})
    figure, plot = linked_figure(doc, "io.open")
    [drawn] = plot.references
    assert drawn.low == 1350
    assert "Average (1,350)" in ElementTree.fromstring(chart_svg(plot)).itertext()
    assert figure.image.alt.endswith("with a reference line, Average, at 1,350.")
    assert figure.data is not None
    assert {len(row) for row in figure.data.rows} == {2}
    [warning] = [str(w) for w in doc.warnings if w.check is Check.REFERENCE_UNREADABLE]
    assert "`City | Pass Ratio | Average`" in warning
    assert "needs a chart of one series, and this one has `2`" in warning


@pytest.mark.usefixtures("empty_build_cache")
def test_a_spreadsheet_is_exported_again_only_once_it_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    version = ["4"]
    book = [BOOK]
    exports: list[str] = []

    def drive_file(file_id: str, fields: str) -> dict[str, object]:
        if not version[0]:
            raise TimeoutError("timed out")
        return {"version": version[0]}

    def charts_now(spreadsheet_id: str) -> object:
        return book[0]

    def export(spreadsheet_id: str) -> bytes:
        exports.append(version[0])
        return spreadsheet_export(spreadsheet_id)

    monkeypatch.setattr("eta_publish.fetch._drive_file", drive_file)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_charts", charts_now)
    monkeypatch.setattr("eta_publish.fetch.formatted_values", formatted_values)
    monkeypatch.setattr("eta_publish.fetch.hidden_dimensions", hidden_dimensions)
    monkeypatch.setattr("eta_publish.fetch.spreadsheet_export", export)

    def read() -> str:
        """The name of a series that only the export says."""
        charts = linked_charts({COSTS: [("io.fares", LINKED["io.fares"][1])]}, {})
        [name] = charts["io.fares"]["names"]
        return name

    assert [read(), read()] == ["Fare in dollars", "Fare in dollars"]
    assert exports == ["4"]
    # An edit Drive has the number of.
    version[0] = "5"
    fares = [chart.replace("Fare in dollars", "Fare") for chart in EXPORTED_CHARTS]
    monkeypatch.setattr("test_linked_charts.EXPORTED_CHARTS", fares)
    assert [read(), read()] == ["Fare", "Fare"]
    assert exports == ["4", "5"]
    # And one to a chart that it doesn't yet.
    edited: JsonObject = copy.deepcopy(BOOK)
    edited["sheets"][0]["charts"][0]["spec"]["title"] = "Renamed"
    book[0] = edited
    assert [read(), read()] == ["Fare", "Fare"]
    assert exports == ["4", "5", "5"]
    # Exported every time while Drive can't say.
    version[0] = ""
    assert [read(), read()] == ["Fare", "Fare"]
    assert exports == ["4", "5", "5", "", ""]
