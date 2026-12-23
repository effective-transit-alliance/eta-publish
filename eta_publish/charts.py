"""A table drawn as a chart, where the line under it asks for one.

`Chart: bar`, `Chart: stacked bar`, `Chart: column`, or `Chart: line`, underlined as every label is,
directly under a table.
Its first column is what the values are for: a bar's label, or a line's x value.
The header row names the series, one to a column;
a second header row, with its first cell empty, names them instead,
and what the row above it says across them is what the values are.
The cell that names a series gives it its color, if it is shaded,
and the picture drawn on each of its bars, if it holds one, in a stacked bar chart.
Every other cell is a number, written with its unit if it has one,
like `60%`, `2.36 s`, or `$1,500`,
which is taken off to plot it and put back on the axis, its commas included.

A `Title:` line under the table titles the chart, drawn above it.

`Reference: <name>, <value>` lines among them draw a line across the plot at that value,
or, written `<name>, <low>–<high>` with an en dash, a line at each end of a range,
each named in the legend, in a color of its own.
`Reference: Average`, with no value, draws one at the mean of the chart's one series.
They run along the value axis, which reaches every one,
and are written in the unit of the table's cells.
One that cannot be read is warned about and left off the chart.

A table that cannot be drawn is published as the table it is, with a warning saying why.

Drawn with `matplotlib`, as an SVG whose text is text, set in Yaldevi as the pages are.
Its greys are plain greys, so `dark.with_dark_mode` gives it a dark mode,
and its series and references are colors that read on both.
The same plot always draws the same bytes: nothing in the file says when it was drawn,
and the ids `matplotlib` makes up are salted with a constant.
"""

from base64 import b64encode
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from html import escape
from importlib.metadata import version as distribution_version
from io import BytesIO
from itertools import count, groupby, pairwise, product, takewhile
from json import dumps
from math import cos, hypot, isclose, isfinite, nan, pow, radians, sin
from pathlib import Path
from statistics import fmean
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
lazy from matplotlib.artist import Artist
lazy from matplotlib.axes import Axes
lazy from matplotlib.container import BarContainer
lazy from matplotlib.figure import Figure as Drawing
lazy from matplotlib.font_manager import get_font
lazy from matplotlib.ft2font import FT2Font, Glyph, LoadFlags
lazy from matplotlib.lines import Line2D
lazy from matplotlib.offsetbox import (
    AnchoredOffsetbox,
    DrawingArea,
    HPacker,
    TextArea,
    VPacker,
)
lazy from matplotlib.path import Path as Outline
lazy from matplotlib.text import Annotation, Text
lazy from matplotlib.textpath import TextPath
lazy from matplotlib.ticker import FuncFormatter, MaxNLocator
lazy from matplotlib.transforms import ScaledTranslation, Transform
lazy from matplotlib.typing import LineStyleType, RcKeyType
lazy from PIL import Image as Pillow
lazy from PIL import ImageStat

from .build_cache import CacheKind, cache_bytes, cached_path, code_hash, read_cached
from .nodes import (
    Block,
    ChartKind,
    Labels,
    Paragraph,
    Part,
    Plot,
    Reference,
    Series,
    Shown,
    Table,
    Unit,
    plain_text,
)
from .nodes import Text as Inlined
from .routes import BULLETS, bracketed_routes

# Lazy, so reading a document's tables as charts, which the parser does,
# imports nothing that only drawing them needs.
lazy from .branding import CORNER_HEIGHT_SHARE, draw_svg
lazy from .dark import SPREAD
lazy from .fonts import YALDEVI, fonts
lazy from .images import svg_size

CHART_LABEL = "chart"

REFERENCE_LABEL = "reference"

AVERAGE = "Average"
"""What a `Reference:` line says, with no value, for a line at the mean, in any letter case."""

RANGE_DASH = "–"
"""What a `Reference:` line writes a range with: an en dash, which a minus never is."""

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

type Dashes = LineStyleType
"""How a line is dashed, as an alias so `Look`, which `dataclass` reads the types of as it is made,
does not load Matplotlib for a build whose charts are all in the cache."""

DASHES: tuple[LineStyleType, ...] = ("solid", (3, (3, 1.5)), (0, (1, 1)))
"""How the lines of each series of a group are dashed, where a chart's series are a grid:
as many as `SERIES_COLORS` leaves for two groups or more."""

SHARED_DASH = 4.0
"""How long each series' dashes are where its line and another's are one, in line widths."""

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
"""How many characters a bar's label or the title of an upright axis runs to before it wraps."""

LINE_WRAP = 60
"""How many characters a series' name or the title of the axis along the bottom runs to
before it wraps, about the plot's width."""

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
    """What a chart is known by: a hash of everything it is drawn from.

    A table has no object id in the Docs API, unlike an image,
    so this stands in for one.
    It names the file too when the chart has no title,
    so changing the numbers names a new file, as recropping an image does;
    a titled chart is named for its title.
    """
    return f"{CHART_PREFIX}{sha256(plot_key(plot).encode()).hexdigest()[:8]}"


def plot_key(plot: Plot) -> str:
    """A plot as text, to name and cache it by.

    A plot with no references or groups is written without those fields, which are the last,
    as it was written before they existed,
    so no chart that has none changes its name or has to be drawn again."""
    written = repr(plot)
    if plot.groups:
        return written
    written = written.removesuffix(", groups=(), groups_title='')") + ")"
    if plot.references:
        return written
    return written.removesuffix(", references=())") + ")"


def _cell_text(cell: list[Block]) -> str:
    """What a cell says, its marks dropped and its spaces collapsed,
    with a subway route still in its brackets, which say to draw its bullet."""
    return " ".join(
        " ".join(
            "".join(
                f"[{node.bullet}]" if node.bullet else node.text
                for node in block.content
                if isinstance(node, Inlined)
            )
            for block in cell
            if isinstance(block, Paragraph)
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


def _cells(table: Table) -> list[list[str]]:
    """What each cell of `table` says, every row as long as the longest."""
    rows = [[_cell_text(cell) for cell in row] for row in table.rows]
    width = max((len(row) for row in rows), default=0)
    return [row + [""] * (width - len(row)) for row in rows]


def header_rows(table: Table) -> int:
    """How many rows at the top of `table` are its header, read as a chart's.

    Under the first, a row with nothing in its first column is more of the header,
    unless what it holds is values, which is a row someone forgot to label.
    """

    def numeric(row: list[str]) -> bool:
        # A row under a group's combined cell has its category in the second column.
        values = row[2:] if row[1] and number(row[1]) is None else row[1:]
        return all(not cell or number(cell) is not None for cell in values)

    rows = _cells(table)
    headers = 1
    while headers < len(rows) and not rows[headers][0] and not numeric(rows[headers]):
        headers += 1
    return headers


def _groups(
    table: Table, rows: list[list[str]], headers: int, column: int, first: int
) -> list[str]:
    """What the combined header cells over `column` say, from the top,
    but for one over every series, which says what the values are instead.
    `rows` start at the table's column `first`."""
    covering = table.covering()
    at = column + first
    cells = dict.fromkeys(covering[r, at] for r in range(headers) if (r, at) in covering)
    series = len(rows[0]) - 1
    return [
        rows[r][c - first]
        for r, c in cells
        if 1 < table.spans[r, c].columns < series and rows[r][c - first]
    ]


def _grouped_rows(table: Table, rows: list[list[str]], headers: int) -> tuple[str, ...]:
    """Each row's group, for a table whose second column, too, says what its rows are for:
    the first column's cell beside it, combined down over the rows in that group.

    Told by a cell of the first column combined down over two or more rows of values,
    since a second column like `72 St` reads as a number in a unit, as `2.36 s` does.
    Empty for any other table, whose values start in its second column."""
    if len(rows[0]) < 3 or not any(
        r >= headers and c == 0 and span.rows > 1 for (r, c), span in table.spans.items()
    ):
        return ()
    covering = table.covering()
    return tuple(rows[covering.get((r, 0), (r, 0))[0]][0] for r in range(headers, len(rows)))


def plotted(table: Table, kind: ChartKind) -> Plot:
    """`table` read as a chart of `kind`, or `Unplottable` saying why it cannot be."""
    rows = _cells(table)
    width = len(rows[0]) if rows else 0
    if width < 2 or len(rows) < 2:
        raise Unplottable(
            "a chart is drawn from a header row over rows of values, "
            "with what each row is for in the first column, and this table has {} by {} cells",
            Shown(str(len(rows))),
            Shown(str(width)),
        )

    headers = header_rows(table)
    in_groups = _grouped_rows(table, rows, headers)
    first = 1 if in_groups else 0
    groups_title = next((row[0] for row in rows[:headers] if row[0]), "") if in_groups else ""
    rows = [row[first:] for row in rows]
    width -= first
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
    # Each series' own name and its groups', which are not what the header says across them all.
    names: set[str] = set()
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
        named = next((r for r in reversed(range(headers)) if header[r][column]), 0)
        name = header[named][column]
        # `Separate stops` is under each of three ways to pay, so it is told apart by which.
        groups = _groups(table, rows, headers, column, first)
        names.update(groups, [name])
        group = ""
        if name and name not in groups:
            group = groups[0] if len(groups) == 1 else ""
            groups.append(name)
        at = named, column + first
        held = table.pictures.get(at, []) if kind is ChartKind.STACKED_BAR else []
        icon = next((image.vector.uri for image in held if image.vector is not None), "")
        if groups or any(value is not None for value in values):
            series.append(
                Series(
                    name=": ".join(groups),
                    values=tuple(values),
                    group=group,
                    color=table.shades.get(at, ""),
                    icon=icon,
                )
            )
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

    # What the header says across the series, above their names: what they are.
    spanning = [cell for row in header[:-1] for cell in row[1:] if cell and cell not in names]
    value_title = " ".join(dict.fromkeys(spanning))
    if not value_title and len(series) == 1:
        value_title = series[0].name
    categories = tuple(row[0] for row in body)
    unit = replace(next(iter(units), Unit()), grouped=grouped)
    if kind is ChartKind.STACKED_BAR:
        for i, category_name in enumerate(categories):
            shares = [s.values[i] for s in series]
            if (
                unit.symbol != "%"
                or any(v is None or v < 0 for v in shares)
                or not isclose(sum(v for v in shares if v is not None), 100)
            ):
                raise Unplottable(
                    "write nonnegative percentages totaling 100% for {}", Shown(category_name)
                )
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
        unit=unit,
        title=" ".join(plain_text(table.title).split()),
        groups=in_groups,
        groups_title=groups_title,
    )


def _average(plot: Plot) -> Reference:
    """The mean of `plot`'s one series, its missing values left out,
    or `Unplottable` saying why it has none.

    A series with no values draws nothing, so it is not counted:
    a chart linked from Sheets may plot an empty column beside the one it shows.

    Written rounded to as many decimals as the values have, half away from zero, as Sheets rounds,
    so it reads as a label of one of them does.
    """
    each = [[value for value in series.values if value is not None] for series in plot.series]
    drawn = [values for values in each if values]
    if not drawn:
        raise Unplottable("the chart has no values to take the average of")
    if len(drawn) > 1:
        raise Unplottable(
            "an average needs a chart of one series, and this one has {}; "
            "write the value out, like {}",
            Shown(str(len(drawn))),
            Shown(f"Reference: {AVERAGE}, 30"),
        )
    [values] = drawn
    mean = fmean(values)
    decimals = next(at for at in count() if all(round(v, at) == v for v in values))
    rounded = Decimal(str(mean)).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP)
    return Reference(AVERAGE, mean, mean=plot.unit.written(float(rounded)))


def reference(text: str, plot: Plot) -> Reference:
    """What a `Reference:` line says after its label, as a reference across `plot`,
    or `Unplottable` saying what is wrong with it.

    `name, value` or `name, low–high`: split at the first comma,
    so a name has none and a value like `$1,500` keeps its own.
    Each value is written as a table's cells are, in the unit the chart's are.
    `Average` alone is the mean of the chart's values.
    """
    if text.strip().casefold() == AVERAGE.casefold():
        return _average(plot)
    unit = plot.unit
    name, comma, written = text.partition(",")
    name, written = name.strip(), written.strip()
    if not comma or not name or not written:
        raise Unplottable(
            "write it as a name and a value, like {} or {}, and this says {}",
            Shown("Reference: Goal, 30"),
            Shown("Reference: Goal, 20–30"),
            Shown(text.strip()),
        )
    ends = [end.strip() for end in written.split(RANGE_DASH)]
    if len(ends) > 2:
        raise Unplottable(
            "a range has two ends, and {} has {}", Shown(written), Shown(str(len(ends)))
        )
    values: list[float] = []
    for end in ends:
        read = number(end)
        if read is None and "-" in end[1:]:
            raise Unplottable(
                "{} is not a number; write a range with an en dash, {}, like {}",
                Shown(end),
                Shown(RANGE_DASH),
                Shown("20–30"),
            )
        if read is None:
            raise Unplottable(
                "{} is not a number; write one value, like {}, or a range, like {}",
                Shown(end),
                Shown("30"),
                Shown("20–30"),
            )
        # `60%` and `60 %` are one unit, and `900` and `1,500` too.
        if (read[1].symbol, read[1].before) != (unit.symbol, unit.before):
            raise Unplottable(
                "{} is not in the chart's unit, {}; "
                "write each value in it, both ends of a range too",
                Shown(end),
                Shown(unit.symbol or "none"),
            )
        values.append(read[0])
    if len(values) == 2 and values[0] >= values[1]:
        raise Unplottable(
            "a range runs from its lower end to its higher, and {} does not",
            Shown(written),
        )
    return Reference(name, *values)


# ---- drawing ------------------------------------------------------


def chart_svg(
    plot: Plot,
    *,
    logo: bool = False,
    offline: bool = False,
    pictures: Mapping[str, bytes] | None = None,
) -> bytes:
    """The chart of `plot`, as an SVG titled with its description,
    with room for the ETA logo beside its title where `logo` says it will get one.
    `pictures` is each SVG its series' `icon`s name, by its address;
    one that is not there is left off.

    Kept in `build_cache_dir` by everything it is drawn from:
    the plot, its pictures, `matplotlib` and `fontTools`, the font, how it is styled,
    and the code.
    So a build that has drawn it once never imports `matplotlib` for it again.
    """
    icons = {
        series.icon: pictures[series.icon]
        for series in plot.series
        if pictures is not None and series.icon in pictures
    }
    colors = [SERIES_COLORS, MARKERS, SURFACE, TEXT, MUTED, GRID, *BACKINGS]
    sizes = [WIDTH, FONT_SIZE, TITLE_SIZE, TITLE_WRAP, WEIGHT, SHARED_DASH]
    versions = [distribution_version(name) for name in ("matplotlib", "fonttools")]
    corner = CORNER_HEIGHT_SHARE if logo else 0
    key = dumps(
        [
            plot_key(plot),
            corner,
            versions,
            YALDEVI.sha256,
            colors,
            sizes,
            LABEL_WRAP,
            [sha256(icons[s.icon]).hexdigest() if s.icon in icons else None for s in plot.series],
            repr(BULLETS),
            _chart_code(),
        ]
    )
    kept = cached_path(CHARTS_KIND, key, ".svg")
    data = read_cached(kept)
    if data is None:
        font = _regular(offline)
        data = _titled(_drawn(plot, font, icons, logo=logo), plot.description, font)
        cache_bytes(kept, data)
    return data


def _chart_code() -> str:
    """A hash of the code that decides a chart's bytes."""
    return code_hash(
        _drawn,
        _with_room,
        _roomy,
        _clear_of_axis,
        _with_bullets,
        _bulleted,
        _glyph,
        _bullet,
        _leave_room_for_logo,
        _height,
        _bars,
        _stacked_bars,
        _placed_icons,
        _backing,
        _contrast,
        _luminance,
        _columns,
        _lines,
        _line,
        _plot,
        _shared,
        _grid,
        _look,
        _grid_legend,
        _set_apart,
        _references,
        _series_color,
        _from_zero,
        _fit_categories,
        _runs,
        _name_groups,
        _below,
        _turned_apart,
        _end_top,
        _touch,
        _letters,
        _unturned,
        _crowded,
        _ticks,
        _legend,
        _label_points,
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


def _drawn(plot: Plot, font: Path, icons: Mapping[str, bytes], *, logo: bool) -> bytes:
    """The chart `matplotlib` draws of `plot`, measuring its text by `font`,
    with `icons` each SVG on its bars, by its address."""
    plot = _with_room(plot)
    placed: list[str] = []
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
            elif plot.kind is ChartKind.STACKED_BAR:
                _stacked_bars(drawing, plot)
                placed = _placed_icons(drawing, plot, icons)
            elif plot.kind is ChartKind.COLUMN:
                _columns(drawing, plot)
            else:
                _lines(drawing, plot)
            # A legend is room enough already.
            if logo and plot.title and len(plot.series) == 1:
                _leave_room_for_logo(drawing)
            out = BytesIO()
            drawing.savefig(out, format="svg", metadata={"Date": None})
    chart, end, after = _with_bullets(out.getvalue(), font).rpartition(b"</svg>")
    return chart + "".join(placed).encode() + end + after


BULLET_ROOM = "\N{NO-BREAK SPACE}"
"""What is put before a bracketed route for `matplotlib` to leave its bullet room."""

LONE_BULLET_ROOM = BULLET_ROOM * 2
"""What is put on each side of a route that is the whole of a label, whose bullet is larger."""

BULLET_SIZE = 1.3
"""How wide a route's bullet is in a longer label, in the size of its text."""

LONE_BULLET_SIZE = 1.75
"""How wide a route's bullet is where it is the whole of a label."""

BLACK = "#00000b"
"""The black of a bullet's letters: a little blue, further from grey than `dark.SPREAD`,
so a dark page leaves it as it is, as it leaves the bullet."""


def _with_room(plot: Plot) -> Plot:
    """`plot` with room in its labels for the bullet of each route in brackets."""
    return replace(
        plot,
        categories=tuple(_roomy(label) for label in plot.categories),
        groups=tuple(_roomy(group) for group in plot.groups),
        category_title=_roomy(plot.category_title),
        value_title=_roomy(plot.value_title),
        series=tuple(
            replace(series, name=_roomy(series.name), group=_roomy(series.group))
            for series in plot.series
        ),
    )


def _roomy(label: str) -> str:
    out = ""
    done = 0
    for start, end, _ in bracketed_routes(label):
        if label == label[start:end]:
            return f"{LONE_BULLET_ROOM}{label}{LONE_BULLET_ROOM}"
        out += f"{label[done:start]}{BULLET_ROOM}{label[start:end]}"
        done = end
    return out + label[done:]


def _clear_of_axis(axes: Axes, plot: Plot) -> None:
    """The labels along the bottom of `plot`, and the title under them, moved down
    where one is a route's bullet, which is taller than the text it is measured as."""
    if any(label.startswith(LONE_BULLET_ROOM) for label in plot.categories):
        axes.tick_params(axis="x", pad=8)
        axes.xaxis.labelpad += 4


def _with_bullets(data: bytes, font: Path) -> bytes:
    """The drawing `data` with each route in brackets in its text drawn as its bullet.

    Done to the SVG, where each line of text is one element placed by its start, middle, or end,
    since `matplotlib` draws a text in one color and nothing behind a part of it.
    """
    out = ""
    left = data.decode()
    while (start := left.find("<text ")) >= 0:
        end = left.index("</text>", start) + len("</text>")
        text = left[start:end]
        if any(bracketed_routes(text)):
            text = _bulleted(ElementTree.fromstring(text), font)
        out += left[:start] + text
        left = left[end:]
    return (out + left).encode()


def _bulleted(line: ElementTree.Element, font: Path) -> str:
    """The line of text `line`, set in `font`, with each route in brackets in it as its bullet,
    in the room `_roomy` left for it."""
    said = line.text or ""
    style = dict(part.strip().split(": ", 1) for part in line.attrib["style"].split(";"))
    size = float(style["font-size"].removesuffix("px"))
    letters = get_font(font)
    letters.set_size(MEASURED_SIZE, 72)
    capital = _glyph(letters, "H").bbox[3] / 64 / MEASURED_SIZE

    def wide(text: str) -> float:
        advances = [_glyph(letters, character).linearHoriAdvance for character in text]
        return sum(advances) / 65536 / MEASURED_SIZE * size

    along = {"start": 0.0, "middle": 0.5, "end": 1.0}[style.pop("text-anchor", "start")]
    x = float(line.get("x", "0")) - along * wide(said)
    y = float(line.get("y", "0"))
    middle = y - capital * size / 2
    group = ElementTree.Element("g", {"transform": line.attrib["transform"]})
    words = "; ".join(f"{name}: {value}" for name, value in style.items())
    done = 0
    for start, end, route in [*bracketed_routes(said), (len(said), len(said), "")]:
        between = said[done:start]
        if between.strip():
            at = x + wide(said[: done + len(between) - len(between.lstrip())])
            place = {"style": words, "x": f"{at:.6g}", "y": f"{y:.6g}"}
            ElementTree.SubElement(group, "text", place).text = between.strip()
        if route:
            lone = said.startswith(LONE_BULLET_ROOM)
            diameter = size * (LONE_BULLET_SIZE if lone else BULLET_SIZE)
            first = start if lone else start - len(BULLET_ROOM)
            center = x + wide(said[:first]) + wide(said[first:end]) / 2
            _bullet(group, route, center, middle, diameter, capital)
        done = end
    return ElementTree.tostring(group, encoding="unicode")


MEASURED_SIZE = 1000
"""The size, in pixels, that text is measured at, to be scaled to the size it is set in."""


def _glyph(font: FT2Font, character: str) -> Glyph:
    return font.load_char(ord(character), flags=LoadFlags.NO_HINTING)


def _bullet(
    group: ElementTree.Element, route: str, x: float, y: float, diameter: float, capital: float
) -> None:
    """The bullet of `route` added to `group`, centered on `x` and `y`,
    with its letters as tall as `capital` of their size."""
    bullet = BULLETS[route]
    if bullet.express:
        reach = diameter * 0.58
        corners = ((x, y - reach), (x + reach, y), (x, y + reach), (x - reach, y))
        points = " ".join(f"{across:.6g},{down:.6g}" for across, down in corners)
        ElementTree.SubElement(group, "polygon", {"points": points, "fill": bullet.color})
    else:
        circle = {"cx": f"{x:.6g}", "cy": f"{y:.6g}", "r": f"{diameter / 2:.6g}"}
        ElementTree.SubElement(group, "circle", {**circle, "fill": bullet.color})
    size = diameter * (0.4 if len(bullet.letters) > 1 else 0.65)
    down = y + capital * size / 2
    color = BLACK if bullet.text_color == "#000000" else bullet.text_color
    style = f"font-size: {size:.6g}px; font-family: '{YALDEVI.name}'; "
    style += f"text-anchor: middle; fill: {color}"
    place = {"style": style, "x": f"{x:.6g}", "y": f"{down:.6g}"}
    letters = ElementTree.SubElement(group, "text", place)
    letters.text = bullet.letters


LOGO_CLEARANCE = 2
"""How far under the logo's corner the plot starts, in points,
so that the gridline along its top is not in the corner too."""


def _leave_room_for_logo(drawing: Drawing) -> None:
    """The plot started under the corner the logo goes in, beside the title,
    with the chart that much taller, so the plot is not squeezed.

    A gridline reaching up into the corner would otherwise put the logo above the whole chart.
    """
    drawing.draw_without_rendering()
    (axes,) = drawing.axes
    inches = drawing.get_figheight()
    corner = drawing.get_figwidth() * CORNER_HEIGHT_SHARE + LOGO_CLEARANCE / 72
    plot = axes.get_position()
    short = corner - (1 - plot.y1) * inches
    if short <= 0:
        return
    # Moved by hand from here, which the layout would undo.
    drawing.set_layout_engine("none")
    taller = inches + short
    titles = [(text, (1 - text.get_position()[1]) * inches) for text in drawing.texts]
    drawing.set_figheight(taller)
    axes.set_position(
        (plot.x0, plot.y0 * inches / taller, plot.width, plot.height * inches / taller)
    )
    for text, down in titles:
        text.set_y(1 - down / taller)


def _height(plot: Plot) -> float:
    """How tall the chart is drawn, in inches: a bar chart by how many bars it has."""
    if plot.kind is ChartKind.STACKED_BAR:
        return 1.5 + 1.35 * len(plot.categories)
    if plot.kind is not ChartKind.BAR:
        return 4.0
    rows = len(plot.categories) * (0.35 + 0.25 * len(plot.series))
    return max(2.5, rows + 1.2)


def _series_color(plot: Plot, index: int, place: int | None = None) -> str:
    """The color series `index` is drawn in: the one its header cell is shaded,
    or else the one at `place` in `SERIES_COLORS`, its own place if not given.

    Black is written a shade lighter: `matplotlib` leaves black unwritten,
    so a dark page would have nothing to swap, as for `TEXT`."""
    shade = plot.series[index].color
    if shade == "#000000":
        return "#010101"
    return shade or SERIES_COLORS[index if place is None else place]


BAR_SHARE = 0.8
"""How much of its row a stacked bar is as thick as; the rest is between it and the next."""


def _stacked_bars(drawing: Drawing, plot: Plot) -> None:
    """One percentage bar per row, divided into each series' share."""
    axes = drawing.add_subplot()
    rows = range(len(plot.categories))
    starts = [0.0 for _ in rows]
    for index, series in enumerate(plot.series):
        values = [v or 0.0 for v in series.values]
        axes.barh(
            rows,
            values,
            height=BAR_SHARE,
            left=starts,
            color=_series_color(plot, index),
            label=series.name,
        )
        starts = [a + b for a, b in zip(starts, values, strict=True)]
    labels = [_wrapped(c) for c in plot.categories]
    if plot.groups:
        labels = [_wrapped(f"{c} ({g})") for c, g in zip(plot.categories, plot.groups, strict=True)]
    axes.set_yticks(rows, labels)
    axes.tick_params(axis="y", length=0)
    axes.set_ylim(len(rows) - 0.5, -0.5)
    axes.set_xlim(0, 100)
    axes.set_xticks([0, 25, 50, 75, 100])
    axes.xaxis.set_major_formatter(_ticks(plot.unit))
    axes.grid(axis="x")
    axes.set_axisbelow(True)
    if plot.value_title:
        axes.set_xlabel(fill(plot.value_title, LINE_WRAP))
    if plot.category_title:
        axes.set_ylabel(_wrapped(plot.category_title))
    _references(axes, plot, across=True)
    _legend(drawing, axes, plot)


BACKINGS = ("#fffff0", "#14141f")
"""What a picture that would not show on its bar is drawn on, whichever it shows on better.

A little yellow and a little blue, further from grey than `dark.SPREAD`,
so a dark page leaves them as they are, as it leaves the picture."""

LEAST_CONTRAST = 3.0
"""The least contrast a picture may have with its bar,
which is what WCAG asks of a graphic: https://www.w3.org/TR/WCAG22/#non-text-contrast."""


def _luminance(color: Sequence[float]) -> float:
    """How light a color of three channels up to 255 looks, from 0 to 1, as WCAG says."""
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else pow((c + 0.055) / 1.055, 2.4)
        for c in (channel / 255 for channel in color)
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(one: Sequence[float], other: Sequence[float]) -> float:
    """How far apart two colors look, from 1 to 21, as WCAG says."""
    dark, light = sorted((_luminance(one), _luminance(other)))
    return (light + 0.05) / (dark + 0.05)


def _backing(picture: Pillow.Image, bar: str) -> str | None:
    """Which of `BACKINGS` to draw `picture` on, to be seen on a bar of the color `bar`,
    or `None` where it shows on the bar itself, or has a background of its own.

    By the mean of what of it is not transparent.
    Always on a grey bar, which a dark page draws in another grey,
    so a picture that shows on it in one may not in the other."""
    alpha = picture.getchannel("A")
    if alpha.histogram()[255] == picture.width * picture.height:
        return None
    mean = ImageStat.Stat(picture.convert("RGB"), alpha.point([0] * 128 + [255] * 128)).mean
    behind = bytes.fromhex(bar[1:])
    if max(behind) - min(behind) > SPREAD and _contrast(mean, behind) >= LEAST_CONTRAST:
        return None
    return max(BACKINGS, key=lambda backing: _contrast(mean, bytes.fromhex(backing[1:])))


def _placed_icons(drawing: Drawing, plot: Plot, icons: Mapping[str, bytes]) -> list[str]:
    """Each series' SVG, as it is, centered on each of its bars, as large as fits there,
    on a circle of its `_backing` where it needs one, which is drawn on `drawing`.

    Each is an `image` for the chart's own SVG, which `matplotlib` cannot put an SVG in.
    An `image` keeps its ids and styles apart from the chart's and from each other's,
    and out of reach of the dark page's rules, since a bar is one color on both."""
    placed: list[str] = []
    if not icons:
        return placed
    (axes,) = drawing.axes
    # What an SVG is drawn at, a unit to a point.
    drawing.set_dpi(72)
    # Measured once everything else is laid out, which is what decides how large the bars are.
    drawing.draw_without_rendering()
    box = axes.get_window_extent()
    thickness = box.height * BAR_SHARE / len(plot.categories)
    starts = [0.0 for _ in plot.categories]
    for index, series in enumerate(plot.series):
        values = [value or 0.0 for value in series.values]
        middles = [start + value / 2 for start, value in zip(starts, values, strict=True)]
        starts = [start + value for start, value in zip(starts, values, strict=True)]
        if series.icon not in icons:
            continue
        icon = icons[series.icon]
        _, width, height = svg_size(icon, "draw it on a bar")
        backing = _backing(draw_svg(icon.decode()), _series_color(plot, index))
        source = f"data:image/svg+xml;base64,{b64encode(icon).decode()}"
        for row, (middle, value) in enumerate(zip(middles, values, strict=True)):
            if not value:
                continue
            across = box.width * value / 100
            if backing is None:
                scale = 0.7 * min(across / width, thickness / height)
            else:
                circle = 0.9 * min(across, thickness)
                scale = 0.85 * circle / hypot(width, height)
                axes.plot(
                    middle,
                    row,
                    marker="o",
                    markersize=circle,
                    markeredgewidth=0,
                    color=backing,
                    zorder=4,
                )
            x, up = axes.transData.transform((middle, row))
            wide, tall = scale * width, scale * height
            left, top = x - wide / 2, drawing.bbox.height - up - tall / 2
            placed.append(
                f'<image x="{left:.6g}" y="{top:.6g}" width="{wide:.6g}" height="{tall:.6g}"'
                f' href="{source}"/>'
            )
    return placed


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
            color=_series_color(plot, index),
            label=series.name,
        )
        _set_apart(bars, series)
        axes.bar_label(
            bars,
            labels=["" if value is None else plot.unit.written(value) for value in series.values],
            padding=4,
            color=TEXT,
        )
    # Up the side there is room for each one's group beside it, and no row under them for it.
    named = [f"{c} ({g})" for c, g in zip(plot.categories, plot.groups, strict=False)]
    labels = named or plot.categories
    axes.set_yticks(range(len(plot.categories)), [_wrapped(c) for c in labels])
    axes.invert_yaxis()
    axes.tick_params(axis="y", length=0)
    axes.xaxis.set_major_formatter(_ticks(plot.unit))
    axes.grid(axis="x")
    axes.set_axisbelow(True)
    axes.spines["left"].set_visible(False)
    axes.margins(x=0.12)
    _references(axes, plot, across=True)
    axes.set_xlim(left=min([0.0, *(r.low for r in plot.references)]))
    if plot.value_title:
        axes.set_xlabel(fill(plot.value_title, LINE_WRAP))
    if plot.category_title:
        axes.set_ylabel(_wrapped(plot.category_title))
    _legend(drawing, axes, plot)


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
            _line(axes, columns, series, _look(plot, index), plot.unit, markers=False)
            continue
        offset = (group - (count - 1) / 2) * thickness
        group += 1
        bars = axes.bar(
            [column + offset for column in columns],
            [nan if value is None else value for value in series.values],
            width=thickness * 0.9,
            color=_series_color(plot, index),
            label=series.name,
        )
        _set_apart(bars, series)
        if series.labels is not None:
            _label_columns(axes, bars, plot, series, index)
    runs = _runs(plot)
    axes.set_xticks(columns, [_wrapped(c) for c in plot.categories])
    axes.tick_params(axis="x", length=0)
    _clear_of_axis(axes, plot)
    axes.yaxis.set_major_formatter(_ticks(plot.unit))
    axes.grid(axis="y")
    axes.set_axisbelow(True)
    _references(axes, plot)
    _leave_room_for_labels(axes, plot)
    _fit_values(drawing, axes)
    if _from_zero(plot):
        axes.set_ylim(bottom=0)
    if plot.value_title:
        axes.set_ylabel(_wrapped(plot.value_title))
    if plot.category_title:
        axes.set_xlabel(fill(plot.category_title, LINE_WRAP))
    _legend(drawing, axes, plot)
    _fit_categories(drawing, axes)
    _name_groups(drawing, axes, runs)


def _lines(drawing: Drawing, plot: Plot) -> None:
    """A line for each series, with a marker on each value,
    placed by value along the x axis, labeled evenly, where every x value is a number.

    Where two lines are one, they alternate in dashes, or only the last drawn would be seen."""
    axes = drawing.add_subplot()
    xs = plot.xs if plot.xs is not None else tuple(range(len(plot.categories)))
    for index, series in enumerate(plot.series):
        _line(axes, xs, series, _look(plot, index), plot.unit, shared=_shared(plot, index))
    runs = _runs(plot)
    if plot.xs is None:
        axes.set_xticks(xs, list(plot.categories))
        _clear_of_axis(axes, plot)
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
    _references(axes, plot)
    _leave_room_for_labels(axes, plot)
    _fit_values(drawing, axes)
    if _from_zero(plot):
        axes.set_ylim(bottom=0)
    if plot.value_title:
        axes.set_ylabel(_wrapped(plot.value_title))
    if plot.category_title:
        axes.set_xlabel(fill(plot.category_title, LINE_WRAP))
    _legend(drawing, axes, plot)
    if plot.xs is None:
        _fit_categories(drawing, axes)
        _name_groups(drawing, axes, runs)


REFERENCE_WIDTH = 2.0
"""How thick a reference's line is, in points: thicker than the grid's, to stand out from it."""


def _from_zero(plot: Plot) -> bool:
    """Whether the value axis starts at zero: where nothing it shows is below it,
    the references included."""
    return all(v is None or v >= 0 for series in plot.series for v in series.values) and all(
        r.low >= 0 for r in plot.references
    )


def _reference_colors(plot: Plot) -> list[str]:
    """The color of each reference of `plot`, in order: the next of `SERIES_COLORS`
    after those its series are drawn in, so none is a series' color,
    and like them, it reads on a white page and a dark one, and apart from them.
    Past the last of them, `MUTED`, a grey, which a dark page swaps with the others."""
    grid = _grid(plot)
    used = len(grid[0]) if grid is not None else len(plot.series)
    shades = {series.color for series in plot.series}
    left = [color for color in SERIES_COLORS[used:] if color not in shades]
    return [left[at] if at < len(left) else MUTED for at in range(len(plot.references))]


def _reference_ends(one: Reference) -> list[float]:
    """Where the lines of `one` are drawn: at its value, or at each end of its range."""
    return [one.low] if one.high is None else [one.low, one.high]


def _references(axes: Axes, plot: Plot, *, across: bool = False) -> None:
    """Each reference of `plot` as a line, or two for a range, across it, along its value axis:
    across the plot where the values run along the bottom, as a bar chart's do, else up it.

    A range is a line at each end, in the one color.
    Each is a solid line in a color of its own, from `_reference_colors`, over the columns,
    and each is labeled for the legend once, which `_legend` lists after the series,
    and has an id of its own in the SVG, `reference-1` for the first,
    and `reference-1-high` for the top of a range.
    """
    draw = axes.axvline if across else axes.axhline
    for at, (one, color) in enumerate(zip(plot.references, _reference_colors(plot), strict=True)):
        for end, value in enumerate(_reference_ends(one)):
            drawn = draw(
                value,
                color=color,
                linewidth=REFERENCE_WIDTH,
                zorder=3,
                label=one.legend if not end else "_nolegend_",
            )
            drawn.set_gid(f"reference-{at + 1}" + ("-high" if end else ""))


@dataclass(frozen=True)
class Look:
    """What tells a series' line from the others'."""

    color: str
    marker: str
    dashes: Dashes = "solid"


def _grid(plot: Plot) -> tuple[list[str], list[str]] | None:
    """The groups of the series of a line chart and the names in each, where they are a grid:
    each of the same names in each group, as `Separate stops` and `Same stops` are
    under each of three ways to pay."""
    groups = list(dict.fromkeys(series.group for series in plot.series))
    names = list(dict.fromkeys(series.own_name for series in plot.series))
    each = [(series.group, series.own_name) for series in plot.series]
    if plot.kind is not ChartKind.LINE or "" in groups or len(groups) < 2 or len(names) < 2:
        return None
    return (groups, names) if sorted(each) == sorted(product(groups, names)) else None


def _look(plot: Plot, index: int) -> Look:
    """How the line of series `index` looks: with a color and a marker of its own,
    or in a grid, with its group's color, and the marker and the dashes of its name in each.
    Either way, in the color its header cell is shaded, if it is."""
    grid = _grid(plot)
    if grid is None:
        return Look(_series_color(plot, index), MARKERS[index])
    groups, names = grid
    series = plot.series[index]
    name = names.index(series.own_name)
    color = _series_color(plot, index, groups.index(series.group))
    return Look(color, MARKERS[name], DASHES[name])


def _shared(plot: Plot, index: int) -> list[tuple[int, int]]:
    """For each step of series `index` from one value to the next,
    how many series' lines are the same there, and how many of those are drawn before it."""
    steps = [list(pairwise(series.values)) for series in plot.series]
    shared: list[tuple[int, int]] = []
    for at, step in enumerate(steps[index]):
        same = [other for other, theirs in enumerate(steps) if theirs[at] == step]
        shared.append((1, 0) if None in step else (len(same), same.index(index)))
    return shared


def _line(
    axes: Axes,
    xs: Sequence[float],
    series: Series,
    look: Look,
    unit: Unit,
    *,
    markers: bool = True,
    shared: Sequence[tuple[int, int]] = (),
) -> None:
    """`series` as a line through `xs`, with a marker on each value where `markers` says,
    and on a value the chart sets apart, in its color, where it sets one apart,
    and each value written beside its point where the series' `labels` say.

    Where `_shared` says its line is others' too, they alternate in dashes:
    the first drawn is solid, and each over it dashed, to let the rest through."""
    values = [nan if value is None else value for value in series.values]
    dashes: list[LineStyleType] = [
        (before * SHARED_DASH, (SHARED_DASH, (lines - 1) * SHARED_DASH))
        if before
        else "solid"
        if lines > 1
        else look.dashes
        for lines, before in shared
    ]
    if all(dash == look.dashes for dash in dashes):
        _plot(axes, xs, values, look, markers=markers, label=series.name)
    else:
        at = 0
        for dash, steps in groupby(dashes):
            end = at + len(list(steps))
            stretch = slice(at, end + 1)
            _plot(axes, xs[stretch], values[stretch], replace(look, dashes=dash), markers=False)
            at = end
        _plot(axes, xs, values, replace(look, dashes="none"))
        # Nothing drawn, but what the legend shows: the line as it is where it is alone.
        _plot(axes, [], [], look, label=series.name)
    for at, color in series.colors:
        if at < len(values) and series.values[at] is not None:
            _plot(axes, [xs[at]], [values[at]], replace(look, color=color, dashes="none"))
    if series.labels is not None:
        _label_points(axes, xs, series, look.color, series.labels, unit)


def _plot(
    axes: Axes,
    xs: Sequence[float],
    values: Sequence[float],
    look: Look,
    *,
    markers: bool = True,
    label: str | None = None,
) -> None:
    axes.plot(
        xs,
        values,
        color=look.color,
        linewidth=2,
        linestyle=look.dashes,
        marker=look.marker if markers else "",
        markersize=7,
        markeredgecolor=SURFACE,
        markeredgewidth=1.5,
        label=label,
    )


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
"""The smallest a value's label, or a label along the bottom, is set, in points,
to keep from running into the next."""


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
        label.set_color(colors.get(at, _series_color(plot, index)))


def _label_points(
    axes: Axes, xs: Sequence[float], series: Series, color: str, labels: Labels, unit: Unit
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
            color=colors.get(at, color),
            fontweight="bold" if labels.bold else "normal",
        )


LABEL_GAP = 2.0
"""How far apart, in pixels, two labels along the bottom must be not to run into each other."""

SLANT = 45.0
"""How far, in degrees, crowded labels along the bottom are turned, reading up to the right."""


def _fit_categories(drawing: Drawing, axes: Axes) -> None:
    """The labels along the bottom, every one of them, turned where they run into each other:
    slanted, reading up to the right, the top of each one's end under its tick,
    where that keeps their letters apart, else upright where that does,
    and else slanted and set smaller, by half a point at a time, until their letters are apart,
    as far as `MIN_LABEL_SIZE` allows.
    The chart is made taller by as much as the labels are, so the plot keeps its height.

    Measured as laid out, so only a chart with too many of them, or too long, has them turned.
    The measuring lays every chart out once more, though, which can move another chart's SVG
    by a fraction of a pixel.
    """
    labels = [label for label in axes.get_xticklabels() if label.get_text()]
    if not _crowded(drawing, labels):
        return
    below = _below(drawing, axes, labels)
    placed = [label.get_transform() for label in labels]
    if not _turned_apart(drawing, axes, labels, placed, SLANT) and not _turned_apart(
        drawing, axes, labels, placed, 90.0
    ):
        size = FONT_SIZE
        while not _turned_apart(drawing, axes, labels, placed, SLANT) and size > MIN_LABEL_SIZE:
            size -= 0.5
            for label in labels:
                label.set_fontsize(size)
    taller = _below(drawing, axes, labels) - below
    drawing.set_figheight(drawing.get_figheight() + taller / drawing.dpi)


GROUP_GAP = 4.0
"""How far, in points, a group's line is under its columns' labels, and its name under that."""


Run = tuple[str, int, int]
"""A group's name, and its first and last columns."""


def _runs(plot: Plot) -> list[Run]:
    """The groups of `plot`'s categories, each with the columns it spans,
    from the combined cell beside them in the table.

    Only for categories along the bottom, where a group's name under its columns
    saves writing it in each label;
    a bar chart's run up the side, with room for each one's group beside it instead."""
    runs: list[Run] = []
    column = 0
    for group, members in groupby(plot.groups):
        count = len(list(members))
        runs.append((group, column, column + count - 1))
        column += count
    return runs


def _name_groups(drawing: Drawing, axes: Axes, runs: Sequence[Run]) -> None:
    """Each group's name written once, under its columns' labels, wherever they end up,
    with a line over it as wide as its columns, so it reads as a bracket;
    and the axis's title moved under them, and the chart made taller by as much,
    so the plot keeps its height."""
    if not runs:
        return
    labels = [label for label in axes.get_xticklabels() if label.get_text()]
    below = _below(drawing, axes, labels) * 72 / drawing.dpi
    line_at = ScaledTranslation(0, -(below + GROUP_GAP) / 72, drawing.dpi_scale_trans)
    name_at = ScaledTranslation(0, -(below + 2 * GROUP_GAP) / 72, drawing.dpi_scale_trans)
    names = []
    for group, first, last in runs:
        axes.add_line(
            Line2D(
                [first - 0.4, last + 0.4],
                [0, 0],
                color=MUTED,
                linewidth=0.8,
                transform=axes.get_xaxis_transform() + line_at,
                clip_on=False,
            )
        )
        names.append(
            axes.text(
                (first + last) / 2,
                0,
                _wrapped(group),
                ha="center",
                va="top",
                transform=axes.get_xaxis_transform() + name_at,
                clip_on=False,
            )
        )
    drawing.draw_without_rendering()
    lowest = min(name.get_window_extent().y0 for name in names)
    reach = axes.get_window_extent().y0 - lowest
    taller = reach - below * drawing.dpi / 72
    axes.xaxis.labelpad += taller * 72 / drawing.dpi
    drawing.set_figheight(drawing.get_figheight() + taller / drawing.dpi)


def _below(drawing: Drawing, axes: Axes, labels: Sequence[Text]) -> float:
    """How far, in pixels, `labels` reach below the plot, as `drawing` lays them out."""
    drawing.draw_without_rendering()
    lowest = min(label.get_window_extent().y0 for label in labels)
    return float(axes.get_window_extent().y0 - lowest)


Box = tuple[float, float, float, float]
"""Where a letter is, in pixels, from the left, bottom, right, and top."""


def _turned_apart(
    drawing: Drawing, axes: Axes, labels: Sequence[Text], placed: Sequence[Transform], angle: float
) -> bool:
    """Whether `labels`, turned `angle` degrees to read up to the right, keep their letters apart,
    by `LABEL_GAP`, as `drawing` lays them out, from where they were `placed`.

    Each is moved so that, slanted, the top of its last letter's right side is right under its tick,
    and upright, its letters are centered on its tick.
    Turned the same way, each is the next one moved along and across its line of text,
    by as much as their ticks are apart, so each letter of one is held up
    against each letter of the next few, as `TextPath` draws them.
    Their boxes would overlap for any long slanted label, and their lines' heights,
    which make room for any letter of the font, are much more than these letters need,
    so neither is what is compared.
    """
    turn = radians(angle)
    dpi = drawing.dpi
    letters: list[list[Box]] = []
    for label, transform in zip(labels, placed, strict=True):
        boxes = _letters(label, dpi)
        if angle == 90.0:
            top = max((box[3] for box in boxes), default=0.0)
            bottom = min((box[1] for box in boxes), default=0.0)
            drop = (top + bottom) / 2
        else:
            drop = _end_top(label, dpi)
        # Down the label's own lines by `drop` is this far right and down the page.
        moved = ScaledTranslation(
            drop * sin(turn) / dpi, -drop * cos(turn) / dpi, drawing.dpi_scale_trans
        )
        label.update(
            {"rotation": angle, "rotation_mode": "anchor", "ha": "right", "va": "baseline"}
        )
        label.set_transform(transform + moved)
        letters.append([(left, low - drop, right, high - drop) for left, low, right, high in boxes])
    drawing.draw_without_rendering()
    ticks = [float(axes.transData.transform((label.get_position()[0], 0))[0]) for label in labels]
    reach = (
        max((box[3] for boxes in letters for box in boxes), default=0.0)
        - min((box[1] for boxes in letters for box in boxes), default=0.0)
        + LABEL_GAP
    )
    for first in range(len(labels)):
        for second in range(first + 1, len(labels)):
            apart = ticks[second] - ticks[first]
            if apart * sin(turn) > reach:
                break
            if _touch(letters[first], letters[second], apart * cos(turn), -apart * sin(turn)):
                return False
    return True


def _end_top(label: Text, dpi: float) -> float:
    """How far, in pixels, the last letter of `label` reaches above its baseline."""
    prop = label.get_fontproperties()
    size = prop.get_size_in_points() * dpi / 72
    last = label.get_text().rstrip()[-1:]
    return float(TextPath((0, 0), last, size=size, prop=prop).get_extents().y1)


def _touch(first: Sequence[Box], second: Sequence[Box], along: float, up: float) -> bool:
    """Whether any of the letters `first` comes within `LABEL_GAP` of any of `second`,
    moved `along` and `up`."""
    return any(
        a_left < b_right + along + LABEL_GAP
        and b_left + along < a_right + LABEL_GAP
        and a_bottom < b_top + up + LABEL_GAP
        and b_bottom + up < a_top + LABEL_GAP
        for a_left, a_bottom, a_right, a_top in first
        for b_left, b_bottom, b_right, b_top in second
    )


def _letters(label: Text, dpi: float) -> list[Box]:
    """Where `label`'s letters are, each outline of them, in pixels,
    from the end of its last line's baseline: of a label of more than one line, its whole box."""
    lines = label.get_text().split("\n")
    prop = label.get_fontproperties()
    size = prop.get_size_in_points() * dpi / 72
    outlines = TextPath((0, 0), lines[-1], size=size, prop=prop).to_polygons()
    extents = [Outline(outline).get_extents() for outline in outlines]
    boxes = [(float(e.x0), float(e.y0), float(e.x1), float(e.y1)) for e in extents]
    end = max((box[2] for box in boxes), default=0.0)
    if len(lines) > 1:
        width, height = _unturned(label)
        return [(-width, min((box[1] for box in boxes), default=0.0), 0.0, height)]
    return [(left - end, bottom, right - end, top) for left, bottom, right, top in boxes]


def _unturned(label: Text) -> tuple[float, float]:
    """How wide and tall `label`'s box is, in pixels, every line of it, as if it were not turned."""
    turned = label.get_rotation()
    label.set_rotation(0)
    extent = label.get_window_extent()
    label.set_rotation(turned)
    return float(extent.width), float(extent.height)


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


LEGEND_LINE = 48.0
"""How long a line is in a legend that is a grid, in points:
enough for dashes on both sides of its marker, centered on it."""


LEGEND_REFERENCE = 24.0
"""How long a reference's sample is in a legend that is a grid, in points."""


def _reference_column(plot: Plot, row: float) -> Artist:
    """The references of `plot` as a small legend of their own, a row for each,
    as tall as a line of text, `row`: a sample of its line, and its name."""
    rows: list[Artist] = [TextArea("")]
    for one, color in zip(plot.references, _reference_colors(plot), strict=True):
        sample = DrawingArea(LEGEND_REFERENCE, row)
        sample.add_artist(
            Line2D([0, LEGEND_REFERENCE], [row / 2] * 2, color=color, linewidth=REFERENCE_WIDTH)
        )
        rows.append(HPacker(children=[sample, TextArea(one.legend)], align="center", sep=4))
    return VPacker(children=rows, align="left", sep=4)


def _grid_legend(
    drawing: Drawing, axes: Axes, plot: Plot, groups: list[str], names: list[str]
) -> bool:
    """A legend above the chart with a row for each group and a column for each name in them,
    each name centered over its lines, or nothing if it is wider than the chart.

    The references are a column of their own after the names, a row for each.
    With the chart that much taller, as `_legend` makes it."""
    # As tall as a line of text with a letter as tall as any and one as deep.
    measured = drawing.text(0, 0, "lp")
    row = measured.get_window_extent().height * 72 / drawing.dpi
    measured.remove()
    columns: list[Artist] = [
        VPacker(children=[TextArea(text) for text in ("", *groups)], align="left", sep=4)
    ]
    for name in names:
        cells: list[Artist] = [TextArea(name)]
        for group in groups:
            (index,) = [
                at
                for at, series in enumerate(plot.series)
                if (series.group, series.own_name) == (group, name)
            ]
            look = _look(plot, index)
            cell = DrawingArea(LEGEND_LINE, row)
            cell.add_artist(
                Line2D(
                    [0, LEGEND_LINE / 2, LEGEND_LINE],
                    [row / 2] * 3,
                    color=look.color,
                    linewidth=2,
                    linestyle=look.dashes,
                    marker=look.marker,
                    markevery=[1],
                    markersize=7,
                    markeredgecolor=SURFACE,
                    markeredgewidth=1.5,
                )
            )
            cells.append(cell)
        columns.append(VPacker(children=cells, align="center", sep=4))
    if plot.references:
        columns.append(_reference_column(plot, row))
    legend = AnchoredOffsetbox(
        "lower left",
        child=HPacker(children=columns, align="top", sep=16),
        bbox_to_anchor=(0, 1.02),
        bbox_transform=axes.transAxes,
        frameon=False,
    )
    axes.add_artist(legend)
    # Over the plot, which would otherwise cut it off, and leave no room for it.
    legend.set_clip_on(False)
    # Measured outside the layout, which would squeeze the plot to fit one too wide.
    legend.set_in_layout(False)
    drawing.draw_without_rendering()
    box = legend.get_window_extent()
    if box.x1 > drawing.bbox.width:
        legend.remove()
        return False
    legend.set_in_layout(True)
    drawing.set_figheight(drawing.get_figheight() + box.height / drawing.dpi - row / 72)
    return True


def _legend(drawing: Drawing, axes: Axes, plot: Plot) -> None:
    """A legend above the chart, wherever there is more than one series to tell apart,
    in the order of the series, which `matplotlib` would not keep for lines among columns.

    In one row if it fits the chart's width, or else in as many as it takes,
    with the chart that much taller, so the plot is not squeezed, from its side or from above.
    """
    names = [series.name for series in plot.series] + [r.legend for r in plot.references]
    if len(names) < 2:
        return
    grid = _grid(plot)
    if grid is not None and _grid_legend(drawing, axes, plot, *grid):
        return
    handles, labels = axes.get_legend_handles_labels()
    ordered = sorted(zip(handles, labels, strict=True), key=lambda pair: names.index(pair[1]))
    heights: list[float] = []
    for columns in range(len(ordered), 0, -1):
        legend = axes.legend(
            [handle for handle, _ in ordered],
            [fill(label, LINE_WRAP) for _, label in ordered],
            loc="lower left",
            bbox_to_anchor=(0, 1.02),
            ncols=columns,
            frameon=False,
            handlelength=1.5,
        )
        # Measured outside the layout, which would squeeze the plot to fit one too wide.
        legend.set_in_layout(False)
        drawing.draw_without_rendering()
        box = legend.get_window_extent()
        legend.set_in_layout(True)
        heights.append(box.height)
        if box.x1 <= drawing.bbox.width:
            break
    drawing.set_figheight(drawing.get_figheight() + (heights[-1] - heights[0]) / drawing.dpi)
