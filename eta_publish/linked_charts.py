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
The first `headerCount` cells of each name it, as a table's header row names its columns.

A chart this cannot draw keeps the picture Docs has of it, with a warning saying why:
a kind other than columns, bars, or lines, a spreadsheet or chart that cannot be read,
a range that is neither a row nor a column, a cell that is not a number,
numbers in different units, or a setting it does not draw:
stacked bars, a series on the right axis, or hidden rows or columns the chart leaves out.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TypedDict

from .charts import SERIES_COLORS, Unplottable, number
from .docs_json import JsonObject
from .json_values import json_list, json_number, json_object, json_str
from .nodes import ChartKind, Plot, Series, Shown, Unit

LINKED_CHARTS = "linkedCharts"
"""The key of the saved response the charts' records are under."""

KINDS = {"COLUMN": ChartKind.COLUMN, "BAR": ChartKind.BAR, "LINE": ChartKind.LINE}
"""Each `basicChart.chartType` this draws, and what it draws it as."""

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


type Values = Callable[[list[str]], object]
"""What Sheets says the cells of each range show, as `spreadsheets.values.batchGet` answers."""

type Hidden = Callable[[list[str]], object]
"""Which rows and columns of each range are hidden, as `spreadsheets.get` answers for ranges."""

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
    )


def _required(holder: dict[str, object], key: str) -> object:
    """What `holder` has under `key`, or `ValueError` where Sheets left it out."""
    if key not in holder:
        raise ValueError(f"expected a JSON object with {key}, and it has none")
    return holder[key]


def read_chart(
    spreadsheet_id: str, chart_id: int, book: object, values: Values, hidden: Hidden
) -> LinkedChart:
    """The chart `chart_id` of the spreadsheet `book`, `spreadsheets.get`'s answer,
    with the values of its ranges, which `values` asks Sheets for,
    and, where the chart skips hidden rows or columns, which of them `hidden` asks Sheets for.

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
    if record["chartType"] not in KINDS:
        # Not drawn, so its values would be saved for nothing.
        return record

    def sources(holder: object, key: str) -> list[dict[str, object]]:
        source = json_object(_required(json_object(holder), key))
        source_range = json_object(source.get("sourceRange", {}))
        return [json_object(source) for source in json_list(source_range.get("sources", []))]

    all_series = [json_object(series) for series in json_list(basic.get("series", []))]
    record["rightAxis"] = any(series.get("targetAxis") == "RIGHT_AXIS" for series in all_series)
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
    every = [shape for group in shapes for shape in group]
    answer = json_object(values([shape.where for shape in every]))
    answered = json_list(answer.get("valueRanges", []))
    if len(answered) != len(every):
        raise ValueError(f"asked for {len(every)} ranges of values and was given {len(answered)}")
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
    # After the values, so that a range running to the sheet's edge is asked about
    # only as far as Sheets gave it cells, not for the empty rows after them.
    record["hidden"] = _hidden(spec, every, extents, hidden)
    domains = len(wanted) - len(all_series)
    record["domains"] = ranges[:domains]
    record["series"] = ranges[domains:]
    return record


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
    length: int | None
    """How many cells long it is, or `None` where it runs to the sheet's edge."""

    def cells(self, rows: list[list[str]]) -> list[str]:
        """The cells along the range, from `batchGet`'s rows of it.

        Sheets leaves off the empty cells at the end of a row and the empty rows at the end,
        so they are put back, up to the range's length, where it has one.
        """
        if self.along_row:
            cells = rows[0] if rows else []
        else:
            cells = [row[0] if row else "" for row in rows]
        if self.length is not None:
            cells = cells + [""] * (self.length - len(cells))
        return cells


def _shape(sheet: str, grid: dict[str, object]) -> _Shape | None:
    """`grid`, a `GridRange`, as one row or one column of `sheet`, or `None` for neither.

    An end left out runs to the edge of the sheet.
    """
    rows = _span(grid, "RowIndex")
    columns = _span(grid, "ColumnIndex")
    where = _a1(sheet, grid)
    sheet_id = int(json_number(grid.get("sheetId", 0)))
    if rows == 1:
        return _Shape(where, sheet_id, along_row=True, length=columns)
    if columns == 1:
        return _Shape(where, sheet_id, along_row=False, length=rows)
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
    )


def linked_plot(chart: LinkedChart) -> Plot:
    """The chart a record says to draw, or `Unplottable` saying why it cannot be."""
    kind = KINDS.get(chart["chartType"])
    if kind is None:
        named = chart["chartType"].removesuffix("Chart").replace("_", " ").lower()
        raise Unplottable(
            "it is a {} chart, and this draws only column, bar, and line charts", Shown(named)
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
    headers = chart["headerCount"]
    if headers is None:
        # As Sheets guesses: a series whose first cell is no number is named by it.
        firsts = [series["cells"][0] for series in chart["series"] if series["cells"]]
        headers = int(any(cell and number(cell) is None for cell in firsts))
    categories = tuple(domain["cells"][headers:])
    units: set[Unit] = set()
    grouped = False
    series: list[Series] = []
    for each in chart["series"]:
        values: list[float | None] = []
        cells = each["cells"][headers:] + [""] * len(categories)
        for cell in cells[: len(categories)]:
            if not cell:
                values.append(None)
                continue
            read = number(cell)
            if read is None:
                raise Unplottable("{} in {} is not a number", Shown(cell), Shown(each["range"]))
            values.append(read[0])
            units.add(replace(read[1], grouped=False))
            grouped = grouped or read[1].grouped
        name = " ".join(cell for cell in each["cells"][:headers] if cell)
        series.append(Series(name=name, values=tuple(values)))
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
        categories=categories,
        xs=xs,
        series=tuple(series),
        category_title=category_title,
        value_title=value_title,
        unit=replace(next(iter(units), Unit()), grouped=grouped),
        title=chart["title"],
    )
