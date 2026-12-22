"""A chart linked from Google Sheets, drawn from the sheet's own values as a `Chart:` table is.

Docs places a chart from Sheets as a picture of it, a PNG,
with a reference to the spreadsheet and the chart in it.
The fetch asks Sheets for the chart's spec and the values it plots,
and records them in the saved response, `doc.json`, under `linkedCharts`,
by the inline object's id, so a build from the saved response draws the same chart.
They are asked for on every fetch, even of a document Drive says is unedited,
since editing the sheet does not edit the document.

Each series and the domain, what the values are for, is one row or one column of the sheet,
read along its length, so a chart whose series run along rows and one whose series run down columns
are read alike; which it is comes from the shape of each range.
The first `headerCount` cells of each name it, as a table's header row names its columns,
unless the spreadsheet's `.xlsx` export from Drive names it otherwise.
The spec Sheets answers with has no series' names: a legend label typed in the chart editor
is only in the export, which names each series in the chart's own words or by a cell.
The export has no chart ids, so the chart in it is found by the ranges it plots,
and where no chart there, or more than one, plots the linked chart's ranges,
or the export cannot be read, the cells name the series, with a warning saying so.

A combination chart draws each series as its own mark, columns or lines, in one plot.
Where its spec says nothing of what the values are for, as a combination chart's may not,
the export's chart does, and so does the color of a single bar or point the chart sets apart,
where the spec says it only as a color of the spreadsheet's theme.
Rows at the end with nothing in them, of a range running past the sheet's values, are not drawn.

A chart this cannot draw keeps the picture Docs has of it, with a warning saying why:
a kind other than columns, bars, lines, or a combination of columns and lines,
a spreadsheet or chart that cannot be read,
a range that is neither a row nor a column, a cell that is not a number,
numbers in different units, or a setting it does not draw:
stacked bars, a series on the right axis, or hidden rows or columns the chart leaves out.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from io import BytesIO
from itertools import takewhile
from typing import TypedDict
from xml.etree.ElementTree import Element, ParseError, fromstring
from zipfile import BadZipFile, ZipFile

from .charts import SERIES_COLORS, VALUE_LABEL_PLACEMENTS, Unplottable, number
from .docs_json import JsonObject
from .json_values import json_list, json_number, json_object, json_str
from .nodes import Block, ChartKind, Labels, Paragraph, Plot, Series, Shown, Table, Text, Unit
from .routes import spoken

LINKED_CHARTS = "linkedCharts"
"""The key of the saved response the charts' records are under."""

KINDS = {"COLUMN": ChartKind.COLUMN, "BAR": ChartKind.BAR, "LINE": ChartKind.LINE}
"""Each `basicChart.chartType` this draws, and what it draws it as, but for `COMBO`."""

COMBO = "COMBO"
"""The `basicChart.chartType` of a chart whose series each say how they are drawn."""

MARKS = {"COLUMN": ChartKind.COLUMN, "LINE": ChartKind.LINE}
"""Each `BasicChartSeries.type` of a combination chart this draws, and what it draws it as."""

VALUE_AXES = {ChartKind.BAR: "BOTTOM_AXIS"}
"""The axis the values are read along, where it is not the left one."""

CATEGORY_AXES = {ChartKind.BAR: "LEFT_AXIS"}
"""The axis the domain is along, where it is not the bottom one."""


class ChartRange(TypedDict):
    """The cells of a chart's domain or one of its series, along the row or column they fill."""

    range: str
    """Where they are, in A1 notation, as a warning names them."""

    cells: list[str]
    """What each cell shows, as the sheet formats it, `$1,500` and all; empty where it is."""


class ExportedSeries(TypedDict):
    """A series of a chart in the spreadsheet's `.xlsx` export, as its `<c:ser>` says it."""

    values: str
    """The cells of its values, as the export writes them, such as `Sheet2!$B$2:$G$2`.
    Without the cells at the start that name it, which `name` or `nameCell` says instead."""

    categories: str
    """The cells of what its values are for, written the same way, or nothing where it says none."""

    name: str
    """Its name in the chart's own words, `<c:tx><c:v>`, or nothing where it has none."""

    nameCell: str
    """The cell its name is read from, `<c:tx><c:strRef>`, or nothing where it has none."""

    colors: dict[str, str]
    """The color of each value the chart sets apart, by its index from 0 among the values,
    as `#990000`: each `<c:dPt>` with a color of its own."""


class SeriesLabels(TypedDict):
    """A series' `dataLabel`: whether and how it writes its values beside its marks."""

    type: str
    """What it writes, such as `DATA` for each value or `NONE`, or nothing where it says none."""

    placement: str
    """Where, such as `OUTSIDE_END`, or nothing where the series does not say."""

    bold: bool
    """Whether its `textFormat` is bold."""


class ExportedChart(TypedDict):
    """A chart in the spreadsheet's `.xlsx` export: its series, in the order it plots them."""

    series: list[ExportedSeries]


class LinkedChart(TypedDict):
    """What the fetch recorded of a chart linked from Sheets, as `doc.json` saves it."""

    spreadsheetId: str
    chartId: int

    failed: str
    """Why the chart could not be read from Sheets, or nothing where it was."""

    title: str
    chartType: str
    """`basicChart.chartType`, such as `COLUMN`,
    or for any other kind of chart the key its spec holds it under, such as `pieChart`."""

    axes: dict[str, str]
    """Each axis's title, by its position, such as `BOTTOM_AXIS`."""

    headerCount: int | None
    """How many cells at the start of each range name it, or `None` where the chart does not say."""

    stackedType: str
    """`basicChart.stackedType`, such as `STACKED`, or nothing where the chart does not say."""

    rightAxis: bool
    """Whether any series is plotted against the right axis."""

    hidden: list[str]
    """Each range with a row or column the chart leaves out for being hidden or filtered."""

    domains: list[ChartRange]
    series: list[ChartRange]

    exported: ExportedChart | None
    """The chart in the spreadsheet's export that is this one, its series in `series`' order,
    or `None` where none is. Kept so a fetch that cannot read the export can match it again."""

    exportFailed: str
    """Why no chart in the export is this one, as the end of a sentence about the export,
    or nothing where one is, or where the chart is not one this draws, which needs none."""

    names: list[str]
    """Each series' name as the export says it, in `series`' order; nothing where it says none.
    Empty where no chart in the export is this one."""

    types: list[str]
    """Each series' `type`, such as `LINE`, in `series`' order; nothing where it says none.
    Only a combination chart's say how each is drawn."""

    colors: list[dict[str, str]]
    """The color of each value each series sets apart, by its index from 0 among the values,
    as `#990000`, in `series`' order: its `styleOverrides`."""

    labels: list[SeriesLabels]
    """Each series' value labels, in `series`' order: its `dataLabel`.
    Empty in a record saved before they were read, which is read as none having them."""


type Values = Callable[[list[str]], object]
"""What Sheets says the cells of each range show, as `spreadsheets.values.batchGet` answers."""

type Hidden = Callable[[list[str]], object]
"""Which rows and columns of each range are hidden, as `spreadsheets.get` answers for ranges."""

type Exported = Callable[[], list[ExportedChart] | str]
"""The charts in the spreadsheet's `.xlsx` export, read only when asked for,
or why they cannot be, as the end of a sentence about the export."""

NO_LABELS = {"", "NONE", "DATA_LABEL_TYPE_UNSPECIFIED"}
"""What a series' `dataLabel.type` says where it writes no labels on its values."""

UNSAID_STRATEGIES = {"", "CHART_HIDDEN_DIMENSION_STRATEGY_UNSPECIFIED"}
"""Where the chart does not say which hidden rows and columns it skips.

Read as skipping them, the conservative reading: the API reference does not say what Sheets does,
and the PNG is the safe side, where a hidden row would be plotted wrongly.
"""


def chart_reference(embedded: JsonObject) -> tuple[str, int] | None:
    """The spreadsheet and chart an inline object's embedded object is linked from, if any."""
    reference = embedded.get("linkedContentReference", {}).get("sheetsChartReference")
    if reference is None:
        return None
    return json_str(reference.get("spreadsheetId")), int(json_number(reference.get("chartId")))


def failed(spreadsheet_id: str, chart_id: int, why: str) -> LinkedChart:
    """The record of a chart that could not be read, saying why."""
    return LinkedChart(
        spreadsheetId=spreadsheet_id,
        chartId=chart_id,
        failed=why,
        title="",
        chartType="",
        axes={},
        headerCount=None,
        stackedType="",
        rightAxis=False,
        hidden=[],
        domains=[],
        series=[],
        exported=None,
        exportFailed="",
        names=[],
        types=[],
        colors=[],
        labels=[],
    )


UNREAD = "was not read when this was saved; build it online to read it"
"""What a record saved before the spreadsheet's export was read says of it."""


def _required(holder: dict[str, object], key: str) -> object:
    """What `holder` has under `key`, or `ValueError` where Sheets left it out."""
    if key not in holder:
        raise ValueError(f"expected a JSON object with {key}, and it has none")
    return holder[key]


def read_chart(
    spreadsheet_id: str,
    chart_id: int,
    book: object,
    values: Values,
    hidden: Hidden,
    exported: Exported,
) -> LinkedChart:
    """The chart `chart_id` of the spreadsheet `book`, `spreadsheets.get`'s answer,
    with the values of its ranges, which `values` asks Sheets for,
    where the chart skips hidden rows or columns, which of them `hidden` asks Sheets for,
    and its series' names, from the chart in the spreadsheet's export, `exported`, that is it.

    `ValueError` where any answer is not shaped as Sheets shapes it.
    """
    sheets: dict[int, str] = {}
    spec: dict[str, object] | None = None
    for each in json_list(json_object(book).get("sheets", [])):
        sheet = json_object(each)
        properties = json_object(sheet.get("properties", {}))
        sheets[int(json_number(properties.get("sheetId", 0)))] = json_str(
            _required(properties, "title")
        )
        for found in json_list(sheet.get("charts", [])):
            chart = json_object(found)
            if json_number(_required(chart, "chartId")) == chart_id:
                spec = json_object(_required(chart, "spec"))
    if spec is None:
        return failed(spreadsheet_id, chart_id, "the spreadsheet has no such chart any more")
    record = failed(spreadsheet_id, chart_id, "")
    record["title"] = json_str(spec.get("title", ""))
    basic = spec.get("basicChart")
    if basic is None:
        # Not a chart with axes: say which kind it is, and read nothing more.
        record["chartType"] = next((key for key in spec if key.endswith("Chart")), "")
        return record
    basic = json_object(basic)
    record["chartType"] = json_str(basic.get("chartType", ""))
    for each in json_list(basic.get("axis", [])):
        axis = json_object(each)
        if title := json_str(axis.get("title", "")):
            record["axes"][json_str(_required(axis, "position"))] = title
    if "headerCount" in basic:
        record["headerCount"] = int(json_number(basic["headerCount"]))
    record["stackedType"] = json_str(basic.get("stackedType", ""))
    if record["chartType"] not in KINDS and record["chartType"] != COMBO:
        # Not drawn, so its values would be saved for nothing.
        return record

    def sources(holder: object, key: str) -> list[dict[str, object]]:
        source = json_object(_required(json_object(holder), key))
        source_range = json_object(source.get("sourceRange", {}))
        return [json_object(source) for source in json_list(source_range.get("sources", []))]

    all_series = [json_object(series) for series in json_list(basic.get("series", []))]
    record["rightAxis"] = any(series.get("targetAxis") == "RIGHT_AXIS" for series in all_series)
    record["types"] = [json_str(series.get("type", "")) for series in all_series]
    wanted = [sources(domain, "domain") for domain in json_list(basic.get("domains", []))]
    wanted += [sources(series, "series") for series in all_series]
    shapes: list[list[_Shape]] = []
    for grids in wanted:
        shapes.append([])
        for grid in grids:
            sheet_id = int(json_number(grid.get("sheetId", 0)))
            if sheet_id not in sheets:
                return failed(spreadsheet_id, chart_id, "a sheet the chart plots is gone")
            shape = _shape(sheets[sheet_id], grid)
            if shape is None:
                return failed(
                    spreadsheet_id,
                    chart_id,
                    f"the range {_a1(sheets[sheet_id], grid)} the chart plots "
                    "is neither one row nor one column",
                )
            shapes[-1].append(shape)
    domains = len(wanted) - len(all_series)
    headers = int(json_number(basic["headerCount"])) if "headerCount" in basic else None
    match = _match(sheets, wanted, domains, headers, exported)
    # A name the export reads from a cell is asked for with the values, and read after them.
    name_cells: list[str] = []
    if isinstance(match, str):
        record["exportFailed"] = match
    else:
        record["exported"] = match
        if not domains:
            # What the values are for, which a combination chart's spec may not say.
            domain = _exported_domain(sheets, wanted[0][0], match) if wanted else None
            shape = None if domain is None else _shape(sheets[_sheet_id(domain)], domain)
            if domain is not None and shape is not None:
                wanted.insert(0, [domain])
                shapes.insert(0, [shape])
                domains = 1
        for each in match["series"]:
            cell = None if each["name"] else _cells(each["nameCell"])
            if cell is not None:
                name_cells.append(cell.a1())
    every = [shape for group in shapes for shape in group]
    answer = json_object(values([shape.where for shape in every] + name_cells))
    answered = json_list(answer.get("valueRanges", []))
    asked = len(every) + len(name_cells)
    if len(answered) != asked:
        raise ValueError(f"asked for {asked} ranges of values and was given {len(answered)}")
    read = iter(answered)
    ranges: list[ChartRange] = []
    extents: dict[str, int] = {}
    for group in shapes:
        cells: list[str] = []
        for shape in group:
            rows = [json_list(row) for row in json_list(json_object(next(read)).get("values", []))]
            along = shape.cells([[_cell(value) for value in row] for row in rows])
            extents[shape.where] = len(along)
            cells += along
        ranges.append(ChartRange(range=", ".join(shape.where for shape in group), cells=cells))
    if record["exported"] is not None:
        for each in record["exported"]["series"]:
            if each["name"] or _cells(each["nameCell"]) is None:
                record["names"].append(each["name"])
                continue
            rows = [json_list(row) for row in json_list(json_object(next(read)).get("values", []))]
            cells = [_cell(value) for row in rows for value in row]
            record["names"].append(" ".join(cell for cell in cells if cell))
    # After the values, so that a range running to the sheet's edge is asked about
    # only as far as Sheets gave it cells, not for the empty rows after them.
    record["hidden"] = _hidden(spec, every, extents, hidden)
    record["colors"] = [
        _overrides(series, record["exported"]["series"][index] if record["exported"] else None)
        for index, series in enumerate(all_series)
    ]
    record["labels"] = [_labels(series) for series in all_series]
    record["domains"] = ranges[:domains]
    record["series"] = ranges[domains:]
    return record


def _labels(series: dict[str, object]) -> SeriesLabels:
    """What a series' `dataLabel` says of the labels on its values."""
    label = json_object(series.get("dataLabel", {}))
    format_ = json_object(label.get("textFormat", {}))
    return SeriesLabels(
        type=json_str(label.get("type", "")),
        placement=json_str(label.get("placement", "")),
        bold=format_.get("bold") is True,
    )


def _sheet_id(grid: dict[str, object]) -> int:
    return int(json_number(grid.get("sheetId", 0)))


def _exported_domain(
    sheets: dict[int, str], grid: dict[str, object], chart: ExportedChart
) -> dict[str, object] | None:
    """What the values are for, as a `GridRange`, where the export says and the spec does not:
    its first series' `<c:cat>`, from as many cells before as the series starts after `grid`,
    the spec's range of that series, so it has the cells that name the series too.

    `None` where the export says nothing of them either.
    """
    [first, *_] = chart["series"]
    cells = _cells(first["categories"])
    offset = _offset(sheets[_sheet_id(grid)], grid, first["values"])
    ids = {title: sheet_id for sheet_id, title in sheets.items()}
    if cells is None or offset is None or cells.sheet not in ids:
        return None
    if _span(grid, "RowIndex") != 1:
        rows = (cells.first_row - offset, cells.last_row + 1)
        columns = (cells.first_column, cells.first_column + 1)
    else:
        rows = (cells.first_row, cells.first_row + 1)
        columns = (cells.first_column - offset, cells.last_column + 1)
    if rows[0] < 0 or columns[0] < 0:
        return None
    return {
        "sheetId": ids[cells.sheet],
        "startRowIndex": rows[0],
        "endRowIndex": rows[1],
        "startColumnIndex": columns[0],
        "endColumnIndex": columns[1],
    }


def _overrides(series: dict[str, object], exported: ExportedSeries | None) -> dict[str, str]:
    """The color of each value `series`, a `BasicChartSeries`, sets apart, by its index from 0.

    Where the spec gives one only as a color of the spreadsheet's theme,
    which it does not say the colors of, the export's color for that value, where it has one.
    """
    colors: dict[str, str] = {}
    for each in json_list(series.get("styleOverrides", [])):
        override = json_object(each)
        index = str(int(json_number(override.get("index", 0))))
        style = json_object(override.get("colorStyle", {}))
        # The deprecated `color` is only for where `colorStyle` is not there at all.
        rgb = style.get("rgbColor") if "colorStyle" in override else override.get("color")
        if rgb is not None:
            colors[index] = _hex(json_object(rgb))
        elif exported is not None and index in exported["colors"]:
            colors[index] = exported["colors"][index]
    return colors


def _hex(rgb: dict[str, object]) -> str:
    """A `Color`, its red, green, and blue each from 0 to 1, or 0 where left out, as `#990000`."""
    parts = (float(json_number(rgb.get(name, 0))) for name in ("red", "green", "blue"))
    return "#" + "".join(f"{round(part * 255):02x}" for part in parts)


def _match(
    sheets: dict[int, str],
    wanted: list[list[dict[str, object]]],
    domains: int,
    headers: int | None,
    exported: Exported,
) -> ExportedChart | str:
    """The chart in the export, `exported`, that plots the ranges the chart's spec does, `wanted`,
    its domains' first, with its series in the spec's order,
    or why there is none, as the end of a sentence about the export.

    The export has no chart ids, so it is matched by its ranges alone:
    the same sheet, row or column, and end as each of the spec's ranges,
    starting the same number of cells after it, the cells that name it,
    which the export writes apart from the values:
    as many as the spec's `headerCount` says, where it does.
    Where more than one chart plots them, which is this one is not known, and none is.
    """
    if any(len(grids) != 1 for grids in wanted):
        return "cannot be matched to it, since it plots a series or labels from several ranges"
    charts = exported()
    if isinstance(charts, str):
        return charts
    found = [
        m
        for chart in charts
        if (m := _matched(sheets, wanted, domains, headers, chart)) is not None
    ]
    if not found:
        return "has no chart that plots the ranges this one does"
    if len(found) > 1:
        return (
            f"has {len(found)} charts that plot the ranges this one does, "
            "so which of them is this one is not known"
        )
    return found[0]


def _matched(
    sheets: dict[int, str],
    wanted: list[list[dict[str, object]]],
    domains: int,
    headers: int | None,
    chart: ExportedChart,
) -> ExportedChart | None:
    """`chart`, its series in the spec's order, where it plots the ranges `wanted`, or `None`."""
    grids = [grids[0] for grids in wanted]
    if len(chart["series"]) != len(grids) - domains:
        return None
    left = list(chart["series"])
    ordered: list[ExportedSeries] = []
    offsets: set[int] = set()
    for grid in grids[domains:]:
        sheet = sheets[int(json_number(grid.get("sheetId", 0)))]
        hits = [(s, o) for s in left if (o := _offset(sheet, grid, s["values"])) is not None]
        if len(hits) != 1:
            return None
        [(hit, offset)] = hits
        left.remove(hit)
        ordered.append(hit)
        offsets.add(offset)
    if len(offsets) != 1 or (headers is not None and offsets != {headers}):
        return None
    for grid in grids[:domains]:
        sheet = sheets[int(json_number(grid.get("sheetId", 0)))]
        for each in ordered:
            if each["categories"] and _offset(sheet, grid, each["categories"]) not in offsets:
                return None
    return ExportedChart(series=ordered)


def _offset(sheet: str, grid: dict[str, object], written: str) -> int | None:
    """How many cells after the start of `grid`, a range of one row or column of `sheet`,
    the cells the export writes as `written` start, where they are the rest of that row or column;
    `None` where they are not.

    A range that runs to the sheet's edge ends wherever the export ends it.
    """
    cells = _cells(written)
    if cells is None or cells.sheet != sheet:
        return None
    first_row = int(json_number(grid.get("startRowIndex", 0)))
    first_column = int(json_number(grid.get("startColumnIndex", 0)))
    if _span(grid, "RowIndex") == 1:
        across = (cells.first_row, cells.last_row) == (first_row, first_row)
        end = grid.get("endColumnIndex")
        ends = end is None or cells.last_column + 1 == int(json_number(end))
        offset = cells.first_column - first_column
    elif _span(grid, "ColumnIndex") == 1:
        across = (cells.first_column, cells.last_column) == (first_column, first_column)
        end = grid.get("endRowIndex")
        ends = end is None or cells.last_row + 1 == int(json_number(end))
        offset = cells.first_row - first_row
    else:
        return None
    return offset if across and ends and offset >= 0 else None


@dataclass(frozen=True)
class _Cells:
    """A block of cells as the export writes it, such as `'Riders'' Log'!$B$2:$B$5`,
    by its rows and columns from 0, its last ones included."""

    sheet: str
    first_row: int
    first_column: int
    last_row: int
    last_column: int

    def a1(self) -> str:
        """Its cells in A1 notation, as `'Sheet2'!B1:B2`, as `batchGet` is asked for them."""
        quoted = "'" + self.sheet.replace("'", "''") + "'"
        first = f"{_column(self.first_column)}{self.first_row + 1}"
        last = f"{_column(self.last_column)}{self.last_row + 1}"
        return f"{quoted}!{first}" if first == last else f"{quoted}!{first}:{last}"


def _cells(written: str) -> _Cells | None:
    """The cells the export writes as `written`, or `None` where it is not one block of them."""
    sheet, bang, corners = written.rpartition("!")
    if not bang or not sheet:
        return None
    if len(sheet) >= 2 and sheet[0] == sheet[-1] == "'":
        sheet = sheet[1:-1].replace("''", "'")
    points: list[tuple[int, int]] = []
    for corner in corners.replace("$", "").split(":"):
        letters = "".join(takewhile(str.isalpha, corner))
        digits = corner.removeprefix(letters)
        if not (letters.isascii() and letters.isupper() and digits.isascii() and digits.isdigit()):
            return None
        points.append((int(digits) - 1, _column_index(letters)))
    if len(points) not in (1, 2):
        return None
    (first_row, first_column), (last_row, last_column) = points[0], points[-1]
    return _Cells(sheet, first_row, first_column, last_row, last_column)


def _column_index(letters: str) -> int:
    """The index, from 0, of the column whose letters are `letters`: `A` is 0, `AA` is 26."""
    index = 0
    for letter in letters:
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


CHART = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
"""The namespace of a chart's XML in an `.xlsx` file, as `ElementTree` writes it in a tag."""

DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
"""The namespace of how a chart's XML says what its parts look like, their colors among them."""


def exported_charts(data: bytes) -> list[ExportedChart]:
    """The charts in `data`, a spreadsheet's `.xlsx` export, in the order its files have them.

    `ValueError` where it is not an `.xlsx` file, or its charts are not shaped as one's are.
    """
    try:
        with ZipFile(BytesIO(data)) as book:
            parts = sorted(
                name
                for name in book.namelist()
                if name.startswith("xl/charts/")
                and name.endswith(".xml")
                and "/" not in name.removeprefix("xl/charts/")
            )
            roots = [fromstring(book.read(name)) for name in parts]
    except (BadZipFile, ParseError) as e:
        raise ValueError(f"it is not an `.xlsx` file: {e}") from e
    return [_exported_chart(root) for root in roots if root.tag == f"{CHART}chartSpace"]


def _exported_chart(root: Element) -> ExportedChart:
    """The chart `root`, a `<c:chartSpace>`, its series in the order it plots them.

    A combination chart writes each kind of its series under its own element,
    `<c:barChart>` and `<c:lineChart>`, so their order is each one's `<c:order>`.
    """
    found: list[tuple[int, ExportedSeries]] = []
    for each in root.iter(f"{CHART}ser"):
        order = each.find(f"{CHART}order")
        series = ExportedSeries(
            values=_text(each.find(f"{CHART}val/*/{CHART}f")),
            categories=_text(each.find(f"{CHART}cat/*/{CHART}f")),
            name=_text(each.find(f"{CHART}tx/{CHART}v")),
            nameCell=_text(each.find(f"{CHART}tx/{CHART}strRef/{CHART}f")),
            colors={},
        )
        for point in each.iter(f"{CHART}dPt"):
            index = point.find(f"{CHART}idx")
            color = point.find(f"{CHART}spPr/{DRAWING}solidFill/{DRAWING}srgbClr")
            if index is not None and color is not None:
                series["colors"][str(int(index.get("val", "")))] = (
                    "#" + color.get("val", "").lower()
                )
        found.append((len(found) if order is None else int(order.get("val", "")), series))
    found.sort(key=_first)
    return ExportedChart(series=[series for _, series in found])


def _first(pair: tuple[int, ExportedSeries]) -> int:
    return pair[0]


def _text(element: Element | None) -> str:
    """The text of `element`, or nothing where there is no element."""
    return "" if element is None else element.text or ""


def _hidden(
    spec: dict[str, object], shapes: list[_Shape], extents: dict[str, int], hidden: Hidden
) -> list[str]:
    """The ranges among `shapes` with a row or column the chart leaves out as hidden.

    `extents` is how many cells along each range, by its A1 notation, the chart has,
    so a hidden row past the data of a range that runs to the sheet's edge does not count.
    Asked of Sheets only where the chart's `hiddenDimensionStrategy` skips some,
    and only for those ranges, with a field mask that leaves out the cells themselves.
    """
    strategy = json_str(spec.get("hiddenDimensionStrategy", ""))
    skips_rows = strategy in UNSAID_STRATEGIES | {
        "SKIP_HIDDEN_ROWS_AND_COLUMNS",
        "SKIP_HIDDEN_ROWS",
    }
    skips_columns = strategy in UNSAID_STRATEGIES | {
        "SKIP_HIDDEN_ROWS_AND_COLUMNS",
        "SKIP_HIDDEN_COLUMNS",
    }
    if not shapes or not (skips_rows or skips_columns):
        return []
    # Sheets answers by sheet, one block of `data` per range asked for on it,
    # in the order they were asked for, repeats kept, so each sheet's blocks go with
    # the ranges asked for on that sheet, in order.
    asked: dict[int, list[_Shape]] = {}
    for shape in shapes:
        asked.setdefault(shape.sheet_id, []).append(shape)
    answer = json_object(hidden([shape.where for shape in shapes]))
    metadata: dict[str, tuple[list[object], list[object]]] = {}
    for each in json_list(answer.get("sheets", [])):
        sheet = json_object(each)
        sheet_id = int(json_number(json_object(sheet.get("properties", {})).get("sheetId", 0)))
        blocks = json_list(sheet.get("data", []))
        ranges = asked.get(sheet_id, [])
        if len(blocks) != len(ranges):
            raise ValueError(
                f"asked which rows and columns of {len(ranges)} ranges are hidden "
                f"and was given {len(blocks)} answers"
            )
        for shape, block in zip(ranges, blocks, strict=True):
            data = json_object(block)
            metadata[shape.where] = (
                json_list(data.get("rowMetadata", [])),
                json_list(data.get("columnMetadata", [])),
            )
    found: list[str] = []
    for shape in shapes:
        if shape.where not in metadata:
            raise ValueError(f"asked which rows and columns of {shape.where} are hidden, no answer")
        row_metadata, column_metadata = metadata[shape.where]
        # Across the range, its one row or column; along it, only as far as it has cells.
        if shape.along_row:
            column_metadata = column_metadata[: extents[shape.where]]
        else:
            row_metadata = row_metadata[: extents[shape.where]]
        lines = (row_metadata if skips_rows else []) + (column_metadata if skips_columns else [])
        if any(_is_hidden(json_object(line)) for line in lines) and shape.where not in found:
            found.append(shape.where)
    return found


def _is_hidden(metadata: dict[str, object]) -> bool:
    """Whether a row's or column's `DimensionProperties` say it is hidden or filtered out."""
    return metadata.get("hiddenByUser") is True or metadata.get("hiddenByFilter") is True


def _cell(value: object) -> str:
    """A cell as `batchGet` writes it: formatted values are strings, but a blank may be missing."""
    return "" if value is None else json_str(value)


@dataclass(frozen=True)
class _Shape:
    """A range of one row or one column, and how to read its cells along it."""

    where: str
    """The range in A1 notation."""

    sheet_id: int
    """The sheet's id, which Sheets answers a question about its rows and columns by."""

    along_row: bool

    def cells(self, rows: list[list[str]]) -> list[str]:
        """The cells along the range, from `batchGet`'s rows of it.

        Sheets leaves off the empty cells at the end of a row and the empty rows at the end,
        which are left off here too: a range may run far past the sheet's values,
        and `linked_plot` reads a cell past the end of one as empty.
        """
        if self.along_row:
            return rows[0] if rows else []
        return [row[0] if row else "" for row in rows]


def _shape(sheet: str, grid: dict[str, object]) -> _Shape | None:
    """`grid`, a `GridRange`, as one row or one column of `sheet`, or `None` for neither.

    An end left out runs to the edge of the sheet.
    """
    where = _a1(sheet, grid)
    sheet_id = int(json_number(grid.get("sheetId", 0)))
    if _span(grid, "RowIndex") == 1:
        return _Shape(where, sheet_id, along_row=True)
    if _span(grid, "ColumnIndex") == 1:
        return _Shape(where, sheet_id, along_row=False)
    return None


def _span(grid: dict[str, object], name: str) -> int | None:
    """How many rows or columns `grid` covers, or `None` where it runs to the sheet's edge."""
    if f"end{name}" not in grid:
        return None
    return int(json_number(grid[f"end{name}"])) - int(json_number(grid.get(f"start{name}", 0)))


def _a1(sheet: str, grid: dict[str, object]) -> str:
    """`grid` in A1 notation, as `'Sheet2'!A1:G1`, which is how `batchGet` is asked for it."""
    first_row = int(json_number(grid.get("startRowIndex", 0))) + 1
    first_column = _column(int(json_number(grid.get("startColumnIndex", 0))))
    last_row = str(int(json_number(grid["endRowIndex"]))) if "endRowIndex" in grid else ""
    last_column = (
        _column(int(json_number(grid["endColumnIndex"])) - 1) if "endColumnIndex" in grid else ""
    )
    quoted = "'" + sheet.replace("'", "''") + "'"
    return f"{quoted}!{first_column}{first_row}:{last_column}{last_row}"


def _column(index: int) -> str:
    """The letters of the column at `index`, from 0: `A`, ..., `Z`, `AA`, and on."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters


def saved_chart(value: object) -> LinkedChart:
    """A record read back from `doc.json`, checked to be the shape `read_chart` writes.

    A `ValueError` where it is not.
    One saved before the export was read has nothing of it, and is read as unmatched, saying so.
    """
    record = json_object(value)

    def ranges(key: str) -> list[ChartRange]:
        return [
            ChartRange(
                range=json_str(_required(json_object(item), "range")),
                cells=[json_str(cell) for cell in json_list(_required(json_object(item), "cells"))],
            )
            for item in json_list(_required(record, key))
        ]

    count = _required(record, "headerCount")
    exported = record.get("exported")
    return LinkedChart(
        spreadsheetId=json_str(_required(record, "spreadsheetId")),
        chartId=int(json_number(_required(record, "chartId"))),
        failed=json_str(_required(record, "failed")),
        title=json_str(_required(record, "title")),
        chartType=json_str(_required(record, "chartType")),
        axes={
            key: json_str(title) for key, title in json_object(_required(record, "axes")).items()
        },
        headerCount=None if count is None else int(json_number(count)),
        stackedType=json_str(_required(record, "stackedType")),
        rightAxis=_required(record, "rightAxis") is True,
        hidden=[json_str(where) for where in json_list(_required(record, "hidden"))],
        domains=ranges("domains"),
        series=ranges("series"),
        exported=None if exported is None else _saved_export(exported),
        exportFailed=json_str(record.get("exportFailed", UNREAD)),
        names=[json_str(name) for name in json_list(record.get("names", []))],
        types=[json_str(kind) for kind in json_list(record.get("types", []))],
        colors=[
            {json_str(index): json_str(color) for index, color in json_object(each).items()}
            for each in json_list(record.get("colors", []))
        ],
        labels=[_saved_labels(each) for each in json_list(record.get("labels", []))],
    )


def _saved_labels(value: object) -> SeriesLabels:
    """A series' labels read back from `doc.json`, `ValueError` where they are not."""
    item = json_object(value)
    return SeriesLabels(
        type=json_str(_required(item, "type")),
        placement=json_str(_required(item, "placement")),
        bold=_required(item, "bold") is True,
    )


def _saved_export(value: object) -> ExportedChart:
    """A matched export's record read back from `doc.json`, `ValueError` where it is not one."""
    series: list[ExportedSeries] = []
    for each in json_list(_required(json_object(value), "series")):
        item = json_object(each)
        series.append(
            ExportedSeries(
                values=json_str(_required(item, "values")),
                categories=json_str(_required(item, "categories")),
                name=json_str(_required(item, "name")),
                nameCell=json_str(_required(item, "nameCell")),
                colors={
                    json_str(index): json_str(color)
                    for index, color in json_object(item.get("colors", {})).items()
                },
            )
        )
    return ExportedChart(series=series)


def _drawn_labels(
    chart: LinkedChart, index: int, each: ChartRange, mark: ChartKind
) -> Labels | None:
    """How series `index`, drawn as `mark`, writes its values, or `None` where it writes none,
    `Unplottable` where it writes them somewhere or as something this does not draw."""
    if index >= len(chart["labels"]) or chart["labels"][index]["type"] in NO_LABELS:
        return None
    wanted = chart["labels"][index]
    if wanted["type"] != "DATA":
        raise Unplottable(
            "its series {} labels its values as {}, and this draws only the values themselves",
            Shown(each["range"]),
            Shown(wanted["type"].replace("_", " ").lower()),
        )
    if wanted["placement"] not in VALUE_LABEL_PLACEMENTS[mark]:
        raise Unplottable(
            "its series {} places its value labels {}, which this does not draw "
            "for a {} chart's series",
            Shown(each["range"]),
            Shown(wanted["placement"].replace("_", " ").lower()),
            Shown(mark.value),
        )
    return Labels(placement=wanted["placement"], bold=wanted["bold"])


def _header_cells(chart: LinkedChart) -> int:
    """How many cells at the start of each range say what it is, rather than hold a value."""
    if chart["headerCount"] is not None:
        return chart["headerCount"]
    # As Sheets guesses: a series whose first cell is no number is named by it.
    firsts = [series["cells"][0] for series in chart["series"] if series["cells"]]
    return int(any(cell and number(cell) is None for cell in firsts))


def linked_table(chart: LinkedChart, plot: Plot) -> Table:
    """The values `linked_plot` drew `plot` from, as a table a document would have for it:
    a row for each category and a column for each series, each cell as the sheet shows it."""

    def row(cells: Iterable[str]) -> list[list[Block]]:
        return [[Paragraph([Text(cell)])] if cell else [] for cell in cells]

    headers = _header_cells(chart)
    [domain] = chart["domains"]
    count = len(plot.categories)
    names = [plot.category_title, *(series.name for series in plot.series)]
    columns = [
        [name, *(each["cells"][headers:] + [""] * count)[:count]]
        for name, each in zip(names, (domain, *chart["series"]), strict=True)
    ]
    return Table(
        # But for an empty column the chart plots, which is nothing in the drawing either.
        rows=[row(cells) for cells in zip(*filter(any, columns), strict=True)],
        header_rows=1,
        title=[Text(plot.title)] if plot.title else [],
    )


def linked_plot(chart: LinkedChart) -> Plot:
    """The chart a record says to draw, or `Unplottable` saying why it cannot be."""
    combo = chart["chartType"] == COMBO
    kind = ChartKind.COLUMN if combo else KINDS.get(chart["chartType"])
    if kind is None:
        named = chart["chartType"].removesuffix("Chart").replace("_", " ").lower()
        raise Unplottable(
            "it is a {} chart, and this draws only column, bar, and line charts, "
            "and combinations of columns and lines",
            Shown(named),
        )
    if chart["stackedType"] not in ("", "NOT_STACKED"):
        raise Unplottable("it is stacked, and this draws only charts that are not")
    if chart["rightAxis"]:
        raise Unplottable("it plots a series against its right axis, and this draws only one axis")
    if chart["hidden"]:
        raise Unplottable(
            "it leaves out the hidden rows or columns of {}, which this does not know to do",
            Shown(", ".join(chart["hidden"])),
        )
    if not chart["domains"] and chart["exportFailed"] == UNREAD:
        raise Unplottable(
            "it was saved before the spreadsheet's export was read, "
            "which says what its values are for; build it online to read it"
        )
    if not chart["domains"] and chart["exportFailed"]:
        raise Unplottable(
            "Sheets does not say what its values are for, which the spreadsheet's export would, "
            "but it {}",
            chart["exportFailed"],
        )
    if len(chart["domains"]) != 1:
        raise Unplottable(
            "it plots {} sets of labels, and this draws one", Shown(str(len(chart["domains"])))
        )
    [domain] = chart["domains"]
    if not chart["series"]:
        raise Unplottable("it has no series")
    if len(chart["series"]) > len(SERIES_COLORS):
        raise Unplottable(
            "it has {} series, and a chart can tell at most {} apart",
            Shown(str(len(chart["series"]))),
            Shown(str(len(SERIES_COLORS))),
        )
    headers = _header_cells(chart)
    marks: list[ChartKind] = []
    for index, each in enumerate(chart["series"]):
        written = chart["types"][index] if index < len(chart["types"]) else ""
        mark = MARKS.get(written) if combo else kind
        if mark is None:
            raise Unplottable(
                "its series {} is drawn as {}, "
                "and this draws a combination chart's series only as columns or lines",
                Shown(each["range"]),
                Shown(written.replace("_", " ").lower() or "nothing it says"),
            )
        marks.append(mark)
    if combo and ChartKind.COLUMN not in marks:
        kind = ChartKind.LINE
    # As long as the longest, since Sheets leaves off the empty cells at the end of each,
    # but for the rows at the end with nothing in them, in every range.
    rows = max(0, max(len(each["cells"]) for each in (domain, *chart["series"])) - headers)
    categories = domain["cells"][headers:] + [""] * rows
    columns = [each["cells"][headers:] + [""] * rows for each in chart["series"]]
    while rows and not categories[rows - 1] and not any(cells[rows - 1] for cells in columns):
        rows -= 1
    categories = categories[:rows]
    units: set[Unit] = set()
    grouped = False
    series: list[Series] = []
    for index, each in enumerate(chart["series"]):
        values: list[float | None] = []
        for cell in columns[index][:rows]:
            if not cell:
                values.append(None)
                continue
            read = number(cell)
            if read is None:
                raise Unplottable("{} in {} is not a number", Shown(cell), Shown(each["range"]))
            values.append(read[0])
            units.add(replace(read[1], grouped=False))
            grouped = grouped or read[1].grouped
        # The export's name where it has one, as the chart's legend says it; else its cells'.
        name = chart["names"][index] if chart["names"] else ""
        name = name or " ".join(cell for cell in each["cells"][:headers] if cell)
        colors = chart["colors"][index] if index < len(chart["colors"]) else {}
        series.append(
            Series(
                name=name,
                values=tuple(values),
                mark=None if marks[index] is kind else marks[index],
                colors=tuple(sorted((int(at), color) for at, color in colors.items())),
                labels=_drawn_labels(chart, index, each, marks[index]),
            )
        )
    if len(units) > 1:
        raise Unplottable(
            "its numbers are written with different units, {}, which one axis cannot show",
            Shown(", ".join(sorted(unit.symbol or "none" for unit in units))),
        )
    axes = chart["axes"]
    value_title = axes.get(VALUE_AXES.get(kind, "LEFT_AXIS"), "")
    if not value_title and len(series) == 1:
        value_title = series[0].name
    category_title = axes.get(CATEGORY_AXES.get(kind, "BOTTOM_AXIS"), "")
    if not category_title:
        category_title = " ".join(cell for cell in domain["cells"][:headers] if cell)
    xs: tuple[float, ...] | None = None
    if kind is ChartKind.LINE:
        read_xs = [number(category) for category in categories]
        if all(r is not None and r[1] == Unit() for r in read_xs):
            xs = tuple(r[0] for r in read_xs if r is not None)
    return Plot(
        kind=kind,
        categories=tuple(categories),
        xs=xs,
        series=tuple(series),
        category_title=category_title,
        value_title=value_title,
        unit=replace(next(iter(units), Unit()), grouped=grouped),
        title=spoken(chart["title"]),
    )
