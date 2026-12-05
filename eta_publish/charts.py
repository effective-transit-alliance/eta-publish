"""A table drawn as a chart, where the line under it asks for one.

`Chart: bar`, `Chart: column`, or `Chart: line`, underlined as every label is,
directly under a table.
Its first column is what the values are for: a bar's label, or a line's x value.
The header row names the series, one to a column;
a second header row, with its first cell empty, names them instead,
and what the row above it says across them is what the values are.
Every other cell is a number, written with its unit if it has one,
like `60%`, `2.36 s`, or `$1,500`,
which is taken off to plot it and put back on the axis, its commas included.

A table that cannot be drawn is published as the table it is, with a warning saying why.

Drawn with `matplotlib`, as an SVG whose text is text, set in Yaldevi as the pages are.
Its greys are plain greys, so `dark.with_dark_mode` gives it a dark mode,
and its series are colors that read on both.
The same plot always draws the same bytes: nothing in the file says when it was drawn,
and the ids `matplotlib` makes up are salted with a constant.
"""

from base64 import b64encode
from collections.abc import Sequence
from dataclasses import replace
from hashlib import sha256
from html import escape
from importlib.metadata import version as distribution_version
from io import BytesIO
from itertools import pairwise, takewhile
from json import dumps
from math import isfinite, nan
from pathlib import Path
from textwrap import fill
from threading import Lock
from unicodedata import category
lazy from xml.etree import ElementTree

lazy from fontTools import version as fonttools_version
lazy from fontTools.subset import Options as SubsetOptions
lazy from fontTools.subset import Subsetter
lazy from fontTools.ttLib import TTFont
lazy from fontTools.varLib.instancer import instantiateVariableFont
lazy from matplotlib import font_manager, rc_context
lazy from matplotlib.axes import Axes
lazy from matplotlib.container import BarContainer
lazy from matplotlib.figure import Figure as Drawing
lazy from matplotlib.text import Annotation, Text
lazy from matplotlib.ticker import FuncFormatter, MaxNLocator
lazy from matplotlib.typing import RcKeyType

from .build_cache import CacheKind, cache_bytes, cached_path, code_hash, read_cached
from .nodes import (
    Block,
    ChartKind,
    Labels,
    Paragraph,
    Part,
    Plot,
    Series,
    Shown,
    Table,
    Unit,
    plain_text,
)

# Lazy, so reading a document's tables as charts, which the parser does,
# imports nothing that only drawing them needs.
lazy from .fonts import YALDEVI, fonts
lazy from .images import svg_size

CHART_LABEL = "chart"

CHART_PREFIX = "chart-"
"""What a chart's file is named with, before the hash of what it is drawn from."""

KINDS = {kind.value: kind for kind in ChartKind}

SERIES_COLORS = ("#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647", "#008a17")
"""A color for each series, in this order, never cycled.

Not greys, so a dark page leaves them as they are,
and chosen to read on a white page and a dark one alike,
and apart from one another with any of the common kinds of color blindness."""

MARKERS = ("o", "s", "^", "D", "v", "P")
"""A line's marker for each series, so a series is told apart by more than its color."""

SURFACE = "#ffffff"
TEXT = "#333333"
"""Not black, which `matplotlib` leaves unwritten,
so there would be nothing for the dark mode to swap."""
MUTED = "#666666"
GRID = "#e0e0e0"

WIDTH = 7.0
"""How wide a chart is drawn, in inches, at the 72 points to the inch an SVG is written in."""

FONT_SIZE = 11.0

WEIGHT = 400
"""The weight a chart's text is set in: Yaldevi's regular, as the page's own text is."""

TITLE_SIZE = 13.0
"""How large a chart's own title is set, a little above its labels, as a heading is."""

TITLE_WRAP = 60
"""How many characters a chart's title runs to before it wraps, about the chart's width."""

LABEL_WRAP = 28
"""How many characters a bar's label or an axis title runs to before it wraps."""

CHARTS_KIND: CacheKind = "charts"
"""The folder in `build_cache_dir` the drawn charts are kept in."""

_drawing = Lock()
"""Held while a chart is drawn: `matplotlib`'s settings are one set for the whole process,
and publications are built at once."""

_registered: set[str] = set()
"""The fonts `matplotlib` has been told about, by path."""


class Unplottable(Exception):
    """Why a table cannot be drawn, as a warning says it: a template and its values."""

    def __init__(self, template: str, *values: Part) -> None:
        super().__init__(template)
        self.template = template
        self.values = values


def chart_kind(value: str) -> ChartKind | None:
    """The kind of chart a `Chart:` line's value names, if it names one."""
    return KINDS.get(value.strip().casefold())


def chart_id(plot: Plot) -> str:
    """What a chart is named and known by: a hash of everything it is drawn from.

    A table has no object id in the Docs API, unlike an image,
    so changing the numbers names a new file, as recropping an image does.
    """
    return f"{CHART_PREFIX}{sha256(repr(plot).encode()).hexdigest()[:8]}"


def _cell_text(cell: list[Block]) -> str:
    """What a cell says, its marks dropped and its spaces collapsed."""
    return " ".join(
        " ".join(
            plain_text(block.content) for block in cell if isinstance(block, Paragraph)
        ).split()
    )


SIGNS = "-−"
"""A minus, as typed or as typeset."""


def _float(text: str) -> float | None:
    """`text` as a number, if it is written as nothing but one.

    Checked character by character first, since `float` also reads
    `nan`, `inf`, and `1_000`, none of which a table means as a number.
    """
    written = text.replace(",", "").replace("−", "-").strip()
    if not written or not all(c in "0123456789.+-" for c in written):
        return None
    try:
        value = float(written)
    except ValueError:
        return None
    return value if isfinite(value) else None


def number(text: str) -> tuple[float, Unit] | None:
    """A cell's number and the unit it is written with, as `60%`, `2.36 s`, or `$1,500`,
    if it is one.

    A currency is any symbol Unicode calls one, written before the number,
    after a minus if there is one, as in `-$5`.
    Commas between the thousands are read past, and kept in the unit,
    so the axis writes its ticks with them too.
    """
    written = text.strip()
    unsigned = written[1:] if written[:1] in SIGNS else written
    currency = "".join(takewhile(lambda c: category(c) == "Sc", unsigned))
    if currency:
        rest = unsigned.removeprefix(currency)
        body = written[: len(written) - len(unsigned)] + rest.lstrip()
        unit = Unit(currency, spaced=rest != rest.lstrip(), before=True)
    elif written.endswith("%"):
        body = written.removesuffix("%")
        unit = Unit("%", spaced=body != body.rstrip())
    else:
        body, space, symbol = written.rpartition(" ")
        if space and symbol and not any(c.isdigit() for c in symbol):
            unit = Unit(symbol, spaced=True)
        else:
            body, unit = written, Unit()
    value = _float(body)
    return None if value is None else (value, replace(unit, grouped="," in body))


def plotted(table: Table, kind: ChartKind) -> Plot:
    """`table` read as a chart of `kind`, or `Unplottable` saying why it cannot be."""
    rows = [[_cell_text(cell) for cell in row] for row in table.rows]
    width = max((len(row) for row in rows), default=0)
    rows = [row + [""] * (width - len(row)) for row in rows]
    if width < 2 or len(rows) < 2:
        raise Unplottable(
            "a chart is drawn from a header row over rows of values, "
            "with what each row is for in the first column, and this table has {} by {} cells",
            Shown(str(len(rows))),
            Shown(str(width)),
        )

    def numeric(row: list[str]) -> bool:
        return all(not cell or number(cell) is not None for cell in row[1:])

    # Under the first, a row with nothing in its first column is more of the header,
    # unless what it holds is values, which is a row someone forgot to label.
    headers = 1
    while headers < len(rows) and not rows[headers][0] and not numeric(rows[headers]):
        headers += 1
    header, body = rows[:headers], rows[headers:]
    if not body:
        raise Unplottable("the table has a header and no rows of values under it")
    for row in body:
        if not row[0]:
            raise Unplottable(
                "a row of the table has nothing in its first column, "
                "which says what the row's values are for: {}",
                Shown(" | ".join(row)),
            )

    units: set[Unit] = set()
    grouped = False
    series: list[Series] = []
    for column in range(1, width):
        values: list[float | None] = []
        for row in body:
            cell = row[column]
            if not cell:
                values.append(None)
                continue
            read = number(cell)
            if read is None:
                raise Unplottable(
                    "the table has {} in it, which is not a number; "
                    "write every cell after the first column as one, like {} or {}",
                    Shown(cell),
                    Shown("60%"),
                    Shown("2.36 s"),
                )
            values.append(read[0])
            # `900` and `1,500` are in one unit; only one of them needed a comma.
            units.add(replace(read[1], grouped=False))
            grouped = grouped or read[1].grouped
        # The name nearest the values: the second header row's, if it has one.
        name = next((row[column] for row in reversed(header) if row[column]), "")
        if name or any(value is not None for value in values):
            series.append(Series(name=name, values=tuple(values)))
    if len(units) > 1:
        raise Unplottable(
            "the table's numbers are written with different units, {}, "
            "which one axis cannot show; write them all in one",
            Shown(", ".join(sorted(unit.symbol or "none" for unit in units))),
        )
    if len(series) > len(SERIES_COLORS):
        raise Unplottable(
            "the table has {} columns of values, and a chart can tell at most {} apart",
            Shown(str(len(series))),
            Shown(str(len(SERIES_COLORS))),
        )

    names = {s.name for s in series}
    # What the header says across the series, above their names: what they are.
    spanning = [cell for row in header[:-1] for cell in row[1:] if cell and cell not in names]
    value_title = " ".join(dict.fromkeys(spanning))
    if not value_title and len(series) == 1:
        value_title = series[0].name
    categories = tuple(row[0] for row in body)
    xs: tuple[float, ...] | None = None
    if kind is ChartKind.LINE:
        read = [number(category) for category in categories]
        if all(r is not None and r[1] == Unit() for r in read):
            xs = tuple(r[0] for r in read if r is not None)
    return Plot(
        kind=kind,
        categories=categories,
        xs=xs,
        series=tuple(series),
        category_title=next((row[0] for row in header if row[0]), ""),
        value_title=value_title,
        unit=replace(next(iter(units), Unit()), grouped=grouped),
    )


# ---- drawing ------------------------------------------------------


def chart_svg(plot: Plot, *, offline: bool = False) -> bytes:
    """The chart of `plot`, as an SVG titled with its description.

    Kept in `build_cache_dir` by everything it is drawn from:
    the plot, `matplotlib` and `fontTools`, the font, how it is styled, and the code.
    So a build that has drawn it once never imports `matplotlib` for it again.
    """
    colors = [SERIES_COLORS, MARKERS, SURFACE, TEXT, MUTED, GRID]
    sizes = [WIDTH, FONT_SIZE, TITLE_SIZE, TITLE_WRAP, WEIGHT]
    versions = [distribution_version(name) for name in ("matplotlib", "fonttools")]
    key = dumps([repr(plot), versions, YALDEVI.sha256, colors, sizes, LABEL_WRAP, _chart_code()])
    kept = cached_path(CHARTS_KIND, key, ".svg")
    data = read_cached(kept)
    if data is None:
        font = _regular(offline)
        data = _titled(_drawn(plot, font), plot.description, font)
        cache_bytes(kept, data)
    return data


def _chart_code() -> str:
    """A hash of the code that decides a chart's bytes."""
    return code_hash(
        _drawn,
        _height,
        _bars,
        _columns,
        _lines,
        _line,
        _set_apart,
        _fit_categories,
        _crowded,
        _ticks,
        _legend,
        _titled,
        _font_face,
        _wrapped,
    )


def _titled(data: bytes, title: str, font: Path) -> bytes:
    """`data` titled with `title`, which is how an SVG describes itself,
    carrying the font its text is set in, and sized in pixels rather than points.

    A point of the drawing is a pixel of the page, a little smaller than a point,
    which `resvg` asks for anyway: it draws no SVG sized in points.
    """
    start, _, _ = svg_size(data, "title it")
    end = data.find(b">", start)
    root = data[start:end].decode()
    for attribute in ("width", "height"):
        name = f' {attribute}="'
        at = root.find(name) + len(name)
        value = root[at : root.find('"', at)]
        root = root[:at] + value.removesuffix("pt") + root[at + len(value) :]
    head = f"{root}><title>{escape(title)}</title><style>{_font_face(data, font)}</style>"
    return data[:start] + head.encode() + data[end + 1 :]


def _font_face(data: bytes, font: Path) -> str:
    """Yaldevi, cut down to the characters `data` writes, as a rule the SVG loads it by.

    A page's fonts are not a picture's: an SVG shown by an `img` is drawn in isolation,
    and would set Yaldevi in whatever the reader's system falls back to, a serif in Chrome.
    Carried in the file, it is drawn in the font it was measured in, in a few kilobytes.
    `typst` reads no font from an SVG, and sets it in the Yaldevi it is given.
    """
    written = {
        character
        for element in ElementTree.fromstring(data).iter()
        if element.tag.rpartition("}")[2] == "text"
        for character in "".join(element.itertext())
    }
    options = SubsetOptions()
    options.flavor = "woff2"
    subsetter = Subsetter(options)
    subsetter.populate(text="".join(sorted(written)))
    cut = TTFont(font, recalcTimestamp=False)
    subsetter.subset(cut)
    out = BytesIO()
    cut.flavor = "woff2"
    cut.save(out)
    encoded = b64encode(out.getvalue()).decode()
    face = f"@font-face{{font-family:{YALDEVI.name};src:url(data:font/woff2;base64,{encoded})}}"
    # For `typst`, which sets an SVG's text in a variable font at the font's default,
    # Yaldevi's lightest, unless told the weight as a variation.
    return f"{face}text{{font-variation-settings:'wght' {WEIGHT}}}"


def _wrapped(text: str) -> str:
    return fill(text, LABEL_WRAP)


def _regular(offline: bool) -> Path:
    """Yaldevi at the weight a chart's text is set in, as a font file of that weight alone.

    `matplotlib` reads a variable font at its default, which for Yaldevi is its lightest,
    and would measure every label by glyphs narrower than the ones that are drawn.
    Made once, and kept in `build_cache_dir` by the font and the code that makes it.
    """
    key = dumps([YALDEVI.sha256, fonttools_version, code_hash(_instanced)])
    kept = cached_path(CHARTS_KIND, key, ".ttf")
    if read_cached(kept) is None:
        cache_bytes(kept, _instanced(fonts(offline=offline) / YALDEVI.ttf))
    return kept


def _instanced(path: Path) -> bytes:
    """The variable font at `path`, at the regular weight, as a static font."""
    out = BytesIO()
    instantiateVariableFont(TTFont(path, recalcTimestamp=False), {"wght": WEIGHT}).save(out)
    return out.getvalue()


def _drawn(plot: Plot, font: Path) -> bytes:
    """The chart `matplotlib` draws of `plot`, measuring its text by `font`."""
    settings: dict[RcKeyType, str | float | bool] = {
        "svg.fonttype": "none",
        "svg.hashsalt": "eta-publish",
        "font.family": YALDEVI.name,
        "font.size": FONT_SIZE,
        "text.color": TEXT,
        "axes.labelcolor": TEXT,
        "axes.edgecolor": MUTED,
        "axes.facecolor": SURFACE,
        "figure.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.labelcolor": TEXT,
        "ytick.labelcolor": TEXT,
        "grid.color": GRID,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
    with _drawing:
        if str(font) not in _registered:
            font_manager.fontManager.addfont(str(font))
            _registered.add(str(font))
        with rc_context(settings):
            drawing = Drawing(figsize=(WIDTH, _height(plot)), layout="constrained")
            if plot.title:
                drawing.suptitle(fill(plot.title, TITLE_WRAP), fontsize=TITLE_SIZE, color=TEXT)
            if plot.kind is ChartKind.BAR:
                _bars(drawing, plot)
            elif plot.kind is ChartKind.COLUMN:
                _columns(drawing, plot)
            else:
                _lines(drawing, plot)
            out = BytesIO()
            drawing.savefig(out, format="svg", metadata={"Date": None})
    return out.getvalue()


def _height(plot: Plot) -> float:
    """How tall the chart is drawn, in inches: a bar chart by how many bars it has."""
    if plot.kind is not ChartKind.BAR:
        return 4.0
    rows = len(plot.categories) * (0.35 + 0.25 * len(plot.series))
    return max(2.5, rows + 1.2)


def _bars(drawing: Drawing, plot: Plot) -> None:
    """Horizontal bars, since what they are for is often a phrase,
    one row to a category, top to bottom in the table's order, grouped by series."""
    axes = drawing.add_subplot()
    count = len(plot.series)
    thickness = 0.8 / count
    for index, series in enumerate(plot.series):
        offset = (index - (count - 1) / 2) * thickness
        positions = [row + offset for row in range(len(plot.categories))]
        values = [nan if value is None else value for value in series.values]
        bars = axes.barh(
            positions,
            values,
            height=thickness * 0.9,
            color=SERIES_COLORS[index],
            label=series.name,
        )
        _set_apart(bars, series)
        axes.bar_label(
            bars,
            labels=["" if value is None else plot.unit.written(value) for value in series.values],
            padding=4,
            color=TEXT,
        )
    axes.set_yticks(range(len(plot.categories)), [_wrapped(c) for c in plot.categories])
    axes.invert_yaxis()
    axes.tick_params(axis="y", length=0)
    axes.xaxis.set_major_formatter(_ticks(plot.unit))
    axes.grid(axis="x")
    axes.set_axisbelow(True)
    axes.spines["left"].set_visible(False)
    axes.margins(x=0.12)
    axes.set_xlim(left=0)
    if plot.value_title:
        axes.set_xlabel(plot.value_title)
    if plot.category_title:
        axes.set_ylabel(plot.category_title)
    _legend(axes, plot)


def _columns(drawing: Drawing, plot: Plot) -> None:
    """Upright bars, one group to a category, left to right in the table's order,
    and a line across them for each series a linked chart draws as one.

    Not labeled with their values, as sideways bars are:
    a value like `$1,400,000` is wider than a column, so the gridlines say what each is,
    but for a series a linked chart sets to write them, above each column.
    """
    axes = drawing.add_subplot()
    count = max(1, sum(series.mark is None for series in plot.series))
    thickness = 0.8 / count
    columns = range(len(plot.categories))
    group = 0
    for index, series in enumerate(plot.series):
        if series.mark is ChartKind.LINE:
            # Without markers: the columns mark each category already,
            # and a marker on each of many reads as a dashed line rather than a line.
            _line(axes, columns, series, index, plot.unit, markers=False)
            continue
        offset = (group - (count - 1) / 2) * thickness
        group += 1
        bars = axes.bar(
            [column + offset for column in columns],
            [nan if value is None else value for value in series.values],
            width=thickness * 0.9,
            color=SERIES_COLORS[index],
            label=series.name,
        )
        _set_apart(bars, series)
        if series.labels is not None:
            _label_columns(axes, bars, plot, series, index)
    axes.set_xticks(columns, [_wrapped(c) for c in plot.categories])
    axes.tick_params(axis="x", length=0)
    axes.yaxis.set_major_formatter(_ticks(plot.unit))
    axes.grid(axis="y")
    axes.set_axisbelow(True)
    _leave_room_for_labels(axes, plot)
    _fit_values(drawing, axes)
    if all(v is None or v >= 0 for series in plot.series for v in series.values):
        axes.set_ylim(bottom=0)
    if plot.value_title:
        axes.set_ylabel(_wrapped(plot.value_title))
    if plot.category_title:
        axes.set_xlabel(plot.category_title)
    _legend(axes, plot)
    _fit_categories(drawing, axes)


def _lines(drawing: Drawing, plot: Plot) -> None:
    """A line for each series, with a marker on each value,
    placed by value along the x axis, labeled evenly, where every x value is a number."""
    axes = drawing.add_subplot()
    xs = plot.xs if plot.xs is not None else tuple(range(len(plot.categories)))
    for index, series in enumerate(plot.series):
        _line(axes, xs, series, index, plot.unit)
    if plot.xs is None:
        axes.set_xticks(xs, list(plot.categories))
    else:
        # Evenly spaced, as the values axis is, so the values between the rows are labeled too:
        # 2, 3, 4, 5, 6, 7, and 8, not only the 2, 3, 6, and 8 the table has rows for.
        # The steps are `matplotlib`'s own default ones,
        # and whole numbers stay whole, so 2 to 4 is not labeled 2.5.
        whole = all(x.is_integer() for x in plot.xs)
        axes.xaxis.set_major_locator(
            MaxNLocator(nbins="auto", steps=[1, 2, 2.5, 5, 10], integer=whole)
        )
        axes.xaxis.set_major_formatter(_ticks(Unit()))
    axes.yaxis.set_major_formatter(_ticks(plot.unit))
    axes.grid(axis="y")
    axes.set_axisbelow(True)
    _leave_room_for_labels(axes, plot)
    _fit_values(drawing, axes)
    if all(v is None or v >= 0 for series in plot.series for v in series.values):
        axes.set_ylim(bottom=0)
    if plot.value_title:
        axes.set_ylabel(_wrapped(plot.value_title))
    if plot.category_title:
        axes.set_xlabel(plot.category_title)
    _legend(axes, plot)
    if plot.xs is None:
        _fit_categories(drawing, axes)


def _line(
    axes: Axes, xs: Sequence[float], series: Series, index: int, unit: Unit, *, markers: bool = True
) -> None:
    """`series` as a line through `xs`, with a marker on each value where `markers` says,
    and on a value the chart sets apart, in its color, where it sets one apart,
    and each value written beside its point where the series' `labels` say."""
    values = [nan if value is None else value for value in series.values]
    axes.plot(
        xs,
        values,
        color=SERIES_COLORS[index],
        linewidth=2,
        marker=MARKERS[index] if markers else "",
        markersize=7,
        markeredgecolor=SURFACE,
        markeredgewidth=1.5,
        label=series.name,
    )
    for at, color in series.colors:
        if at < len(values) and series.values[at] is not None:
            axes.plot(
                [xs[at]],
                [values[at]],
                linestyle="none",
                color=color,
                marker=MARKERS[index],
                markersize=7,
                markeredgecolor=SURFACE,
                markeredgewidth=1.5,
            )
    if series.labels is not None:
        _label_points(axes, xs, series, index, series.labels, unit)


def _set_apart(bars: BarContainer, series: Series) -> None:
    """Each of `bars` whose value the chart sets apart in its own color, in that color."""
    for at, color in series.colors:
        if at < len(bars.patches):
            bars.patches[at].set_facecolor(color)


VALUE_LABEL_PLACEMENTS = {
    ChartKind.COLUMN: ("", "OUTSIDE_END"),
    ChartKind.BAR: ("", "OUTSIDE_END"),
    ChartKind.LINE: ("", "OUTSIDE_END", "ABOVE", "BELOW", "LEFT", "RIGHT", "CENTER"),
}
"""Where a linked chart's series of each kind may set its value labels, as Sheets names them,
for the ones this draws: a column's only above it, since inside it would need a color
that reads on the column's own, and a sideways bar's already written beside it."""

LABEL_ROOM = 0.12
"""How much of a plot's height is left above its tallest mark, for a label above it."""

LABEL_PADDING = 3.0
"""How far, in points, a value's label stands from its mark."""

LINE_LABEL_OFFSETS = {
    "": (0.0, 6.0, "center", "bottom"),
    "OUTSIDE_END": (0.0, 6.0, "center", "bottom"),
    "ABOVE": (0.0, 6.0, "center", "bottom"),
    "BELOW": (0.0, -6.0, "center", "top"),
    "LEFT": (-8.0, 0.0, "right", "center"),
    "RIGHT": (8.0, 0.0, "left", "center"),
    "CENTER": (0.0, 0.0, "center", "center"),
}
"""Where each of a line's label placements puts it from its point:
across and up in points, then its horizontal and vertical alignment."""


def _leave_room_for_labels(axes: Axes, plot: Plot) -> None:
    """Room above the tallest mark, where any series writes its values above its marks."""
    if any(series.labels is not None for series in plot.series):
        axes.margins(y=LABEL_ROOM)


MIN_LABEL_SIZE = 6.0
"""The smallest a value's label is set, in points, to keep from running into the next."""


def _fit_values(drawing: Drawing, axes: Axes) -> None:
    """The values written beside the marks, all set smaller, by half a point at a time,
    until none runs into the next, as far as `MIN_LABEL_SIZE` allows:
    a chart of many columns, each labeled, has them no wider than their columns."""
    written = sorted(
        (text for text in axes.texts if isinstance(text, Annotation) and text.get_text()),
        key=_across,
    )
    if not written:
        return
    size = FONT_SIZE
    while size > MIN_LABEL_SIZE and _crowded(drawing, written):
        size -= 0.5
        for text in written:
            text.set_fontsize(size)


def _across(text: Annotation) -> float:
    """Where along the axis the value `text` is written for is."""
    return float(text.xy[0])


def _label_columns(axes: Axes, bars: BarContainer, plot: Plot, series: Series, index: int) -> None:
    """Each of `bars` with its value written at its end, bold where `series` says,
    in the color of its bar, so the value is read with the bar it belongs to."""
    colors = dict(series.colors)
    labels = axes.bar_label(
        bars,
        labels=["" if value is None else plot.unit.written(value) for value in series.values],
        padding=LABEL_PADDING,
        fontweight="bold" if series.labels is not None and series.labels.bold else "normal",
    )
    for at, label in enumerate(labels):
        label.set_color(colors.get(at, SERIES_COLORS[index]))


def _label_points(
    axes: Axes, xs: Sequence[float], series: Series, index: int, labels: Labels, unit: Unit
) -> None:
    """Each value of `series` written beside its point on the line, as `labels` place it,
    in the color of the point."""
    colors = dict(series.colors)
    across, up, horizontal, vertical = LINE_LABEL_OFFSETS[labels.placement]
    for at, value in enumerate(series.values):
        if value is None:
            continue
        axes.annotate(
            unit.written(value),
            (xs[at], value),
            xytext=(across, up),
            textcoords="offset points",
            ha=horizontal,
            va=vertical,
            color=colors.get(at, SERIES_COLORS[index]),
            fontweight="bold" if labels.bold else "normal",
        )


LABEL_GAP = 2.0
"""How far apart, in pixels, two labels along the bottom must be not to run into each other."""


def _fit_categories(drawing: Drawing, axes: Axes) -> None:
    """The labels along the bottom turned upright where they run into each other,
    and where they still do, only every second, third, or so of them kept, as Sheets does.
    The chart is made taller by as much as the labels are, so the plot keeps its height.

    Measured as laid out, so only a chart with too many of them, or too long,
    has them turned or dropped.
    The measuring lays every chart out once more, though, which can move another chart's SVG
    by a fraction of a pixel.
    """
    labels = axes.get_xticklabels()
    if not _crowded(drawing, labels):
        return
    across = max(label.get_window_extent().height for label in labels)
    for label in labels:
        label.set_rotation(90)
    step = 1
    while step < len(labels) and _crowded(drawing, labels[::step]):
        step += 1
        for at, label in enumerate(labels):
            label.set_visible(at % step == 0)
    upright = max(label.get_window_extent().height for label in labels if label.get_visible())
    drawing.set_figheight(drawing.get_figheight() + (upright - across) / drawing.dpi)


def _crowded(drawing: Drawing, labels: Sequence[Text]) -> bool:
    """Whether any of `labels`, left to right, runs into the next, as `drawing` lays them out."""
    drawing.draw_without_rendering()
    boxes = [label.get_window_extent() for label in labels if label.get_text()]
    return any(left.x1 + LABEL_GAP > right.x0 for left, right in pairwise(boxes))


def _ticks(unit: Unit) -> FuncFormatter:
    """What labels an axis's ticks: each value as the table writes it, with its unit."""

    def written(value: float, _position: int | None) -> str:
        return unit.written(value)

    return FuncFormatter(written)


def _legend(axes: Axes, plot: Plot) -> None:
    """A legend above the chart, in a row, wherever there is more than one series to tell apart,
    in the order of the series, which `matplotlib` would not keep for lines among columns."""
    if len(plot.series) < 2:
        return
    names = [series.name for series in plot.series]
    handles, labels = axes.get_legend_handles_labels()
    ordered = sorted(zip(handles, labels, strict=True), key=lambda pair: names.index(pair[1]))
    axes.legend(
        [handle for handle, _ in ordered],
        [label for _, label in ordered],
        loc="lower left",
        bbox_to_anchor=(0, 1.02),
        ncols=len(plot.series),
        frameon=False,
        handlelength=1.5,
    )
