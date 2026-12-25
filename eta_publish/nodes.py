"""The document tree every emitter renders from.

The only intermediate representation:
the parser builds it, and each emitter walks it independently.
The HTML is not rendered from the Markdown,
which would lose the figure source/caption/credit distinction,
superscripts, and exact link targets,
and would create a second source of truth the moment anyone edited the `.md`.

It carries what ETA publications use, not what a Google Doc can express.
Anything the parser cannot place here becomes a warning rather than a silent drop.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time
from enum import Enum
from pathlib import Path
from string import ascii_letters
from typing import TypedDict, override
from urllib.parse import urlsplit

from . import PACKAGE_NAME
from .check_names import Check
from .routes import spoken

# ---- where in the document -----------------------------------------


def utf16_length(text: str) -> int:
    """How long `text` is in UTF-16 code units, which is how Docs counts.

    Python counts code points, and the two differ for every character outside
    the Basic Multilingual Plane, an emoji say, which is one code point and two units.
    An index into a paragraph computed the Python way lands one unit short
    for every such character before it.
    """
    # Most text is ASCII, where the two agree, and asking is cheaper than encoding.
    if text.isascii():
        return len(text)
    return len(text.encode("utf-16-le")) // 2


@dataclass(frozen=True)
class Location:
    """A stretch of the document, as Docs' own `Range` names one.

    In UTF-16 code units, as Docs counts, and in the coordinates of the response
    the build parsed. That response is read with open suggestions left out
    (`PREVIEW_WITHOUT_SUGGESTIONS`), so wherever one is open the live document's
    indices after it differ, by the length of each suggested insertion before
    that point: whatever writes to the document at one of these has to map it
    onto the live document first.

    An empty one, `start == end`, is a point between two characters,
    where something would be inserted.
    """

    tab_id: str
    """The tab, or empty for a document with no tabs, which the API reads as its first."""

    segment_id: str | None
    """The footnote this is in, by its id, or `None` for the body."""

    start: int
    end: int

    @property
    def empty(self) -> bool:
        """Whether this is a point rather than a stretch."""
        return self.start == self.end

    def part(self, text: str, start: int, end: int) -> Location:
        """Where `text[start:end]` is, for this the location of exactly `text`.

        `start` and `end` count code points, as Python indexes `text`.
        A smart chip is one unit of the document whatever it shows,
        a person's name or a date, so a location that is not as long as its text
        is a chip, and any part of the text is in the whole of it.
        """
        if self.end - self.start != utf16_length(text):
            return self
        if text.isascii():
            # Counted alike, so no part of `text` needs measuring.
            return Location(self.tab_id, self.segment_id, self.start + start, self.start + end)
        return Location(
            self.tab_id,
            self.segment_id,
            self.start + utf16_length(text[:start]),
            self.start + utf16_length(text[:end]),
        )

    def through(self, last: Location) -> Location:
        """From the start of this to the end of `last`."""
        return replace(self, end=last.end)


# ---- inline content ------------------------------------------------


@dataclass(frozen=True)
class Archived:
    """Where a snapshot of one source lives, or why there is none.

    `snapshot` and `timestamp` are the capture; `error` is a capture that was
    tried and did not happen, which is a third state and not the absence of one.
    A source nothing has ever tried is simply missing from the record, and a
    later build submits it; one recorded here with an `error` is one a later
    build already knows the answer for, and so does not submit again and again
    forever. Some URLs cannot be archived at all: a page behind a login, and
    every `mp.weixin.qq.com` link the publications cite.
    """

    snapshot: str = ""
    timestamp: str = ""
    """When the snapshot was taken, as the 14 digits Wayback writes, or the
    date the attempt failed."""
    error: str = ""
    pending: bool = False
    """Whether `error` is about the moment rather than the source: the archive
    was busy, refused for now, or is still capturing it. Published as not
    archived like any failure, and asked about again by the next build that can.
    Recorded rather than left missing, so an offline build publishes the same."""

    said: str = ""
    """All the service or the connection said, where `error` is `pending`:
    `error` is short enough to publish beside the source, and this is the
    warning's, recorded so an offline build warns the same."""

    job: str = ""
    """The Save Page Now job that made the capture or failed to, if this build's
    request made it: what to ask the service about when a capture goes missing."""

    version: str = ""
    """A permanent link to the version of a Wikipedia or Wikimedia Commons page
    the publication read, where no capture could be made: its `oldid` link.

    Published as `versioned` rather than `archived`. It stays as long as
    Wikimedia keeps that version, which is nearly always but not always:
    a deleted page takes its old versions with it."""

    versioned: str = ""
    """When `version` was recorded, as `YYYYMMDD`: the version current then."""

    pages: int = 0
    """How many pages the document has, if it is a PDF cited by page, or 0.

    Counted once from the capture and recorded with it, because a capture does
    not change and an offline build has to be able to check a `#page=` against
    it. A source nothing has counted, or that is not a PDF, is 0.
    """

    @property
    def reason(self) -> str:
        """Why it was not archived, as a reader is shown it: `error` without its `error:`.

        Wayback starts every reason with it, and beside "not archived" it says nothing.
        """
        return self.error.removeprefix("error:")

    @property
    def date(self) -> str:
        """The capture written out, e.g. `Sep 3, 2024`.

        The month as its three letters, so that a list of them is all one width
        rather than as wide as whichever month is longest.

        A reader checking a source against the page it cites is asking when the
        publication read it, and 14 digits is not an answer anyone reads.
        Whatever does not parse as a date is shown as it is, which is the same
        choice `dateline` makes and for the same reason.

        `undated` where there is no timestamp at all, as for an archive.today short link,
        which says nothing of when it was taken: an empty link would be no way to it.
        """
        if not self.timestamp:
            return "undated"
        return _long_date(self.timestamp[:8], month="%b")

    @property
    def version_date(self) -> str:
        """When `version` was recorded, written out as `date` is."""
        return _long_date(self.versioned, month="%b")


@dataclass(frozen=True)
class Text:
    """A run of text sharing one style.

    `sup` and `sub` are separate from bold/italic
    because footnote references and units rely on them,
    and Typst spells them differently from HTML.
    """

    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    """Struck through, as Docs draws it, so a page shows what the document does."""
    color: str | None = None
    """The color the doc sets the text in, as `#rrggbb`, or `None` for the page's own.

    Never on a link, which is colored as the site colors its links,
    and never black, which is the page's own color on a light page
    and would be unreadable on a dark one."""
    sup: bool = False
    sub: bool = False
    href: str | None = None
    written_href: str | None = field(default=None, compare=False, repr=False)
    """The link as the document writes it, where that is not `href`:
    an archived copy, of which `href` is the page. For changing the link in the document."""
    location: Location | None = field(default=None, compare=False, repr=False)
    """Where the run is in the document, or `None` where the response did not say.

    Exactly this run's text, so a part of it is `location.part`,
    or, for a smart chip, the one unit the chip is."""
    when: date | datetime | None = field(default=None, compare=False, repr=False)
    """For a date smart chip, when it says, as `parse.chip_when` reads it; `None` for any other run.

    The text is only the chip's day, and the due dates in the header have times."""

    smart_chip: bool = field(default=False, compare=False, repr=False)
    """Whether the text stands in for a Docs smart chip."""

    italic_heading_id: str = field(default="", compare=False, repr=False)
    """The id Docs gives the heading `href` goes to, where the document only names it in italics.
    For making it a link to the heading in the document."""

    bullet: str = ""
    """The subway route, one of `routes.BULLETS`, that this is the bullet of, or empty for text.

    `text` is then what the bullet says, `7` for the `[7]` in the document,
    so whatever reads only text reads that,
    and `location` is the brackets too, longer than the text, as a chip's is shorter."""


@dataclass(frozen=True)
class LineBreak:
    """A soft line break inside a paragraph, from Shift+Enter in Docs.

    Docs encodes these as a vertical tab inside the text run
    rather than as a paragraph boundary.
    Left alone they reach the published page as a raw control character,
    and they hide that a `Credit:` line following one
    is a credit rather than part of the caption.
    """


@dataclass
class FootnoteRef:
    """A reference to a footnote, identified by the Docs footnote id.

    The parser numbers these in document order,
    so a reference and its definition cannot disagree.
    """

    footnote_id: str
    number: int
    location: Location | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True)
class Crop:
    """How much of an image the document trims from each side.

    Docs stores a crop as fractions of the original,
    so the file it serves is always the uncropped one.
    Nothing downstream can express this:
    Markdown has no way to crop, and a CSS crop would not reach the PDF.
    So the crop is applied to the file,
    which is what the document's own `Uncropped Source:` lines imply anyway.
    """

    left: float = 0.0
    right: float = 0.0
    top: float = 0.0
    bottom: float = 0.0

    @property
    def trims(self) -> bool:
        """Whether any side is trimmed by more than `key` rounds away.

        Docs stores an untrimmed side as a leftover like `1.1e-16` as well as a negative one,
        which is no crop, but would otherwise name the file as though it were.
        """
        return any(round(side, 6) for side in (self.left, self.right, self.top, self.bottom))

    @property
    def key(self) -> str:
        """Changing this renames the file."""
        if not self.trims:
            return ""
        return f"|{self.left:.6f},{self.right:.6f},{self.top:.6f},{self.bottom:.6f}"

    def box(self, width: int, height: int) -> tuple[int, int, int, int]:
        """The pixel box to keep, for an original of this size."""
        return (
            round(self.left * width),
            round(self.top * height),
            width - round(self.right * width),
            height - round(self.bottom * height),
        )


@dataclass(frozen=True)
class Vector:
    """A vector original the document names beside a rasterized copy.

    Google Docs cannot place an SVG,
    so a chart is pasted as a PNG and the real file linked beside it on an `SVG:` line.
    Every output here can show the vector,
    so the raster is only a stand-in for the editor.
    """

    file_id: str
    """The Drive file id, which is what the API downloads by.

    Empty for a link outside Drive, which is downloaded from `uri` instead.
    """

    filename: str
    title: str = ""
    uri: str = ""


class ChartKind(Enum):
    """What a `Chart:` line under a table asks for it to be drawn as."""

    BAR = "bar"
    """Bars running sideways."""

    STACKED_BAR = "stacked bar"
    """One horizontal bar per row, divided into percentages."""

    COLUMN = "column"
    """Bars standing upright."""

    LINE = "line"


@dataclass(frozen=True)
class Labels:
    """How a series writes each of its values beside its mark: a linked Sheets chart's setting."""

    placement: str
    """Where, as Sheets names it, such as `OUTSIDE_END`, or nothing where the chart does not say."""

    bold: bool
    """Whether they are written in bold."""


@dataclass(frozen=True, repr=False)
class Series:
    """One column of a charted table: its name, and a value for each of the table's rows.

    `None` for a cell left empty, which draws nothing there.
    """

    name: str
    values: tuple[float | None, ...]

    mark: ChartKind | None = None
    """How it is drawn where it is not as the chart is, as a combination chart's lines are
    among its columns: a linked Sheets chart's own setting. `None` draws it as the chart is."""

    colors: tuple[tuple[int, str], ...] = ()
    """The values the chart sets apart in a color of their own, as `#990000`, by index from 0:
    a linked Sheets chart's own setting. A table's chart sets none apart."""

    labels: Labels | None = None
    """How it writes its values beside its marks, where it does: a linked Sheets chart's own
    setting. `None` writes none, as a table's chart does for a column or a line."""

    group: str = ""
    """What the one header cell combined over it and the series beside it says,
    which `name` starts with: `Off-board fares` of `Off-board fares: Same stops`."""

    color: str = ""
    """The color it is drawn in, as `#cc0000`: the shading of the header cell that names it.
    Empty draws it in the next of the chart's own colors."""

    icon: str = ""
    """The address of the SVG drawn on each of its bars,
    which the picture in the same header cell links, or empty for none: see `Chart.pictures`."""

    @property
    def own_name(self) -> str:
        """What tells it from the others of its group: `Same stops` of the same."""
        return self.name.removeprefix(f"{self.group}: ")

    @override
    def __repr__(self) -> str:
        """As a dataclass writes it, but for `labels`, `group`, `color`, and `icon`,
        left out where there is none,
        so a chart that has none is named and cached as it was before they were drawn."""
        fields = f"name={self.name!r}, values={self.values!r}, mark={self.mark!r}, "
        fields += f"colors={self.colors!r}"
        if self.labels is not None:
            fields += f", labels={self.labels!r}"
        if self.group:
            fields += f", group={self.group!r}"
        if self.color:
            fields += f", color={self.color!r}"
        if self.icon:
            fields += f", icon={self.icon!r}"
        return f"Series({fields})"


@dataclass(frozen=True)
class Unit:
    """What a charted table's numbers are written with, as `60%`, `2.36 s`, or `$1,500` are.

    Taken off to plot them, and put back on the axis they are read along.
    """

    symbol: str = ""
    spaced: bool = False
    """Whether a space comes between the number and the symbol: `2.36 s` but `60%`."""

    before: bool = False
    """Whether the symbol is written before the number, as a currency's is: `$1,500`."""

    grouped: bool = False
    """Whether the thousands are separated by commas, as in `1,500,000`."""

    def written(self, value: float) -> str:
        """`value` as the table would write it, as an axis labels its ticks."""
        # A minus goes before a currency symbol, `-$5`, not between it and the digits.
        sign = "-" if self.before and value < 0 else ""
        number = self._digits(abs(value) if sign else value)
        space = " " if self.spaced else ""
        if not self.symbol:
            return number
        if self.before:
            return f"{sign}{self.symbol}{space}{number}"
        return f"{number}{space}{self.symbol}"

    def _digits(self, value: float) -> str:
        """`value`'s digits, with commas between the thousands where the table has them.

        Rounded to 12 significant digits first, which a value from a table never has more of,
        so a tick's `0.30000000000000004` is written `0.3`,
        and never in an exponent, which `1.5e+06` would otherwise be.
        """
        if not self.grouped:
            return f"{value:g}"
        rounded = float(f"{value:.12g}")
        return f"{int(rounded):,}" if rounded.is_integer() else f"{rounded:,}"


@dataclass(frozen=True, repr=False)
class Reference:
    """A value the values of a chart are held against, drawn across it: a line at one value,
    or a range between two, as a `Reference:` line under the chart asks for."""

    name: str
    """What it is, as the legend and the alt text call it."""

    low: float
    """The value a line is at, or the lower end of a range."""

    high: float | None = None
    """The upper end of a range, or `None` for a line."""

    mean: str = field(default="", kw_only=True)
    """How the value is written where it is the mean of the chart's, as `Reference: Average` asks:
    rounded, since `low` is exact. Empty where the document wrote the value itself."""

    @property
    def legend(self) -> str:
        """What the legend calls it: with its value where that is computed, `Average (29)`,
        since the document says it nowhere else."""
        return f"{self.name} ({self.mean})" if self.mean else self.name

    @override
    def __repr__(self) -> str:
        """As a dataclass writes it, but for `mean`, left out where there is none,
        so a chart with a reference that has none is named and cached as one without the field."""
        fields = f"name={self.name!r}, low={self.low!r}, high={self.high!r}"
        if self.mean:
            fields += f", mean={self.mean!r}"
        return f"Reference({fields})"


@dataclass(frozen=True)
class Plot:
    """A table read as the chart a `Chart:` line under it asks for.

    Frozen, and nothing but values, because it is everything the chart is drawn from:
    the drawing is cached by it, and it is known by it,
    and so is the file of an untitled one.
    """

    kind: ChartKind
    categories: tuple[str, ...]
    """The first column below the header, as written: a bar's label, or a line's x value.

    A subway route is in its brackets here, `[7]`, as it is in the names of the series,
    since that is what says to draw its bullet."""

    xs: tuple[float, ...] | None
    """The first column as numbers, for a line chart whose x values all are,
    so unevenly spaced ones like 2, 3, 6, and 8 are placed by value.
    `None` places the categories evenly, in the order the table has them."""

    series: tuple[Series, ...]
    category_title: str
    """What the first column's header calls it, as the axis the categories are along."""

    value_title: str
    """What the values are, as the axis they are read along:
    a header spanning every series, or the one series' own name."""

    unit: Unit = field(default_factory=lambda: Unit())

    title: str = ""
    """What the chart is titled, drawn above it:
    a linked Sheets chart's own title, or the `Title:` line under a `Chart:` table."""

    references: tuple[Reference, ...] = ()
    """The lines and ranges the `Reference:` lines under the chart ask for,
    drawn across the plot along its value axis, in the unit of `unit`."""

    groups: tuple[str, ...] = ()
    """Each category's group, from a combined cell beside it in a table that has one,
    written once under its columns; empty for a table without."""

    groups_title: str = ""
    """What the header calls the groups, for the alt text; the axis is not titled by it."""

    @property
    def description(self) -> str:
        """The chart in a sentence, as alt text says what is in a picture.

        A label's subway route in brackets is said as its bullet is.
        What is plotted against what, not the numbers:
        the table under the chart holds those, for whoever wants them.
        """
        names = [series.name for series in self.series if series.name]
        if self.value_title and len(self.series) > 1:
            plotted = f"{self.value_title} ({_listed(names)})" if names else self.value_title
        else:
            plotted = _listed(names) or self.value_title or "values"
        across = self.category_title or "category"
        if self.groups:
            across = f"{across} by {self.groups_title or 'group'}"
        marks = {series.mark or self.kind for series in self.series}
        if marks == {ChartKind.COLUMN, ChartKind.LINE}:
            sentence = f"Column and line chart of {plotted} for each {across}."
        elif self.kind is ChartKind.STACKED_BAR:
            sentence = f"Stacked bar chart of {plotted} for each {across}."
        elif self.kind is ChartKind.BAR:
            sentence = f"Bar chart of {plotted} for each {across}."
        elif self.kind is ChartKind.COLUMN:
            sentence = f"Column chart of {plotted} for each {across}."
        else:
            sentence = f"Line chart of {plotted} by {across}."
        if self.references:
            sentence = f"{sentence.removesuffix('.')} with {_listed(self._reference_phrases())}."
        return spoken(f"{self.title}: {sentence}" if self.title else sentence)

    def _reference_phrases(self) -> list[str]:
        """What each reference says, as `a reference line, Goal, at 30`."""
        written = self.unit.written
        return [
            f"a reference line, {r.name}, at {r.mean or written(r.low)}"
            if r.high is None
            else f"a reference range, {r.name}, from {written(r.low)} to {written(r.high)}"
            for r in self.references
        ]


def _listed(names: list[str]) -> str:
    """Names joined as a sentence lists them, with the Oxford comma."""
    if len(names) <= 2:
        return " and ".join(names)
    return f"{', '.join(names[:-1])}, and {names[-1]}"


@dataclass(frozen=True)
class Image:
    """An inline image.

    `object_id` is the Docs `inlineObjectId`, which is stable across edits.
    Filenames derive from it rather than from a counter,
    so inserting one image into a 54-image publication
    does not rename the other 53 or move their published URLs.
    """

    object_id: str
    filename: str

    named: bool = False
    """Whether the document said which file this is, in a `Source:` line.

    Not a question the filename can answer: an image with no name publishes
    under `img-` and a hash, and a `Source:` line is free to name a file
    called `img-something.jpg`."""

    alt: str = ""
    source_uri: str | None = None
    crop: Crop = field(default_factory=lambda: Crop())
    vector: Vector | None = None
    location: Location | None = field(default=None, compare=False, repr=False)
    """Where the image is in the document: the one unit an inline object is."""

    live_uri: str = ""
    """Where the picture's own file is: what its `Source:` line links,
    or the `Social Title Card:` line for the card.
    A file in one of our GitHub repos is its raw URL.

    Downloaded in place of the copy pasted into the document,
    which Docs shrinks, and which goes stale when the file changes and nobody pastes it again.
    The document's crop is still applied to it."""

    live_is_ours: bool = False
    """Whether `live_uri` is a file in one of our GitHub repos,
    which is published even where the document's copy is another picture:
    a chart is drawn again there without being pasted again."""

    live_file_id: str = ""
    """The Drive file `live_uri` links, which is downloaded through the API, where it links one."""

    linked_chart: bool = False
    """Linked from Sheets, including when only the Docs picture is available."""

    plot: Plot | None = None
    """The table this is a chart of, for the picture of a `Chart`,
    which is drawn from it rather than downloaded."""


Inline = Text | LineBreak | FootnoteRef | Image


def plain_text(content: list[Inline]) -> str:
    """Inline content with every mark dropped, for reading rather than rendering.

    A table of contents entry, the file a `Source:` line names,
    the caption an image borrows when Docs gave it no description:
    each wants what the run says, not how it is set.
    A break, a footnote reference, and an image say nothing in a line,
    so each contributes nothing.
    """
    return "".join(i.text for i in content if isinstance(i, Text))


def bullet_runs(content: list[Inline]) -> list[Inline | tuple[Text, ...]]:
    """`content` with each route bullet put together with the text around it of the same style.

    Together they are one run of the document, so a link with a bullet in it stays one link.
    A run with no bullet is left by itself.
    """
    out: list[Inline | tuple[Text, ...]] = []
    for node in content:
        last = out[-1] if out else None
        before = last if isinstance(last, tuple) else (last,) if isinstance(last, Text) else ()
        if (
            isinstance(node, Text)
            and before
            and (node.bullet or before[-1].bullet)
            and replace(before[-1], text=node.text, bullet=node.bullet) == node
        ):
            out[-1] = (*before, node)
        elif isinstance(node, Text) and node.bullet:
            out.append((node,))
        else:
            out.append(node)
    return out


def sliced(run: Text, start: int, end: int | None = None) -> Text:
    """`run` with only `run.text[start:end]` left, and its location moved to match."""
    stop = len(run.text) if end is None else end
    location = run.location
    if location is not None:
        location = location.part(run.text, start, stop)
    return replace(run, text=run.text[start:stop], location=location)


def locate(content: list[Inline], start: int, end: int) -> Location | None:
    """Where `plain_text(content)[start:end]` is in the document.

    `None` where a run it touches has no location, or where it would run
    from one segment of the document into another.
    """
    runs: list[tuple[int, Text]] = []
    offset = 0
    for node in content:
        if isinstance(node, Text) and node.text:
            runs.append((offset, node))
            offset += len(node.text)
    if not runs or not 0 <= start <= end <= offset:
        return None
    # The run a stretch starts in, and the one it ends in. Where the stretch
    # touches a boundary between two, it starts in the later and ends in the earlier.
    first = next(
        ((at, run) for at, run in runs if start < at + len(run.text)),
        runs[-1],
    )
    last = next(((at, run) for at, run in runs if end <= at + len(run.text)), runs[-1])
    if end == start:
        last = first
    if first[1].location is None or last[1].location is None:
        return None
    opened = first[1].location.part(first[1].text, start - first[0], start - first[0])
    closed = last[1].location.part(last[1].text, end - last[0], end - last[0])
    if (opened.tab_id, opened.segment_id) != (closed.tab_id, closed.segment_id):
        return None
    if end == start:
        if opened.empty:
            return opened
        # A point beside a chip, which has no inside to put it in.
        at_end = start - first[0] == len(first[1].text)
        point = opened.end if at_end else opened.start
        return replace(opened, start=point, end=point)
    return replace(opened, end=closed.end)


def span(content: list[Inline]) -> Location | None:
    """Where the text of `content` is in the document, from its first character to its last."""
    return locate(content, 0, len(plain_text(content)))


# ---- block content -------------------------------------------------


@dataclass
class Paragraph:
    content: list[Inline] = field(default_factory=list)
    location: Location | None = field(default=None, compare=False, repr=False)
    """Where the paragraph is in the document, its closing newline included.

    Every block and list item has one, `None` where the response did not say."""


@dataclass
class Heading:
    level: int
    """2 through 6. The title is not a heading; it is `Document.title`."""

    anchor: str
    """A published URL, so it must not move
    when an unrelated section is added elsewhere."""

    content: list[Inline] = field(default_factory=list)
    location: Location | None = field(default=None, compare=False, repr=False)


class ListKind(Enum):
    BULLET = "bullet"
    NUMBER = "number"


@dataclass
class ListItem:
    content: list[Inline] = field(default_factory=list)
    children: list[ListItem] = field(default_factory=list)
    location: Location | None = field(default=None, compare=False, repr=False)


@dataclass
class List:
    kind: ListKind
    items: list[ListItem] = field(default_factory=list)
    location: Location | None = field(default=None, compare=False, repr=False)


@dataclass
class Figure:
    """An image together with the lines the doc attaches to it.

    ETA publications write a caption, a `Credit:` line,
    and an optional `Source:` line after the image.
    Keeping the three distinct lets HTML class them separately
    and lets Typst place the credit differently from the caption.
    """

    image: Image
    source: list[Inline] = field(default_factory=list)
    caption: list[Inline] = field(default_factory=list)
    credit: list[Inline] = field(default_factory=list)
    location: Location | None = field(default=None, compare=False, repr=False)
    """The image's own paragraph; the lines around it carry their own runs' locations."""

    data: Table | None = None
    """The numbers a chart linked from Sheets is drawn from, published under it.
    A `Chart` has its own table, which the document has, for the same."""

    caption_or_credit_start: Location | None = field(default=None, compare=False, repr=False)
    """Where a standalone caption or credit paragraph begins, if that came first."""

    late_assets: list[tuple[list[Inline], Location | None]] = field(
        default_factory=list, compare=False, repr=False
    )
    """Asset lines written after the caption or credit, with a movable paragraph where available."""


@dataclass(frozen=True)
class CellSpan:
    """How many columns and rows of a table one cell takes, as Docs combines them."""

    columns: int = 1
    rows: int = 1


@dataclass
class Table:
    rows: list[list[list[Block]]] = field(default_factory=list)
    """Rows of cells; each cell holds blocks.

    Every row has every column, as Docs has them:
    one a combined cell covers is there too, with nothing in it."""

    spans: dict[tuple[int, int], CellSpan] = field(default_factory=dict)
    """How far each combined cell reaches, by its row and column; the rest take one of each."""

    shades: dict[tuple[int, int], str] = field(default_factory=dict)
    """The color each shaded cell is shaded, as `#cc0000`, by its row and column.
    A table is published unshaded; in the header of a charted one,
    it is the color of the series the cell names."""

    pictures: dict[tuple[int, int], list[Image]] = field(default_factory=dict)
    """The pictures in each header cell of a table with a `Chart:` line under it,
    by its row and column: to draw on the bars of the series the cell names,
    so they are not among the cell's blocks, and the table is published without them."""

    header_rows: int = 0
    """How many rows at the top are its header, where that is known:
    a chart's table, which is read to draw it."""

    title: list[Inline] = field(default_factory=list)
    """What the `Title:` line under it says after the label, published as its caption,
    or empty where there is no such line."""

    location: Location | None = field(default=None, compare=False, repr=False)
    """The whole table; the blocks in each cell carry their own."""

    def covering(self) -> dict[tuple[int, int], tuple[int, int]]:
        """Where the combined cell over each row and column it takes is, its own included."""
        return {
            (row + down, column + across): (row, column)
            for (row, column), span in self.spans.items()
            for down in range(span.rows)
            for across in range(span.columns)
        }

    def laid_out(self) -> list[list[tuple[list[Block], CellSpan]]]:
        """The rows as a page lays them out: each cell with what it takes,
        and without the ones another covers."""
        covering = self.covering()
        return [
            [
                (cell, self.spans.get((r, c), CellSpan()))
                for c, cell in enumerate(row)
                if covering.get((r, c), (r, c)) == (r, c)
            ]
            for r, row in enumerate(self.rows)
        ]


@dataclass
class Chart:
    """A table drawn as the chart the `Chart:` line under it asks for.

    The picture is a figure like any other, drawn from `figure.image.plot`
    rather than downloaded, so it is sized, opened larger, and given a dark mode
    the way every figure is.
    The table is kept as the document has it, under the chart, for its numbers.
    """

    figure: Figure
    table: Table

    @property
    def pictures(self) -> list[Image]:
        """The pictures drawn on its bars, which it needs the files of to be drawn,
        though none is a figure."""
        drawn = {series.icon for series in self.plot.series}
        return [
            image
            for images in self.table.pictures.values()
            for image in images
            if image.vector is not None and image.vector.uri in drawn
        ]

    @property
    def plot(self) -> Plot:
        plot = self.figure.image.plot
        if plot is None:
            raise ValueError(f"chart {self.figure.image.filename} has nothing to draw")
        return plot


class Platform(Enum):
    """Where an embedded video or post lives, which decides how it is played."""

    YOUTUBE = "youtube"
    X = "x"
    BLUESKY = "bluesky"
    DRIVE = "drive"
    """A media file in Drive, which the build downloads and the site serves itself."""
    AUDIO = "audio"
    """A direct audio URL outside Drive."""


@dataclass
class Embed:
    """A video, audio recording, or post from a paragraph linking to one.

    Written that way in the document because that is what pasting a link gives:
    Docs has no way to place a video, and a link on its own line is the one
    thing a writer does that says "show this here" rather than "cite this".
    A link inside a sentence is a citation, and stays one.

    `key` is what the platform calls it: a video id, a post id,
    `handle/rkey` for Bluesky, or a Drive file id.
    """

    url: str
    platform: Platform
    key: str
    start: int = 0
    """Where a YouTube link asks to start, in seconds, from its `t=`."""

    end: int | None = None
    """Where a YouTube video stops, in seconds, from a comment's `Time:` or `Clip:` line."""

    cited: bool = True
    """Whether it is one of the publication's sources, which a comment's own video is not."""

    audio: bool = False
    """An `Audio:` line, including a Drive recording."""

    vertical: bool = False
    """Whether it is a YouTube Short, which is taller than it is wide.
    Played in a landscape frame, it is a strip down the middle of one."""

    warning: list[Inline] = field(default_factory=list)
    """The `Warning:` line under it, label and all, which the reader is shown first:
    `Warning: Graphic Content: a man is hit by a train`, or empty where there is none."""

    warning_kind: str = ""
    """What its `Warning:` line warns of, without the details after it:
    `Graphic Content`, which the video shows until it is played."""

    copy: bool = False
    """Whether its line was `Video (Copy):`, so the build downloads the video
    and the site serves it, rather than leaving it to a post that can be deleted."""

    captions: list[Cue] | None = None
    """The `Captions:` written under it, or `None` where there is no such line.

    Empty where the line is: nothing said in it is what it is there to show,
    so a video the site serves without captions is not warned about."""

    title: str = ""
    """What its `Video:` line says after the label, which names the video on the page,
    or empty where the link reads as its own URL."""

    name: str = ""
    """The linked words alone, which name its file:
    what follows the link, a full stop say, is the caption's and not the file's."""

    credit: list[Inline] = field(default_factory=list)
    """The `Credit:` line under it, as a figure has, or empty where there is none."""

    location: Location | None = field(default=None, compare=False, repr=False)
    """Its `Video:` line's paragraph."""

    label: Location | None = field(default=None, compare=False, repr=False)
    """Where its `Video:` line's label is: the word `Video`, without its modifiers."""

    modifiers: tuple[str, ...] = field(default=(), compare=False, repr=False)
    """What its `Video:` line's label is modified by, as written: `Copy` of `Video (Copy):`.

    Kept with `label`, for saying where on the line a modifier goes,
    and compared as `label` is: `copy` is what the build reads of them."""

    @property
    def uncaptioned(self) -> bool:
        """Whether its `Captions:` line said there are none, by saying nothing."""
        return self.captions == []


@dataclass(frozen=True)
class Cue:
    """One line of a video's written captions: `0:04–0:04.7 Jesus`."""

    start: int
    """In milliseconds, as is `end`."""
    end: int
    text: str


@dataclass(frozen=True)
class Captions:
    """The captions a copied video came with, as a WebVTT file beside it."""

    file: str
    automatic: bool = False
    """Whether the platform made them by recognizing the speech, rather than somebody writing them:
    usually close, and never checked by anyone."""


@dataclass(frozen=True)
class Card:
    """What the platform said about an embed, which is what the page shows until it is played.

    Recorded in `embeds.json` and read back by every later build,
    so an offline build writes the same card and a post deleted since still has one.
    """

    author: str = ""
    text: str = ""
    """The video's title, or the post's text."""

    thumbnail: str = ""
    """Where the platform serves the picture, which is downloaded rather than linked:
    linking it would have every reader's browser ask the platform for it,
    which is what click-to-load is for not doing."""

    avatar: str = ""
    """Where YouTube serves the channel's picture, downloaded for the same reason."""

    did: str = ""
    """The Bluesky account's permanent id, which its embed is addressed by
    and its handle is not."""

    mime: str = ""
    """What kind of file a Drive link is, which is the only way to know it is a video."""

    error: str = ""
    """Why there is no card: a looked-up embed that could not be described
    is not asked about again by every build."""


AUDIO_TYPES = {
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/ogg": ".ogg",
    "audio/mp4": ".m4a",
}

VIDEO_TYPES = {"video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov"}
"""What a Drive file has to be to play in a `video` element, and what it is called.

`.mov` plays in Safari and, as H.264, in Chrome; it is here because a phone
records one, and refusing it would only send somebody off to convert it."""


@dataclass(frozen=True)
class Stretch:
    """From one time to another, in seconds, or on from the first where there is no `end`."""

    start: int
    end: int | None = None


@dataclass
class SpokenComment:
    """Who gave a public comment and when, from the lines under its heading.

    What they said is the paragraphs after it, as any section's are."""

    speaker: str = ""
    """The `Speaker:` line."""

    time: Stretch | None = None
    """The `Time:` line, in seconds since midnight in New York."""

    clip: Stretch | None = None
    """The `Clip:` line, in seconds into the video."""

    embed: Embed | None = None
    """The comment being given: the `Video:` line's, or else its stretch of the meeting's."""

    topic: list[Inline] = field(default_factory=list)
    """The heading it is under."""

    location: Location | None = field(default=None, compare=False, repr=False)
    """The first of its lines."""


@dataclass(frozen=True)
class Recording:
    """A YouTube video of a board or committee meeting, as `recording.json` records it."""

    key: str
    title: str
    length: int
    """In seconds."""

    started: str
    """When its stream started, in ISO 8601, or empty for a video that was never one."""

    ended: str


@dataclass(frozen=True)
class DriveClip:
    """A public comment's part of a video, saved in Drive, as `embeds.json` records it."""

    file_id: str
    end: int
    """Where in the video it ends, in seconds. It starts where the embed's URL does."""


@dataclass
class BoardMeeting:
    """The MTA Board or committee meeting a statement's public comments were given at."""

    day: date
    photo: Image | None = None
    """The boardroom, for the social title card, and for the page where nothing else opens it."""

    video: Embed | None = None
    """The header's `Video:` line, or `None` to find the video by `day` and the comments' times."""

    recording: Recording | None = None
    failure: str = ""
    """Why the last lookup of the video failed, if it did."""


Block = Paragraph | Heading | List | Figure | Table | Chart | Embed | SpokenComment


# ---- document ------------------------------------------------------


@dataclass(frozen=True)
class HeaderLine:
    """One `Key: value` line of the `Header` section, as written, for saying where it is.

    `meta` holds what the line says, and this where: the two are kept apart
    because `meta` is read everywhere as the strings it is.
    """

    lines: tuple[tuple[Inline, ...], ...]
    """The line, then each it wraps onto: a line naming no field continues the value above."""

    key: Location | None = None
    """Where the key is, without its colon."""

    paragraph: Location | None = None
    """A standalone normal paragraph containing this field, including its newline."""

    @property
    def location(self) -> Location | None:
        """The whole of it, from the key to the end of the last line it wraps onto."""
        first = span(list(self.lines[0]))
        last = span(list(self.lines[-1]))
        if first is None or last is None:
            return None
        return first.through(last)

    def find(self, text: str, start: int = 0, end: int | None = None) -> Location | None:
        """Where `text[start:end]` is, for `text` written on one of its lines.

        `None` where it is on none of them, which a value wrapped onto two is:
        what `meta` holds of it is the two joined with a space."""
        for line in self.lines:
            at = plain_text(list(line)).find(text)
            if at >= 0:
                stop = len(text) if end is None else end
                return locate(list(line), at + start, at + stop)
        return None


@dataclass
class Footnote:
    footnote_id: str
    number: int
    references: int = field(default=1, kw_only=True)
    content: list[Block] = field(default_factory=list)
    location: Location | None = field(default=None, compare=False, repr=False)
    """The footnote's whole segment, whose `segment_id` is `footnote_id`."""


SLOT = "{}"
"""Where a warning's template takes a value.

Templates are written here rather than read from a document,
so nothing a publication says can be mistaken for one.
"""


def filled[T](template: str, values: tuple[T, ...]) -> tuple[str | T, ...]:
    """`template` split at its `{}`, with `values` in their places.

    The words and the values stay separate spans rather than becoming one
    string, because that is what lets each of them be rendered as what it is:
    a value is coloured, or quoted, or struck through, and words are words.
    Interpolating first and looking for the values again afterwards is the
    other way round, and it has to guess.

    Shared by a document's warnings and by the log's own notes, so both say a
    value the same way and neither has to be read twice.
    """
    said = template.split(SLOT)
    if len(said) != len(values) + 1:
        raise ValueError(f"{template!r} has {len(said) - 1} {SLOT} for {len(values)} values")
    parts: list[str | T] = [said[0]]
    for value, rest in zip(values, said[1:], strict=True):
        parts.append(value)
        parts.append(rest)
    return tuple(part for part in parts if part != "")


@dataclass(frozen=True)
class Shown:
    """A value a warning shows rather than says.

    A field name, a filename, a line quoted back.
    Emitters mark it the way they mark code, because it is something exact
    to go and find rather than words being spoken.
    """

    value: str


@dataclass(frozen=True)
class Cut:
    """The part of a value that will not survive.

    Struck through, which is the difference between telling somebody
    a string is too long and showing them where it stops.
    """

    value: str


SPACE = "\u00b7"
"""What a space is drawn as inside a `Highlighted` value.

A space is the one thing a warning cannot quote as itself: HTML collapses a
run of them, `typst` sets it as one, and Markdown is read by something that
does the same, so the reader is shown a line that looks correct and told it
is not. The middle dot is what an editor draws a space with.
"""


@dataclass(frozen=True)
class Highlighted:
    """A shown value with the part it is about picked out of the middle of it.

    Carried as its three pieces rather than as one string, so a terminal can
    mark the middle without having to find it again, and so a value holding
    whatever the middle happens to be is never mistaken for it.
    """

    before: str
    marked: str
    after: str

    @property
    def value(self) -> str:
        """The three pieces as the one value they read as."""
        return f"{self.before}{self.marked}{self.after}"


@dataclass(frozen=True)
class Quoted:
    """A value given a line of its own.

    Long enough that running it into the sentence would leave the reader
    unsure where the sentence ended and the document began.
    """

    spans: tuple[Span, ...]

    def __init__(self, *spans: Span) -> None:
        object.__setattr__(self, "spans", spans)


@dataclass(frozen=True)
class Listed:
    """One line for each of the things a warning is about.

    A warning naming one thing says it in the sentence.
    A warning naming seventeen lists them,
    because seventeen names run together are not a list anybody reads.
    """

    items: tuple[tuple[Span, ...], ...]

    def __init__(self, *items: tuple[Span, ...]) -> None:
        object.__setattr__(self, "items", items)


type Span = str | Shown | Cut | Highlighted
type Part = Span | Quoted | Listed


@dataclass(frozen=True)
class Notice:
    """One warning, in the pieces it is made of.

    Not a marked-up string: a warning is built here and rendered by three
    emitters, and marking it up at one end to recover it by parser at the
    other is how a filename with a backtick in it came out the far end
    having re-paired the spans around it.

    `str` writes the markup and nothing reads it:
    it is what the log prints and what a test asserts against.
    """

    check: Check
    """Which check it is from, which stays the same however it is worded."""

    parts: tuple[Part, ...]

    marks: tuple[Mark, ...] = ()
    """Where in the document the warning is about, one mark to a place.

    None for a warning about no place in it: a download that failed,
    a tool missing from this machine, the editing still open on the tab."""

    assignee: str = ""
    """The address of whoever its comments are for, if it is someone's to fix:
    mentioned in each comment and assigned it, so Docs tells them."""

    to_them: tuple[Part, ...] = ()
    """The warning as its comments say it to the assignee, where it reads otherwise to them:
    the log is about them, and the comment is to them."""

    each: tuple[Part, ...] = ()
    """The warning as a comment on one of its marks says it, where the log counts them:
    a comment on one of fifteen links is about this link, not about fifteen."""

    @override
    def __str__(self) -> str:
        return "".join(_written(part) for part in self.parts)

    @property
    def categories(self) -> frozenset[Category]:
        """What the warning can become in the document, by what its marks say.

        `REPORT` alone for one with no marks, which is only ever reported."""
        if not self.marks:
            return frozenset({Category.REPORT})
        return frozenset(mark.category for mark in self.marks)

    def key(self, mark: Mark) -> str:
        """What one of its marks is known by from one build to the next:
        the check, then what the mark is about, if it says.

        Nothing else, so rewording the warning or a number in it moving
        leaves the key as it was. Whitespace is run together,
        since the key is one line of a comment and a subject can be several.
        """
        subject = " ".join(mark.subject.split())
        return f"{self.check}: {subject}" if subject else str(self.check)

    @property
    def keys(self) -> tuple[str, ...]:
        """Each mark's key, in the order of its marks."""
        return tuple(self.key(mark) for mark in self.marks)

    def said_at(self, mark: Mark) -> str:
        """What the warning says about one of its marks, as a comment there says it.

        Its own words, written as the log writes them, or as `each` says them about one mark.
        Where the mark has a line of its own, that line stands in for the warning's list:
        a comment on one of seventeen links typed out is about that link, not the other sixteen.
        No line at all where it would only be what the mark is about,
        which the comment's key line already says, as a link's URL is.
        Said to the assignee, where it says something else to them.
        """
        if self.to_them:
            return "".join(_written(part) for part in self.to_them)
        parts = self.each or self.parts
        if not mark.text:
            return "".join(_written(part) for part in parts)
        said = ""
        for part in parts:
            if not isinstance(part, Listed):
                said += _written(part)
            elif mark.text == (Shown(mark.subject),):
                # The colon that led into the list, with no list after it.
                said = said.removesuffix(":")
            else:
                said += _written(Listed(mark.text))
        return said


KEY_LABEL = f"{PACKAGE_NAME}: "
"""What opens the line of a comment saying which warning it is,
as in `eta-publish: image-without-caption: bat-curve`.

The line is how a later run finds the comment it left for a warning:
to reword it, to resolve it once the warning is gone,
and to reopen it where somebody resolved it and the warning is still there.
"""


def key_line(key: str) -> str:
    """The line a comment ends with to say it is the one for `key`."""
    return KEY_LABEL + key


@dataclass(frozen=True)
class Replace:
    """`text` in place of what is at `location`.

    An insertion where `location` is a point, and a deletion where `text` is empty."""

    location: Location
    text: str
    links: tuple[tuple[int, int, str], ...] = ()
    """Spans of `text`, in UTF-16 units, each linked to its URL once it is in.
    The rest of it Docs styles as the text before it."""

    underlines: tuple[tuple[int, int], ...] = ()
    """Spans of `text`, in UTF-16 units, to underline once it is inserted.

    With any of these or `links`, nothing else in `text` is underlined but the links."""

    @property
    def sets_underlines(self) -> bool:
        """Whether this says what is underlined, rather than leaving it to the text beside it."""
        return bool(self.links or self.underlines)


def replacement_from_lines(
    where: Location, lines: Iterable[list[Inline]], *, link_file_chips: bool = False
) -> Replace | None:
    """Write standalone lines with their links, if they can be copied faithfully.

    Only a label's name is underlined, up to its colon, however the line was written."""
    parts: list[str] = []
    links: list[tuple[int, int, str]] = []
    underlines: list[tuple[int, int]] = []
    offset = 0
    for line in lines:
        previous: Location | None = None
        in_name = True
        for node in line:
            if not isinstance(node, Text) or node.location is None:
                return None
            if previous is not None and (
                previous.end != node.location.start
                or previous.tab_id != node.location.tab_id
                or previous.segment_id != node.location.segment_id
            ):
                return None
            if (
                node.bold
                or node.italic
                or node.strike
                or node.color is not None
                or node.sup
                or node.sub
            ):
                return None
            end = offset + utf16_length(node.text)
            href = node.written_href or node.href
            source_width = end - offset
            if node.smart_chip:
                if not link_file_chips or href is None or not node.text.strip():
                    return None
                url = urlsplit(href)
                prefix = "/file/d/"
                if url.hostname != "drive.google.com" or not url.path.startswith(prefix):
                    return None
                if not url.path.removeprefix(prefix).partition("/")[0]:
                    return None
                source_width = 1
            if node.location.end - node.location.start != source_width or node.when is not None:
                return None
            if href is not None:
                links.append((offset, end, href))
            name, colon, _ = node.text.partition(":")
            if node.underline and in_name and name:
                underlines.append((offset, offset + utf16_length(name)))
            in_name = in_name and not colon
            parts.append(node.text)
            offset = end
            previous = node.location
        parts.append("\n")
        offset += 1
    return Replace(where, "".join(parts), links=tuple(links), underlines=tuple(underlines))


@dataclass(frozen=True)
class Underline:
    """The text at `location` underlined, or not."""

    location: Location
    underline: bool


@dataclass(frozen=True)
class Link:
    """The text at `location` linked to `url`, or linked nowhere where `url` is empty.

    Empty because that is how a suggestion to take a link off reads back:
    a `linkSuggested` style with no link."""

    location: Location
    url: str


@dataclass(frozen=True)
class HeadingLink:
    """The text at `location` linked to the heading Docs calls `heading_id`, and not in italics."""

    location: Location
    heading_id: str


@dataclass(frozen=True)
class ParagraphStyle:
    """The paragraph at `location` set in the named style Docs calls `style`: `NORMAL_TEXT`."""

    location: Location
    style: str


type Edit = Replace | Underline | Link | HeadingLink | ParagraphStyle
"""One change to the document, as a fix is made of."""


class Category(Enum):
    """What a warning's mark can become in the document. Never stored: a mark says."""

    SUGGESTION = "suggestion"
    """A suggested edit: the code knows what the document should say instead."""

    COMMENT = "comment"
    """A comment on the place: what to write there is a person's to decide."""

    REPORT = "report"
    """Only reported, by a warning about no place in the document."""


@dataclass(frozen=True)
class Mark:
    """One place a warning is about, and what to change there if the code knows."""

    location: Location

    fix: tuple[Edit, ...] = ()
    """The edits that fix it, or none where only a person can."""

    text: tuple[Span, ...] = ()
    """What to say about this place, for a warning listing many:
    the line its list gives this one. Empty where the warning's own words are it."""

    subject: str = ""
    """What the place is, by whatever names it the same from one build to the next:
    the field, the image's file, the link's URL, the text the fix is for.

    The second half of its key, after the check.
    Empty where the check alone says what it is about, as for the one headline."""

    @property
    def category(self) -> Category:
        return Category.SUGGESTION if self.fix else Category.COMMENT


def _written(part: Part) -> str:
    """One part as the log writes it, which is how this project writes prose."""
    match part:
        case Shown(value):
            return f"`{value}`"
        case Cut(value):
            return f"~~{value}~~"
        case Highlighted():
            return f"`{part.value}`"
        case Quoted(spans):
            return "\n> " + "".join(_written(span) for span in spans)
        case Listed(items):
            return "".join("\n- " + "".join(_written(span) for span in item) for item in items)
        case _:
            return part


@dataclass(frozen=True)
class Due:
    """The last step of a publication's schedule that the header gives a due date for."""

    step: str
    """The step as its field names it, e.g. `Final` for `Final Due Date:`."""
    when: date | datetime
    """When it is due, as `Text.when` says it: a day, a time in a time zone, or a time in none."""

    @property
    def at(self) -> datetime | None:
        """The instant it is due, where the header names one: a time in a time zone."""
        when = self.when
        return when if isinstance(when, datetime) and when.tzinfo is not None else None

    @property
    def instant(self) -> datetime:
        """When it is due as an instant in UTC, so that any two compare.

        A time in a time zone is one already.
        The others are read as Docs keeps them:
        a time in no zone as that time in UTC,
        and a day as noon UTC on it,
        the one instant that is that day from UTC-11 to UTC+11,
        so a day falls among the times due on it wherever its writer is.
        """
        when = self.when
        if not isinstance(when, datetime):
            return datetime.combine(when, time(12), UTC)
        return when.astimezone(UTC) if when.tzinfo is not None else when.replace(tzinfo=UTC)


DUE_STEPS = ("Publish", "Final", "Press", "Draft")
"""The schedule's steps, last first, each due by its `<step> Due Date:` field."""


class SourceFinding(TypedDict):
    """What a download found wrong with the source of a picture, which is warned about."""

    url: str
    """The source it was found of, since the document may link another by the next build."""

    published: str
    """Which copy was published, as an `images.Origin` value."""

    failure: str
    """Why the source is not what was published, if it could not be."""

    stale: bool
    """Whether the document's copy is not the picture its source is."""

    smaller: bool
    """Whether the source is the same picture as the document's copy, only smaller."""


@dataclass
class Document:
    title: str = ""
    """The headline as plain text, for what holds only text:
    the page's `<title>`, the PDF's metadata, the preview index."""

    headline: list[Inline] = field(default_factory=list)
    """The headline as written, with its underlines and the rest of its formatting,
    for where it is set as the headline. Empty when the headline is not from a
    `Title` paragraph, where `title` is all there is."""

    overline: tuple[str, str] | None = None
    """What is set small above the headline, at the left and at the right,
    where the headline leaves out what the publication is one of:
    `MTA Board Meeting Public Comment` and `December 2026`.
    `title` has it too, for where the title is read on its own."""

    subtitle: list[Inline] = field(default_factory=list)
    """The `Subtitle`-styled paragraph under the headline, set under it as the standfirst.

    Not the header's `SEO Description:`, which is what a search result previews
    and which nobody reading the document sees under its headline."""

    subtitle_ends_title: bool = False
    """Whether the headline ends in a colon and the subtitle is the rest of it,
    as `Digging Out of a Very Deep Hole:` over `Saving Billions on 125th Street`.
    `title` is then the two together, since that is the publication's name."""

    doc_id: str = ""
    """The Google Doc's id."""

    file_title: str = ""
    """What the document is called in Drive, which is not what it is called here.

    The headline is the publication's title; this is the working name it is filed under,
    and the only thing `publications.toml` can be checked against."""

    open_suggestions: int = 0
    """Suggestions still open on the tab this was read from.

    Recorded by the fetch, because the response a build reads has them resolved away.
    Zero for a response saved before the fetch counted them, which cannot be helped:
    the count is not in the file to be read."""

    suggestions_accepted: bool = False
    """Whether this was read with its open suggestions accepted, as a preview of them."""

    open_comments: int = 0
    """Comment threads still open on this tab.

    Zero where the fetch could not read them, which is not the same as none:
    the count is carried over from the last build that could."""

    tab_id: str = ""
    """The id of the tab this was read from, as every `Location` in it names it,
    or empty for a document with no tabs."""

    tab_title: str = ""
    """What the tab this was read from is called.

    A `?tab=` id is opaque, so it is not something a person can check by reading it.
    This is the same choice written in words."""
    meta: dict[str, str] = field(default_factory=dict)
    """The doc's leading `Header` section, lowercased keys.
    Unrecognized keys are kept rather than dropped."""

    has_header: bool = False
    """Whether the document had a `Header` section for `meta` to be read from.

    Not the same as an empty `meta`, which is also what a `Header` section
    holding no `Key: value` lines leaves behind.
    The two are different mistakes and want different things said about them:
    a missing section is usually one whose heading is styled as body text,
    where an empty one is a section nobody filled in."""

    header: Location | None = None
    """Where the `Header` section's heading is, where it has one."""

    header_lines: dict[str, HeaderLine] = field(default_factory=dict)
    """Where each of `meta`'s lines is, by the same keys:
    the line a key's value was read from, which is the later of two with one key."""

    board: BoardMeeting | None = None
    """The board meeting this is the public comments of, if its `URL:` line says it is one's."""

    blocks: list[Block] = field(default_factory=list)
    footnotes: list[Footnote] = field(default_factory=list)
    warnings: list[Notice] = field(default_factory=list)

    card: Image | None = None
    """A wide image with the title set into it,
    placed above the headline for whatever links to the publication to show as a thumbnail.

    Not part of the publication, so not in `blocks`: it publishes as `og:image` and nowhere else."""

    image_files: dict[str, str] = field(default_factory=dict)
    """Docs object id to the filename actually written, extension included.

    Only fetching can know it:
    a Docs `inlineObject` says nothing about what kind of file it is,
    and a vector named alongside a raster is written under a different name entirely.
    `images.download` fills this in as it writes each file,
    and a build that skips the download reads it back from `images.json`,
    which every build that downloaded left behind and which such a build requires.

    An image missing from here is one nothing has ever written,
    and `image_href` refuses to name it rather than guessing at a stem.
    """

    image_shapes: dict[str, tuple[int, int]] = field(default_factory=dict)
    """Docs object id to the pixel size of the file actually written.

    From the same record as `image_files`, and for the same reason:
    Docs says how large an image is placed, not how large it is,
    and the crop applied here changes the shape of the file without the document knowing.
    An SVG has no pixel size to read, so it is one this is empty for.
    """

    image_flatness: dict[str, float] = field(default_factory=dict)
    """Docs object id to the share of the written file's pixels in its 16 most common colors.

    Near 1 for a chart, a few flat colors on a plain background,
    and well under for a photograph, whose every pixel is a slightly different color:
    `check_charts` warns about a chart pasted with no `SVG:` line by it.
    From the same record as `image_shapes`, and empty for an SVG, which has no pixels.
    """

    unpublished: dict[str, str] = field(default_factory=dict)
    """Docs object id to why its SVG could not be had, for a figure published without one.

    Never the raster instead: it is in the doc only because Docs cannot place an SVG.
    Recorded in `images.json`, for a build that does not download.
    """

    image_alts: dict[str, str] = field(default_factory=dict)
    """Docs object id to the description its SVG gives itself.

    A chart linked on an `SVG:` line is the picture that publishes,
    and its own `<title>` and `<desc>` say what it shows.
    Recorded in `images.json` with the filename, for a build without the file.
    """

    image_animated: set[str] = field(default_factory=set)
    """The Docs object ids of the SVGs that move, by SMIL or by CSS.

    Their lightbox offers a GIF and an MP4 of them, where a still SVG's offers a PNG.
    Recorded in `images.json` as `"animated": true`, for a build without the file.
    """

    image_sources: dict[str, str] = field(default_factory=dict)
    """Docs object id to the SHA-256 of the source file its picture was published from,
    as downloaded, for one published from its source or an archived copy of it.

    Recorded in `images.json`, so a build from what is committed can tell
    that the file behind a link has changed."""

    image_findings: dict[str, SourceFinding] = field(default_factory=dict)
    """Docs object id to what the last download found wrong with its picture's source.

    Recorded in `images.json`, so a build that downloads nothing warns of the same."""

    archives: dict[str, Archived] = field(default_factory=dict)
    """Source URL to the snapshot of it, keyed by the original and never by the
    snapshot.

    Filled in from `archive.json`, which is committed, and added to by a build
    that submits the sources not yet in it. A document whose own href already
    points at a snapshot seeds this at parse time, so a link written by hand as
    an archive is one already archived rather than one to archive again.
    """

    cards: dict[str, Card] = field(default_factory=dict)
    """Embed URL to what its platform said about it, from `embeds.json`."""

    staff: tuple[str, ...] = ()
    """The names ETA's staff page lists, from `staff.json`:
    a contributor among them is linked to their entry there."""

    media_files: dict[str, str] = field(default_factory=dict)
    """Embed URL to the file written for it: a thumbnail under `IMAGE_DIR`,
    or the video itself under `VIDEO_DIR` for one in Drive or one copied.

    Recorded in `embeds.json` for the same reason as `image_files`:
    the extension is learned by fetching."""

    media_hashes: dict[str, str] = field(default_factory=dict)
    """Embed URL to the SHA-256 of its file in `media_files`, as last downloaded.

    Recorded in `embeds.json`, as `images.json` records each picture's:
    the files are not committed, so this is what says one has changed."""

    media_frames: set[str] = field(default_factory=set)
    """The URLs of the embeds whose file in `media_files` is a frame of who is speaking,
    and not the platform's own picture. Recorded in `embeds.json`."""

    missing_avatars: set[str] = field(default_factory=set)
    """The channel pictures this build could not download, which the page goes without."""

    media_clips: dict[str, DriveClip] = field(default_factory=dict)
    """Embed URL to its clip in Drive, for each public comment that has one: see `clips.py`."""

    media_captions: dict[str, Captions] = field(default_factory=dict)
    """Embed URL to the captions its copied video came with, under `VIDEO_DIR`.

    Recorded in `embeds.json`, so an offline build writes the same `<track>`."""

    def header_line(self, key: str) -> Location | None:
        """Where the `Header` section's `key:` line is, where it has one."""
        written = self.header_lines.get(key)
        return None if written is None else written.location

    @property
    def embeds(self) -> list[Embed]:
        """Every embed in the document, in order, deduplicated by URL."""
        seen: dict[str, Embed] = {}
        for block in self._every_block():
            if isinstance(block, Embed):
                seen.setdefault(block.url, block)
        return list(seen.values())

    @property
    def hero(self) -> Figure | Embed | None:
        """The figure or video a publication opens with, if it opens with one.

        The document puts it under the headline,
        so it belongs there rather than after a table of contents it should be introducing.

        Recognized by position: nothing else in these publications leads with a figure,
        and when one does and does not mean it,
        that is when a `Hero:` line earns its place beside `Source:` and `Credit:`.

        A video is one when it plays here: a YouTube video, or a video in Drive.
        A post, a recording, and a link that is only a link are not.
        """
        first = self.blocks[0] if self.blocks else None
        if isinstance(first, Figure):
            return first
        if (
            isinstance(first, Embed)
            and first.platform in (Platform.YOUTUBE, Platform.DRIVE)
            and self.playable(first) is not None
            and not first.audio
        ):
            return first
        return None

    @property
    def body(self) -> list[Block]:
        """Everything after the hero, which is the publication proper."""
        return self.blocks[1:] if self.hero is not None else self.blocks

    @property
    def contributors(self) -> list[str]:
        """The people credited on the published page, by surname.

        Read from `Public Contributors:` and nothing else:
        the document carries a separate `Private Contributors:` field
        so that some names do not publish.

        Where Docs cannot resolve a person chip to a display name it renders
        as the address, and the field is written `Alon Levy (alon@example.org)`
        with the name typed and the chip beside it.
        A byline is names, so the address is dropped.

        Sorted, because `etany.org` credits contributors alphabetically
        and the field they are typed into is in whoever-was-added-when order.

        A board meeting's are whoever spoke, in the order they did.
        """
        if self.board is not None:
            return list(dict.fromkeys(c.speaker for c in self.comments if c.speaker))
        names = self.meta.get("Public Contributors", "")
        listed = [_named(name) for name in names.split(",")]
        return sorted((name for name in listed if name), key=_by_surname)

    @property
    def credits(self) -> list[str]:
        """The contributors the publication lists at its end, and the site index with it.

        None for a board meeting's comments, each under the name of who gave it,
        whom the index lists as its project managers."""
        return [] if self.board is not None else self.contributors

    @property
    def project_managers(self) -> list[str]:
        """The people named in `Project Manager:`, in the order it lists them.

        Read as `contributors` reads its field,
        so an address Docs writes beside a name is dropped here too.

        A board meeting's are whoever spoke, in the order they did.
        """
        if self.board is not None:
            return self.contributors
        listed = [_named(name) for name in self.meta.get("Project Manager", "").split(",")]
        return [name for name in listed if name]

    @property
    def dateline(self) -> str:
        """The publication date, written out, e.g. `August 19, 2026`.

        The field is a date chip,
        so the document holds whatever short form Docs renders, `Aug 19, 2026`,
        where `etany.org` writes the month out.

        Anything that does not parse as a date is published exactly as written:
        guessing would be worse than showing what the header says.

        A board meeting with no such date yet is dated by the meeting.
        """
        if self.board is not None and not self.meta.get("Publish Due Date", ""):
            return _long_date(self.board.day.isoformat())
        return _long_date(self.meta.get("Publish Due Date", ""))

    @property
    def published(self) -> date | None:
        """The publication date, or `None` where the header gives none that parses."""
        return _date(self.meta.get("Publish Due Date", ""))

    @property
    def due(self) -> Due | None:
        """The last step the header gives a due date for, or `None` where it gives none.

        The last one is what the whole schedule is working toward,
        so it is the one date that says where a draft is headed.
        A field that is not a date, e.g. `???`, gives none,
        so a step before it that has one says where the draft is headed instead.
        """
        for step in DUE_STEPS:
            when = self._header_date(f"{step} Due Date")
            if when is not None:
                return Due(step=step, when=when)
        return None

    def _header_date(self, key: str) -> date | datetime | None:
        """When the `key` field says: its date chip's, which can have a time,
        or where it has none, its text as a date, or `None` where that is not one."""
        written = self.header_lines.get(key)
        lines = written.lines if written is not None else ()
        chips = [i.when for line in lines for i in line if isinstance(i, Text) and i.when]
        return chips[0] if chips else _date(self.meta.get(key, "").strip())

    @property
    def phase(self) -> str:
        """Where the publication is in its own process, when that is worth saying.

        `published` is the state every reader of a live publication is looking at,
        so it is the one phase that goes unmentioned.
        Anything else is a draft of some kind reaching someone,
        and that is exactly what they need to be told.
        """
        phase = self.meta.get("Phase", "").strip()
        return "" if phase.casefold() == "published" else phase

    @property
    def slug(self) -> str:
        """The published path, e.g. `/reports/digging-out-deep-hole-sas-west`."""
        return self.meta.get("URL", "")

    def headings(self, level: int | None = None) -> list[Heading]:
        """Every heading in order, or only those at one level.

        The title is not among them: it is `Document.title`, not a block,
        so a table of contents over these never lists the publication itself.
        """
        return [
            b for b in self.blocks if isinstance(b, Heading) and (level is None or b.level == level)
        ]

    @property
    def images(self) -> list[Image]:
        """Every image in the document, in order, including inside footnotes.

        Deduplicated by `object_id`: the same image used twice is one file.

        The share card is among them even though it is not in `blocks`:
        `og:image` is a URL like any other and needs the file to be there.
        So are the pictures drawn on a chart's bars, for the same reason.
        """
        seen: dict[str, Image] = {}
        if self.card is not None:
            seen[self.card.object_id] = self.card
        if self.board is not None and self.board.photo is not None:
            seen[self.board.photo.object_id] = self.board.photo
        for block in self._every_block():
            for image in _images_in(block):
                seen.setdefault(image.object_id, image)
        return list(seen.values())

    @property
    def sources(self) -> list[str]:
        """Every external link the publication cites, in the order it cites them.

        Deduplicated by URL, first use first, the way `images` deduplicates by
        object id: one page cited six times is one source, and renumbering it
        because a later section cites it again would renumber everything after.

        Document order and nothing else decides the numbering. Reading it off
        the archive record instead would make the numbers a property of which
        captures happened to have succeeded, and an offline build against a
        partial record would renumber the whole publication.
        """
        seen: dict[str, None] = {}
        for block in self._every_block():
            for href in _links_in(block):
                if is_source(href):
                    seen.setdefault(href, None)
        return list(seen)

    def archived(self, source: str) -> Archived | None:
        """Where `source` is archived, with its own fragment put back.

        The record is keyed by the document, so a capture is shared by every
        page of it the publication cites. The fragment goes back on the way out,
        which is what makes the archived copy of a claim about page 28 open on
        page 28 rather than on the cover.

        A `#page=` citation is served raw, because the ordinary Wayback URL for
        a PDF is not the PDF. It is an HTML page carrying the capture toolbar
        with the file inside it, so the browser applies `#page=50` to that
        wrapper, which has no page 50, and the reader gets the cover. Asked for
        with `id_`, the same capture comes back as the PDF itself and the
        viewer opens where the citation meant. Measured in a browser, on the
        `R211 Tech Spec.pdf` capture the publication already cites: `50 / 819`.

        Only for those. An HTML capture is the archived document itself, so an
        anchor in it already resolves, and the ordinary URL is the one that
        keeps the toolbar and serves the page's images and stylesheets from the
        archive rather than from a live site that may no longer have them.
        """
        base, hash_, fragment = source.partition("#")
        found = self.archives.get(base)
        if found is not None and found.version and hash_:
            found = replace(found, version=f"{found.version}{hash_}{fragment}")
        if found is None or not found.snapshot or not hash_:
            return found
        snapshot = found.snapshot
        capture = snapshot_of(snapshot)
        if fragment.startswith(PDF_PAGE) and capture is not None:
            snapshot = wayback_url(*capture, modifier=UNREWRITTEN)
        return replace(found, snapshot=f"{snapshot}{hash_}{fragment}")

    @property
    def source_uses(self) -> dict[str, int]:
        """How many times each source is cited, which is how many backlinks it has."""
        uses: dict[str, int] = {}
        for block in self._every_block():
            for href in _links_in(block):
                if is_source(href):
                    uses[href] = uses.get(href, 0) + 1
        return uses

    @property
    def figures(self) -> list[Figure]:
        """Every figure in the document, in order, footnotes included.

        Unlike `images`, not the share card:
        it is a picture of the title rather than a figure of the publication.
        """
        return [b for b in self._every_block() if isinstance(b, Figure)]

    @property
    def comments(self) -> list[SpokenComment]:
        """Every public comment given at `board`, in order."""
        return [b for b in self.blocks if isinstance(b, SpokenComment)]

    @property
    def charts(self) -> list[Chart]:
        """Every table drawn as a chart, in order, footnotes included.

        Their figures are in `figures` too, but are drawn rather than downloaded,
        and named by what they draw.
        """
        return [b for b in self._every_block() if isinstance(b, Chart)]

    def text_runs(self) -> Iterator[tuple[list[Inline], Where]]:
        """Every run of inline content in the publication, captions and footnotes included.

        What somebody typed, wherever they typed it,
        for the checks that ask whether a line belongs where it sits.

        A footnote is all one context whatever it holds:
        these carry citations, which are written to their own rules
        and are nobody's idea of a `Key: value` line.
        """
        for block in _walk(self.blocks):
            yield from inlines_in(block)
        for footnote in self.footnotes:
            for block in _walk(footnote.content):
                for run, _ in inlines_in(block):
                    yield run, Where.FOOTNOTE

    def _every_block(self) -> Iterator[Block]:
        """Every block of the publication, then every block of its footnotes.

        The body first, because that is the order the document is read in.
        Descends into lists and table cells,
        so nothing is missed for sitting inside something else.
        """
        yield from _walk(self.blocks)
        for footnote in self.footnotes:
            yield from _walk(footnote.content)

    def image_href(self, image: Image) -> str:
        """The filename as emitted, which is the name of the file that was written.

        There is no answer for an image nothing wrote.
        The stem is not one: an extension is learned by fetching,
        so `images/img-d4734d4b` is a path no browser serves as an image
        and `typst` will not open at all,
        and a page that links one is a page with a hole in it
        that nothing downstream reports as this.
        """
        written = self.image_files.get(image.object_id)
        if written is None:
            raise ValueError(
                f"image {image.object_id} was never written, so nothing says what it "
                f"is called; an extension is learned by fetching, and `{image.filename}` "
                f"without one is not a picture anything can serve"
            )
        return written

    def playable(self, embed: Embed) -> Card | None:
        """What to show for `embed`, or `None` where it can only be the link it was.

        A card that records a failure is none, and so is a Drive file that is
        not a video, or one whose file was never written: a `video` element
        with nothing to play is worse than the link.
        """
        card = self.cards.get(embed.url)
        if card is None or card.error:
            return None
        if embed.audio:
            return card if self.served_audio(embed) is not None else None
        if embed.platform is Platform.DRIVE and (
            card.mime not in VIDEO_TYPES or embed.url not in self.media_files
        ):
            return None
        return card

    def served_audio(self, embed: Embed) -> str | None:
        """The local recording, excluding stale files of another media type."""
        file = self.media_files.get(embed.url)
        if not embed.audio or file is None or Path(file).suffix not in AUDIO_TYPES.values():
            return None
        return file

    def served_video(self, embed: Embed) -> str | None:
        """The video file the site serves for `embed`, if it serves one.

        Checked by extension as well, since a copy that failed to download
        leaves the thumbnail an earlier build recorded for the same URL.
        """
        if embed.audio or (embed.platform is not Platform.DRIVE and not embed.copy):
            return None
        file = self.media_files.get(embed.url)
        if file is None or Path(file).suffix not in VIDEO_TYPES.values():
            return None
        return file

    def image_aspect(self, image: Image) -> float | None:
        """The written file's width over its height, if that was recorded."""
        size = self.image_shapes.get(image.object_id)
        if size is None or not size[1]:
            return None
        return size[0] / size[1]

    def warn(
        self,
        check: Check,
        template: str,
        *values: Part,
        marks: Iterable[Mark | Location | None] = (),
        about: str = "",
        assignee: str = "",
        to_them: tuple[str, tuple[Part, ...]] | None = None,
        each: tuple[str, tuple[Part, ...]] | None = None,
    ) -> None:
        """Warn of `check`, with `{}` in `template` wherever a value goes.

        The template is written here and the values come from the document,
        which is why they are handed over separately rather than formatted in:
        a value is never read as markup, whatever it happens to contain.

        `marks` are the places in the document it is about. A bare `Location`
        is a mark with no fix, and `None` is a place the response did not say
        where it is, which is left out.

        `about` is the subject of each mark that does not give its own:
        what the warning is about, where it is about one thing.

        `assignee` is the address of whoever its comments are for, as `Notice` says,
        and `to_them` the template and values of what those comments say to them.
        `each` is the template and values of what a comment on one mark says,
        for a warning that counts its marks: its list stands for that mark's line.
        """
        placed = tuple(
            Mark(mark, subject=about)
            if isinstance(mark, Location)
            else mark
            if mark.subject
            else replace(mark, subject=about)
            for mark in marks
            if mark is not None
        )
        said = () if to_them is None else filled(*to_them)
        one = () if each is None else filled(*each)
        self.warnings.append(Notice(check, filled(template, values), placed, assignee, said, one))


# What a Docs date chip can render, most likely first.
# A chip is a real date, so this is a short list of ways to write one
# rather than an attempt at parsing dates in general.
DATE_FORMATS = ("%b %d, %Y", "%B %d, %Y", "%Y-%m-%d", "%m/%d/%Y", "%Y%m%d")


def _long_date(text: str, month: str = "%B") -> str:
    """`Aug 19, 2026` written out, or `text` unchanged if it is not a date.

    `month` is how the month is written: in full by default, `%b` for its three letters.
    """
    parsed = _date(text)
    return f"{parsed:{month}} {parsed.day}, {parsed.year}" if parsed else text


def _date(text: str) -> date | None:
    """`text` as a date in any of `DATE_FORMATS`, or `None` if it is not one."""
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def addressed(entry: str) -> tuple[str, str] | None:
    """One listed contributor split around the address written beside their name.

    The name, and whatever was written after the closing bracket,
    which is a second contributor whose comma is missing.
    `None` where the entry carries no address, which is the ordinary case:
    a resolved person chip is a name and nothing else.

    Docs writes an address beside a name when it cannot resolve a person chip
    to a display name: the chip renders as the address,
    so the name is typed and the chip put beside it.
    The name is the half worth publishing, and `etany.org` credits names.

    Not an address by any standard, deliberately:
    a bracketed run with no spaces and something either side of an `@`.
    What is being recognized is the Docs spelling, not an email,
    and a stricter reading would drop a name
    over an address this has no business having an opinion about.
    """
    name, bracket, rest = entry.partition("(")
    while bracket:
        address, closed, after = rest.partition(")")
        if closed and is_address(address.strip()):
            return name.strip(), after.strip()
        # Brackets holding something else, `(chair)` and the like,
        # are part of the name: kept, and scanned past
        # rather than stopping the search for an address behind them.
        name += f"{bracket}{address}{closed}"
        more, bracket, rest = after.partition("(")
        name += more
    return None


def is_address(address: str) -> bool:
    """Whether a run is the address Docs writes for an unresolved chip, bracketed or not."""
    local, at, domain = address.partition("@")
    return bool(at and local and domain) and not any(c.isspace() for c in address)


def _named(entry: str) -> str:
    """One listed contributor, as a byline writes them.

    Every address goes, not just the first.
    An entry holding two of them is two contributors
    whose separating comma was missed, and the byline is wrong either way;
    leaving the second address in would publish it,
    which is the one outcome worth ruling out.
    """
    names = []
    rest = entry
    while (found := addressed(rest)) is not None:
        name, rest = found
        names.append(name)
    names.append(rest.strip())
    return " ".join(name for name in names if name)


def _by_surname(name: str) -> tuple[str, str]:
    """Sort key for a person's name: last word first, then the whole name.

    The last word is the surname for every name these publications have carried,
    and a display name is all the document gives us.
    It guesses wrong for a surname written in more than one word,
    `van der Berg` sorting under `Berg`, which is wrong quietly and in one place.
    Casefolded so `de Vries` and `De Vries` land together.
    """
    return (name.split()[-1].casefold(), name.casefold())


# ---- traversal -----------------------------------------------------


def _walk(blocks: list[Block]) -> Iterator[Block]:
    """Yield every block, descending into lists and table cells."""
    for block in blocks:
        yield block
        if isinstance(block, Chart):
            # Its figure and its table, whose cells are as much the document as any table's.
            yield from _walk([block.figure, block.table])
        if isinstance(block, SpokenComment) and block.embed is not None:
            yield block.embed
        if isinstance(block, Table):
            for row in block.rows:
                for cell in row:
                    yield from _walk(cell)


WAYBACK_HOST = "web.archive.org"
WAYBACK_PATH = "/web/"
"""Where a Wayback URL keeps its captures, before the timestamp and the page."""

MODIFIER = ascii_letters + "_"
"""What may follow the timestamp: `id_` for the unrewritten original,
`im_` for an image.

Says how Wayback serves the capture rather than which capture it is,
so it is read off and dropped.
"""

STAMP_DIGITS = range(4, 15)
"""How long a capture timestamp runs: a bare year through to the second."""


def snapshot_of(href: str) -> tuple[str, str] | None:
    """A Wayback URL read as the timestamp it was taken at and the page it is of.

    The page is taken as written rather than reassembled from its parts.
    It is not escaped where it sits inside the wrapper,
    so `urlsplit` reads its query as the wrapper's own
    and rebuilding from the pieces would drop it.
    """
    origin, found, rest = href.partition(WAYBACK_PATH)
    if not found:
        return None
    wrapper = urlsplit(origin)
    if wrapper.scheme not in ("http", "https") or wrapper.hostname != WAYBACK_HOST:
        return None
    capture, slash, url = rest.partition("/")
    stamp = capture.rstrip(MODIFIER)
    if not slash or not stamp.isdigit() or len(stamp) not in STAMP_DIGITS:
        return None
    if urlsplit(url).scheme not in ("http", "https"):
        return None
    return stamp, url


def wayback_url(timestamp: str, url: str, modifier: str = "") -> str:
    """The Wayback address of one capture of `url`.

    The one place that knows the shape, so the address this builds
    and the address `snapshot_of` reads cannot drift apart.
    """
    return f"https://{WAYBACK_HOST}{WAYBACK_PATH}{timestamp}{modifier}/{url}"


def unwrap_snapshot(href: str) -> tuple[str, Archived | None]:
    """A link split into the page it is of and the capture it is, if it is one.

    A publication that cites `web.archive.org/web/.../nypost.com/...` has already
    done by hand what this does: the source is the Post article, and the
    snapshot is the capture already named. Left wrapped it would be a source of
    its own, keyed in the record under a URL that is itself the answer, and the
    same article cited bare elsewhere would be a second source saying the same
    thing.
    """
    found = snapshot_of(href)
    if found is None:
        return href, None
    stamp, url = found
    # Rebuilt rather than kept as written, so that a capture cited with a
    # modifier and the same capture cited without one are one snapshot.
    # Of the document rather than of the page of it named here, because that is
    # what a capture is, and `Document.archived` puts the fragment back.
    return url, Archived(snapshot=wayback_url(stamp, document_url(url)), timestamp=stamp)


ARCHIVE_TODAY_HOSTS = frozenset(
    {
        "archive.today",
        "archive.is",
        "archive.ph",
        "archive.li",
        "archive.vn",
        "archive.md",
        "archive.fo",
    }
)
"""The names archive.today goes by, all one archive.

Its captures are not the Wayback Machine's, and it can't be asked about them:
it times out on every connection from here and refuses automated clients,
so a short link like `archive.is/TVQXL` can't be turned back into the page it captured.
Nor does it say when a short link's capture was taken,
which every source archived on the Wayback Machine publishes beside it.
"""


def is_archive_today(href: str) -> bool:
    """Whether `href` is a link to an archive.today capture, by any of its names."""
    host = urlsplit(href).hostname or ""
    return host.removeprefix("www.") in ARCHIVE_TODAY_HOSTS


def archive_today_original(href: str) -> str | None:
    """The page an archive.today link is a capture of, where the link spells it out.

    The long form does: `archive.ph/20230101120000/https://example.com/page`,
    `archive.ph/newest/https://...`, and the like, with the page after whatever comes first.
    A short link, `archive.is/TVQXL`, names only the capture, so it's `None`.

    Taken as written, as `snapshot_of` takes a Wayback URL's page,
    since it isn't escaped where it sits inside the link.
    """
    if not is_archive_today(href):
        return None
    after_host = href.partition("//")[2].partition("/")[2]
    for scheme in ("https://", "http://"):
        at = after_host.find(scheme)
        if at >= 0:
            return after_host[at:]
    return None


PDF_PAGE = "page="
"""The fragment a link to a page of a PDF carries.

An instruction to the PDF viewer rather than an anchor in a document, which is
why it is the one fragment the ordinary Wayback URL swallows.
"""


def cited_page(source: str) -> str | None:
    """The page a `#page=` citation names, as written, or `None` if it names none.

    As written rather than as a number, so that a check can say what is wrong
    with `#page=` or `#page=iv` rather than reading either as no citation at all.
    A viewer reads the fragment as `&`-separated, so `#page=5&zoom=80` is page 5.
    """
    fragment = source.partition("#")[2]
    for part in fragment.split("&"):
        if part.startswith(PDF_PAGE):
            return part.removeprefix(PDF_PAGE)
    return None


UNREWRITTEN = "id_"
"""The modifier asking Wayback for the capture as it was, rather than rewritten
and wrapped in the archive's own page."""


def document_url(url: str) -> str:
    """A link's address without its fragment, which is the thing that is archived.

    A fragment never reaches a server. `#page=28` is an instruction to the PDF
    viewer once the file has arrived, and `#:~:text=` is one to the browser, so
    fifteen citations of fifteen pages of one MTA PDF are fifteen citations of
    one document and one capture of it. Asking for fifteen would spend fifteen
    of the day's captures on the same file and get fifteen snapshots of it,
    taken at fifteen moments.
    """
    return url.partition("#")[0]


def is_source(href: str | None) -> bool:
    """Whether a link is a citation of something outside the publication.

    An anchor is a place in this page and `mailto:` is a person, not a source.
    """
    if not bool(href):
        return False
    return href.startswith(("http://", "https://"))


class Where(Enum):
    """Where in the document a run of text sits.

    What is a stray line in one place is the ordinary spelling in another:
    a `Credit:` under a picture is a credit,
    and the same line in a body paragraph is a line somebody lost.
    """

    BODY = "body"
    HEADING = "heading"
    FOOTNOTE = "footnote"
    SOURCE = "source"
    CAPTION = "caption"
    CREDIT = "credit"


def inlines_in(block: Block) -> list[tuple[list[Inline], Where]]:
    """Every run of inline content the block carries, in reading order, and where it sits.

    A figure's `Source:` line is included, unlike `_links_in`:
    what reads these is asking what the document says, not what it publishes,
    and an editorial note is still something somebody typed.
    A table contributes its title; `_walk` reaches its cells.
    """
    match block:
        case Figure():
            return [
                (content, where)
                for content, where in (
                    (block.source, Where.SOURCE),
                    (block.caption, Where.CAPTION),
                    (block.credit, Where.CREDIT),
                )
                if content
            ]
        case Heading():
            return [(block.content, Where.HEADING)]
        case Paragraph():
            return [(block.content, Where.BODY)]
        case List():
            return [(item.content, Where.BODY) for item in _items(block.items)]
        case Table():
            return [(block.title, Where.CAPTION)] if block.title else []
    return []


def _links_in(block: Block) -> list[str]:
    """Every href the block's own inlines carry, in order."""
    match block:
        case Figure():
            # `Figure.source` is left out: it names the original file in Drive
            # for whoever assembles the publication, no emitter publishes it, and a
            # Sources entry for a link nothing on the page points at is an
            # entry whose way back into the text does not exist.
            return _hrefs(block.caption) + _hrefs(block.credit)
        case Paragraph() | Heading():
            return _hrefs(block.content)
        case List():
            return [href for item in _items(block.items) for href in _hrefs(item.content)]
        case Table():
            return _hrefs(block.title)
        case Embed():
            # A copied video is served from the publication, so its download URL
            # is not a source the published page points readers to.
            return [] if block.copy or block.audio or not block.cited else [block.url]
    return []


def _hrefs(content: list[Inline]) -> list[str]:
    """Each link's href, once for a link with route bullets in it, as it is drawn."""
    firsts = [run[0] if isinstance(run, tuple) else run for run in bullet_runs(content)]
    return [i.href for i in firsts if isinstance(i, Text) and bool(i.href)]


def _images_in(block: Block) -> list[Image]:
    match block:
        case Figure():
            return [block.image]
        case Chart():
            return [block.figure.image, *block.pictures]
        case Paragraph() | Heading():
            return [i for i in block.content if isinstance(i, Image)]
        case List():
            return [i for item in _items(block.items) for i in item.content if isinstance(i, Image)]
    return []


def _items(items: list[ListItem]) -> Iterator[ListItem]:
    for item in items:
        yield item
        yield from _items(item.children)
