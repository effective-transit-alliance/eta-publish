"""Where things are in a Google Doc as it is written to, lined up with where the build reads them.

The build reads a document with its open suggestions left out,
so its indices count none of the text anyone has suggested adding;
a write into the document counts it, as the document reads with every suggestion in it.
This reads each segment of a tab, the body and each footnote, unit by unit as Docs counts them,
lines the two readings up, and says where a place the build read is in the other,
or why it cannot be written to safely.
It also reads what each open suggestion changes, where the build reads it,
in the same shape as an edit a mark's fix asks for,
so an edit already suggested is known for the one wanted by being equal to it.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum

from .docs_json import JsonObject
from .nodes import Edit, HeadingLink, Link, ParagraphStyle, Replace, Underline, utf16_length

PLACEHOLDER = "\0"
"""What stands for a unit of the document that is not text: a table's edge, a chip, an image."""


@dataclass
class Piece:
    """One element of a paragraph, as the suggestions on it are read off it."""

    start: int
    end: int
    text: str
    inserted_by: tuple[str, ...]
    deleted_by: tuple[str, ...]
    restyled: JsonObject
    """`suggestedTextStyleChanges`, by suggestion id."""
    style: JsonObject = field(default_factory=dict)
    """`textStyle`, without any suggestion's changes to it."""

    def underlined_by(self, sid: str) -> bool:
        """Whether this is underlined with suggestion `sid` in, and not for being a link."""
        change = self.restyled.get(sid, {})
        state = change.get("textStyleSuggestionState", {})
        style = change.get("textStyle", {})
        underline = (style if state.get("underlineSuggested") else self.style).get("underline")
        link = (style if state.get("linkSuggested") else self.style).get("link")
        return bool(underline) and not link


@dataclass
class Units:
    """One segment of a tab, the body or a footnote, as Docs counts it: in UTF-16 units.

    `chars[i]` is the unit at index `i`: a character, empty for the second unit of one
    outside the Basic Multilingual Plane, or `PLACEHOLDER` where it is not text.
    """

    chars: list[str] = field(default_factory=list)
    inserted: list[bool] = field(default_factory=list)
    """Whether each unit is in a suggested insertion, whoever suggested it."""
    deleted: list[bool] = field(default_factory=list)
    """Whether each unit is in a suggested deletion, whoever suggested it."""
    by: list[frozenset[str]] = field(default_factory=list)
    """The suggestions inserting or deleting each unit, by id."""
    paragraphs: list[tuple[int, int]] = field(default_factory=list)
    pieces: list[Piece] = field(default_factory=list)
    restyled_paragraphs: list[tuple[int, int, str, str]] = field(default_factory=list)
    """`(start, end, suggestion id, named style)` for each suggested paragraph style."""

    def _grow(self, end: int) -> None:
        while len(self.chars) < end:
            self.chars.append(PLACEHOLDER)
            self.inserted.append(False)
            self.deleted.append(False)
            self.by.append(frozenset())

    def put(
        self, start: int, end: int, text: str, inserted: Sequence[str], deleted: Sequence[str]
    ) -> None:
        """The units `start` to `end`, holding `text`, suggested to be inserted and deleted
        by the suggestions `inserted` and `deleted`."""
        self._grow(end)
        if text:
            at = start
            for character in text:
                width = utf16_length(character)
                if at + width > end:
                    break
                self.chars[at] = character
                for second in range(at + 1, at + width):
                    self.chars[second] = ""
                at += width
        else:
            for at in range(start, end):
                self.chars[at] = PLACEHOLDER
        for at in range(start, end):
            self.inserted[at] = self.inserted[at] or bool(inserted)
            self.deleted[at] = self.deleted[at] or bool(deleted)
            self.by[at] = self.by[at] | {*inserted, *deleted}

    def text(self, start: int, end: int) -> str:
        return "".join(self.chars[start:end])

    def without(self, ids: set[str]) -> Units:
        """These units as they will be once the suggestions `ids` are deleted.

        Only the units and what is suggested of them, which is what placing an edit reads.
        """
        gone: set[int] = set()
        deleted = list(self.deleted)
        for piece in self.pieces:
            if piece.inserted_by and set(piece.inserted_by) <= ids:
                gone.update(range(piece.start, piece.end))
            if piece.deleted_by:
                still = bool(set(piece.deleted_by) - ids)
                for at in range(piece.start, piece.end):
                    deleted[at] = still
        kept = [at for at in range(len(self.chars)) if at not in gone]
        return Units(
            [self.chars[at] for at in kept],
            [self.inserted[at] for at in kept],
            [deleted[at] for at in kept],
            [self.by[at] - ids for at in kept],
        )

    def suggesting(self, start: int, end: int) -> frozenset[str]:
        """The suggestions inserting or deleting any of the units `start` to `end`."""
        return frozenset[str]().union(*self.by[start:end])

    def paragraph_at(self, index: int) -> tuple[int, int] | None:
        return next(((s, e) for s, e in self.paragraphs if s <= index < e), None)


def _element_body(element: JsonObject) -> JsonObject:
    """The one object a paragraph element holds: its `textRun`, `footnoteReference`, and so on."""
    return next((v for k, v in element.items() if isinstance(v, dict) and k != "textStyle"), {})


def _read_content(content: list[JsonObject], units: Units) -> None:
    for item in content:
        start = item.get("startIndex", 0)
        end = item.get("endIndex", start)
        if "paragraph" in item:
            paragraph = item["paragraph"]
            units.paragraphs.append((start, end))
            units._grow(end)
            for sid, change in paragraph.get("suggestedParagraphStyleChanges", {}).items():
                named = change.get("paragraphStyle", {}).get("namedStyleType", "")
                if change.get("paragraphStyleSuggestionState", {}).get("namedStyleTypeSuggested"):
                    units.restyled_paragraphs.append((start, end, sid, named))
            for element in paragraph.get("elements", []):
                e_start = element.get("startIndex", 0)
                e_end = element.get("endIndex", e_start)
                body = _element_body(element)
                text = body.get("content", "") if "textRun" in element else ""
                inserted = tuple(body.get("suggestedInsertionIds", ()))
                deleted = tuple(body.get("suggestedDeletionIds", ()))
                units.put(e_start, e_end, text, inserted, deleted)
                units.pieces.append(
                    Piece(
                        e_start,
                        e_end,
                        text,
                        inserted,
                        deleted,
                        body.get("suggestedTextStyleChanges", {}),
                        body.get("textStyle", {}),
                    )
                )
        else:
            # A table, its rows and cells, a table of contents, a section break:
            # each takes up units of its own, around whatever paragraphs are inside it.
            kind: JsonObject = next((v for v in item.values() if isinstance(v, dict)), {})
            units.put(
                start,
                end,
                "",
                kind.get("suggestedInsertionIds", []),
                kind.get("suggestedDeletionIds", []),
            )
            for row in kind.get("tableRows", []):
                row_inserted = row.get("suggestedInsertionIds", [])
                for cell in row.get("tableCells", []):
                    cell_inserted = [*row_inserted, *cell.get("suggestedInsertionIds", [])]
                    if cell_inserted:
                        units.put(
                            cell.get("startIndex", 0), cell["endIndex"], "", cell_inserted, ()
                        )
                    _read_content(cell.get("content", []), units)
            _read_content(kind.get("content", []), units)


def read_units(tab: JsonObject) -> dict[str | None, Units]:
    """Every segment of a tab, unit by unit: `None` for the body, each footnote by its id."""
    segments: dict[str | None, Units] = {}
    body = Units()
    _read_content(tab.get("body", {}).get("content", []), body)
    segments[None] = body
    for footnote_id, footnote in tab.get("footnotes", {}).items():
        units = Units()
        _read_content(footnote.get("content", []), units)
        segments[footnote_id] = units
    return segments


class Unplaceable(Exception):
    """A place that cannot be written to safely, and why."""


class Overlapping(Unplaceable):
    """A place a suggestion cannot go without overlapping or touching open suggestions."""

    def __init__(self, why: str, ids: frozenset[str]) -> None:
        super().__init__(why)
        self.ids = ids
        """The suggestions in the way, by id."""


@dataclass
class Live:
    """A segment as it is with every suggestion in it, lined up with the build's reading of it.

    The build reads the document with suggestions left out, so its indices count none of
    the text anyone has suggested adding; the document is written to with that text in it.
    Suggested deletions are in both: rejecting one leaves the text where it was.
    """

    units: Units
    inline_of: list[int]
    """For each unit the build read, by its index there, its index here."""
    preview_of: list[int]
    """For each index here, and one past the end, the index the build reads it at."""
    aligned: bool
    """Whether this, less its suggested insertions, is exactly the text the build read.

    Not, and nothing here is written to: the document changed after the warnings were
    worked out, or holds something whose suggestion this cannot line up."""

    def place(self, start: int, end: int, clear: bool) -> tuple[int, int]:
        """Where `start` to `end`, as the build read them, are here.

        `clear` is for a suggestion, which may not overlap anyone's open suggestion
        or sit against someone's suggested insertion, where which side of it the edit
        goes on is a guess. A comment may: it is anchored to text, whatever is suggested in it.
        """
        if not self.aligned:
            raise Unplaceable("the text there has changed since the warnings were read")
        count = len(self.inline_of)
        if not 0 <= start <= end <= count:
            raise Unplaceable("it is past the end of the text")
        if start == end:
            at = self.inline_of[start] if start < count else len(self.units.chars)
            after = self.inline_of[start - 1] + 1 if start else 0
            if clear and at != after:
                raise Overlapping(
                    "someone's suggested insertion is right there",
                    self.units.suggesting(after, at),
                )
            return at, at
        first = self.inline_of[start]
        last = self.inline_of[end - 1] + 1
        if clear and (in_way := self.units.suggesting(first, last)):
            raise Overlapping("it overlaps a suggestion still open there", in_way)
        return first, last


def align(units: Units, seen: Units | None) -> Live:
    """Line `units`, read with every suggestion in it, up with the build's reading, `seen`."""
    inline_of = [i for i, inserted in enumerate(units.inserted) if not inserted]
    preview_of = []
    count = 0
    for inserted in units.inserted:
        preview_of.append(count)
        count += not inserted
    preview_of.append(count)
    derived = [units.chars[i] for i in inline_of]
    aligned = seen is not None and derived == seen.chars
    return Live(units, inline_of, preview_of, aligned)


class Kind(StrEnum):
    REPLACE = "replace"
    UNDERLINE = "underline"
    LINK = "link"
    UNLINK_AND_UNDERLINE = "unlink-and-underline"
    HEADING_LINK = "heading-link"
    STYLE = "style"


@dataclass(frozen=True)
class Change:
    """One edit, where the build reads it: what a mark's fix asks for and an open suggestion makes.

    The same shape for both, so a suggestion already open is known for a mark's by being equal.
    For `STYLE`, `start` and `end` are the whole paragraph's.
    """

    kind: Kind
    segment: str | None
    start: int
    end: int
    value: str | bool
    underlined: frozenset[int] | None = field(default=None, compare=False)
    """Which units of an inserted `value` are underlined, leaving out links and spaces.

    `None` where the edit leaves it to the text beside it.
    Not compared, since that is not known of every edit: `underlined_as` does."""

    def underlined_as(self, made: Change) -> bool:
        """Whether `made`, an open suggestion of this change, underlines what this asks for."""
        return self.underlined is None or self.underlined == made.underlined


def wanted_change(edit: Edit, seen: dict[str | None, Units]) -> Change:
    where = edit.location
    match edit:
        case Replace(text=text):
            underlined = None
            if text and edit.sets_underlines:
                units = Units()
                units.put(0, utf16_length(text), text, (), ())
                underlined = frozenset(
                    at
                    for start, end in edit.underlines
                    for at in range(start, end)
                    if not units.chars[at].isspace()
                )
            return Change(Kind.REPLACE, where.segment_id, where.start, where.end, text, underlined)
        case Underline(underline=underline):
            return Change(Kind.UNDERLINE, where.segment_id, where.start, where.end, underline)
        case Link(url=url):
            kind = Kind.LINK if url else Kind.UNLINK_AND_UNDERLINE
            return Change(kind, where.segment_id, where.start, where.end, url)
        case HeadingLink(heading_id=heading_id):
            return Change(Kind.HEADING_LINK, where.segment_id, where.start, where.end, heading_id)
        case ParagraphStyle(style=named):
            units = seen.get(where.segment_id)
            paragraph = units.paragraph_at(where.start) if units else None
            start, end = paragraph or (where.start, where.end)
            return Change(Kind.STYLE, where.segment_id, start, end, named)


def join_deletions(changes: Iterable[Change]) -> list[Change]:
    """`changes` with each run of deletions that touch made one, as Docs joins them."""
    joined: list[Change] = []
    for change in sorted(changes, key=lambda c: (c.segment or "", c.start, c.end)):
        last = joined[-1] if joined else None
        if (
            last is not None
            and last.kind is change.kind is Kind.REPLACE
            and last.value == change.value == ""
            and (last.segment, last.end) == (change.segment, change.start)
        ):
            joined[-1] = replace(last, end=change.end)
        else:
            joined.append(change)
    return joined


def _runs(spans: list[tuple[int, int, str]], at: list[int]) -> list[tuple[int, int, str]]:
    """Spans that touch where the build reads them, run together into one.

    Where the build reads them, `at`, so a span of ours split by text someone else
    suggested inserting inside it is still the one span it was made as.
    """
    merged: list[tuple[int, int, str]] = []
    for start, end, text in sorted(spans):
        if merged and at[merged[-1][1]] == at[start]:
            merged[-1] = (merged[-1][0], end, merged[-1][2] + text)
        else:
            merged.append((start, end, text))
    return merged


def _styled(
    spans: list[tuple[int, int, str | bool]], at: list[int]
) -> list[tuple[int, int, str | bool]]:
    """Spans that touch where the build reads them, with one value, run together as `_runs` does."""
    merged: list[tuple[int, int, str | bool]] = []
    for start, end, value in sorted(spans, key=lambda span: span[:2]):
        if merged and at[merged[-1][1]] == at[start] and merged[-1][2] == value:
            merged[-1] = (merged[-1][0], end, value)
        else:
            merged.append((start, end, value))
    return merged


def suggested_changes(lives: dict[str | None, Live], ids: set[str]) -> dict[str, list[Change]]:
    """What each of the suggestions `ids` changes, read off where it is in the text.

    A replacement is a suggested deletion with the insertion that replaces it just before it,
    under one suggestion id. Docs adds a text style to a suggested insertion under the
    insertion's own id, and a style change to the text of a paragraph whose style it is
    suggested to change, and neither is a change of its own.
    """
    found: dict[str, list[Change]] = defaultdict(list)
    for segment, live in lives.items():
        at = live.preview_of
        added: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
        removed: dict[str, list[tuple[int, int, str]]] = defaultdict(list)
        underlined: dict[str, list[tuple[int, int, str | bool]]] = defaultdict(list)
        linked: dict[str, list[tuple[int, int, str | bool]]] = defaultdict(list)
        unlinked_and_underlined: dict[str, list[tuple[int, int, str | bool]]] = defaultdict(list)
        heading_linked: dict[str, list[tuple[int, int, str | bool]]] = defaultdict(list)
        restyled: set[str] = set()
        for start, end, sid, named in live.units.restyled_paragraphs:
            if sid in ids:
                restyled.add(sid)
                found[sid].append(Change(Kind.STYLE, segment, at[start], at[end], named))
        for piece in live.units.pieces:
            for sid in piece.inserted_by:
                if sid in ids:
                    added[sid].append(
                        (piece.start, piece.end, live.units.text(piece.start, piece.end))
                    )
            for sid in piece.deleted_by:
                if sid in ids:
                    removed[sid].append((piece.start, piece.end, ""))
            for sid, change in piece.restyled.items():
                if sid not in ids or sid in piece.inserted_by or sid in restyled:
                    continue
                state = change.get("textStyleSuggestionState", {})
                style = change.get("textStyle", {})
                if state.get("linkSuggested"):
                    link = style.get("link", {})
                    # `headingId` is how Docs says it of a document with a single tab.
                    heading_id = link.get("heading", {}).get("id") or link.get("headingId")
                    if heading_id and state.get("italicSuggested") and not style.get("italic"):
                        heading_linked[sid].append((piece.start, piece.end, str(heading_id)))
                        continue
                    url = str(link.get("url", ""))
                    if not url and state.get("underlineSuggested") and style.get("underline"):
                        unlinked_and_underlined[sid].append((piece.start, piece.end, ""))
                        continue
                    linked[sid].append((piece.start, piece.end, url))
                if state.get("underlineSuggested"):
                    # Docs takes a style on the end of a paragraph's text onto its newline too.
                    text = live.units.text(piece.start, piece.end)
                    end = piece.end - (len(text) > 1 and text.endswith("\n"))
                    underlined[sid].append((piece.start, end, bool(style.get("underline"))))
        for sid in ids:
            deletions = [(at[s], at[e]) for s, e, _ in _runs(removed.get(sid, []), at)]
            for s, e, text in _runs(added.get(sid, []), at):
                point = at[s]
                own = [
                    (unit, piece.underlined_by(sid))
                    for piece in live.units.pieces
                    if sid in piece.inserted_by and s <= piece.start < e
                    for unit in range(piece.start, piece.end)
                ]
                names = frozenset(
                    offset
                    for offset, (unit, is_underlined) in enumerate(own)
                    if is_underlined and not live.units.chars[unit].isspace()
                )
                replaced = next((d for d in deletions if d[0] == point), None)
                if replaced is not None:
                    deletions.remove(replaced)
                    found[sid].append(
                        Change(Kind.REPLACE, segment, point, replaced[1], text, names)
                    )
                else:
                    found[sid].append(Change(Kind.REPLACE, segment, point, point, text, names))
            for s, e in deletions:
                found[sid].append(Change(Kind.REPLACE, segment, s, e, ""))
            for kind, spans in (
                (Kind.UNDERLINE, underlined),
                (Kind.LINK, linked),
                (Kind.UNLINK_AND_UNDERLINE, unlinked_and_underlined),
                (Kind.HEADING_LINK, heading_linked),
            ):
                for s, e, value in _styled(spans.get(sid, []), at):
                    found[sid].append(Change(kind, segment, at[s], at[e], value))
    return dict(found)
