"""Build a `Document` tree from Google Docs API JSON.

The only module that knows the shape of the Docs API;
everything downstream sees the tree in `nodes.py`.

Several pieces of ETA house style are recognized here rather than in the emitters,
because they are facts about how the docs are written:

- a leading `Header` section carrying `Key: value` front matter
- the publication headline living in the body as a `Title`-styled paragraph,
  since the Drive filename is a working name (`SAS West Feasibility Response`)
  and not what gets published
- a figure's `Source:` line between the image and its caption,
  with the caption and `Credit:` lines after that
"""

import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from itertools import groupby
from urllib.parse import parse_qs, quote, unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .board_meeting import PHOTO, PHOTO_NAME, board_meeting, clip, clock_text, cut, describe, spoken
from .charts import (
    CHART_LABEL,
    REFERENCE_LABEL,
    Unplottable,
    chart_id,
    chart_kind,
    header_rows,
    plotted,
    reference,
)
from .check_names import Check
from .docs_json import JsonObject
from .json_values import json_number, json_str
from .linked_charts import LINKED_CHARTS, chart_reference, linked_plot, linked_table, saved_chart
from .naming import (
    AnchorAllocator,
    image_filename,
    image_filenames,
    names_nothing,
    url_filename,
)
from .nodes import (
    Block,
    BoardMeeting,
    CellSpan,
    Chart,
    ChartKind,
    Crop,
    Cue,
    Document,
    Edit,
    Embed,
    Figure,
    Footnote,
    FootnoteRef,
    HeaderLine,
    Heading,
    Image,
    Inline,
    LineBreak,
    Link,
    List,
    Listed,
    ListItem,
    ListKind,
    Location,
    Mark,
    Paragraph,
    ParagraphStyle,
    Part,
    Platform,
    Plot,
    Replace,
    Shown,
    SpokenComment,
    Table,
    Text,
    Underline,
    Vector,
    archive_today_original,
    document_url,
    is_archive_today,
    locate,
    plain_text,
    sliced,
    span,
    unwrap_snapshot,
    utf16_length,
)
from .routes import BULLETS, bracketed_routes

NEAR_BLACK = 0.1
"""How dark every channel of a color can be and it still be black: the page's own text color.

Docs writes black as no channels at all, and text pasted in from elsewhere
brings near-blacks, like a contributor line in Too Damn Loud, which are black to a reader
and would be unreadable on a dark page if they were set as written."""


def text_color(style: JsonObject) -> str | None:
    """The color a run's style sets it in, as `#rrggbb`, or `None` for black or none at all."""
    rgb = style.get("foregroundColor", {}).get("color", {}).get("rgbColor")
    if not isinstance(rgb, dict):
        return None
    channels = [float(rgb.get(name, 0)) for name in ("red", "green", "blue")]
    if all(channel <= NEAR_BLACK for channel in channels):
        return None
    return "#" + "".join(f"{round(channel * 255):02x}" for channel in channels)


HEADING_LEVELS = {
    "HEADING_1": 2,
    "HEADING_2": 3,
    "HEADING_3": 4,
    "HEADING_4": 5,
    "HEADING_5": 6,
    "HEADING_6": 6,
}

# Carry no content of their own, so dropping them loses nothing.
IGNORED_ELEMENTS = frozenset({"pageBreak", "columnBreak", "horizontalRule", "equation"})

# Ids the emitters generate for themselves, which no heading may take.
RESERVED_ANCHORS = frozenset({"footnotes", "contributors"})

# Docs writes a Shift+Enter line break as a vertical tab inside the run,
# a teletype control character for advancing the paper without returning the carriage.
# Nothing has used it for that in fifty years,
# and Docs uses it because its own model is the one it inherited:
# a paragraph is a run of text, so a break inside one cannot be structure
# and has to be a character, and the character set has exactly one spare.
SOFT_BREAK = "\v"


HEADER_FIELDS = (
    "Project Manager",
    "SME/Liaison",
    "Phase",
    "URL",
    "Discussion Channel",
    "Draft Due Date",
    "Press Due Date",
    "Final Due Date",
    "Publish Due Date",
    "Goals",
    "Audience",
    "Public Contributors",
    "Private Contributors",
    "Short",
    "SEO Description",
    "Social Title Card",
)
"""Recognized fields in canonical `Header` order.

Spelled as the document spells them, because the spelling is the name:
a key is recorded exactly as typed, so `Url:` is not `URL:`
but an unrecognized field, and says so.
That is the point of checking at all,
since a misspelled field is silently missing everywhere it is read.

"""

# Fields the header may carry and nothing requires.
# The three due dates are the schedule the editors keep;
# the site index shows a draft the last one it has,
# and a publication that has shipped no longer needs them.
OPTIONAL_FIELDS = (
    "Draft Due Date",
    "Press Due Date",
    "Final Due Date",
)

REQUIRED_FIELDS = tuple(field for field in HEADER_FIELDS if field not in OPTIONAL_FIELDS)

SOCIAL_CARD = "Social Title Card"
"""The header field naming the share card, with the picture itself on the line under it.

What Squarespace calls the page's social image: what a link to the publication unfurls as.
The value is the file's name, linked to the file; the picture is what publishes."""

RETIRED_FIELDS = frozenset({"Excerpt"})
"""Fields older publications carry that nothing reads any more.

`Excerpt:` was a blog post's summary for a while, which is what `Short:` is again.
Said apart from an unknown field, which is likelier a typo to fix than a line to delete.
"""

MEETING_VIDEO = "Video"
"""The header field linking the MTA's video of a board meeting, for a public comment there."""

BOARD_FIELDS = (
    "URL",
    MEETING_VIDEO,
    "Publish Due Date",
    "Short",
    "SEO Description",
    SOCIAL_CARD,
)
"""The fields the public comments of a board meeting have, whose comments say the rest."""

BOARD_REQUIRED_FIELDS = ("URL", "Publish Due Date")

KNOWN_FIELDS = frozenset(HEADER_FIELDS)
"""Every field name the header is allowed to use.

A key outside this is kept and warned about rather than dropped:
the likeliest reason for one is a misspelling,
and a misspelled `SEO Description:` is a publication that publishes with no description at all
and says nothing about why.
"""

# Anything still marked unfinished, e.g. the real doc's `Source: TODO`.
# Not `TK`: these publications are not written with it,
# so here it would only ever match a word that happened to be spelled that way.
UNFINISHED = frozenset({"TODO", "FIXME", "XXX"})


def _words(text: str) -> Iterator[str]:
    """`text` split into words, the way a word boundary divides one.

    A word is letters, digits, and underscores;
    everything else separates, so `Source: TODO` and `TODO,` each carry one
    and `TODOS` carries none of them.
    """
    word: list[str] = []
    for character in text:
        if character.isalnum() or character == "_":
            word.append(character)
            continue
        if word:
            yield "".join(word)
            word = []
    if word:
        yield "".join(word)


def unfinished(text: str) -> bool:
    """Whether `text` still carries a marker saying it is not done.

    Only text holding a marker somewhere, as a word or inside one,
    is split into words to see whether it is a word of its own.
    """
    if not any(marker in text for marker in UNFINISHED):
        return False
    return any(word in UNFINISHED for word in _words(text))


VIDEO_LABEL = "video"
COPY = "copy"

# What each label may be modified by, in parentheses after it:
# `Video (Graphic Warning):`. A label missing here takes none.
LABEL_MODIFIERS: dict[str, frozenset[str]] = {
    VIDEO_LABEL: frozenset({COPY}),
}


def is_video_note(note: Labelled) -> bool:
    """Whether `note` is a `Video:` line, which embeds the link after it.

    Labelled like `Credit:`, underlined and ended by a colon, because a link
    on its own line is not enough to go on: SAS West credits two stills with
    a `Credit: MTA` linked whole to the video each was taken from, and a link
    pasted on a line of its own is as often a citation nobody gave words to.

    A `Video (Copy):` line is one too, for a video the site serves itself.
    """
    return note.underlined and note.mark == ":" and note.label.casefold() == VIDEO_LABEL


def is_copied_video_note(note: Labelled) -> bool:
    """Whether `note` is a `Video (Copy):` line, whose video the site serves itself."""
    return is_video_note(note) and COPY in note.modified_by()


COMMENT_LABELS = frozenset({"speaker", "time", "clip"})


def is_comment_note(note: Labelled) -> bool:
    """Whether `note` is one of the lines under a public comment's heading."""
    return note.underlined and note.mark == ":" and note.label.casefold() in COMMENT_LABELS


CAPTIONS_LABEL = "captions"
WARNING_LABEL = "warning"


def is_warning_note(note: Labelled) -> bool:
    """Whether `note` is a `Warning:` line, under a `Video:` line, warning of what it shows.

    `Warning: <kind>` or `Warning: <kind>: <details>`.
    """
    return _written_as_a_label(note) and note.mark == ":" and note.label.casefold() == WARNING_LABEL


def is_captions_note(note: Labelled) -> bool:
    """Whether `note` is a `Captions:` line, under a `Video:` line, giving its captions."""
    return (
        _written_as_a_label(note) and note.mark == ":" and note.label.casefold() == CAPTIONS_LABEL
    )


_TIME = r"(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)"
CUE = re.compile(rf"\s*{_TIME}\s*(?:-->|[-\u2013\u2014])\s*{_TIME}\s+(\S.*?)\s*")
"""One line of written captions: a time range, then what is said in it.

`0:04–0:04.7 Jesus`: an en dash as Docs makes of a hyphen between numbers,
though a hyphen, an em dash, or WebVTT's own `-->` is the same range."""


def cue(text: str) -> Cue | None:
    """The caption `text` writes, if it is a time range and its words."""
    match = CUE.fullmatch(text)
    if match is None:
        return None
    start = _milliseconds(*match.group(1, 2, 3))
    end = _milliseconds(*match.group(4, 5, 6))
    return Cue(start=start, end=end, text=match.group(7))


def indented(para: JsonObject) -> bool:
    """Whether a paragraph is indented, by its style or by a tab or spaces before its text."""
    start = json_number(para.get("paragraphStyle", {}).get("indentStart", {}).get("magnitude", 0))
    text = "".join(element_text(el) for el in para.get("elements", []))
    return start > 0 or text[:1] in ("\t", " ")


def _milliseconds(hours: str | None, minutes: str, seconds: str) -> int:
    return round(((int(hours or 0) * 60 + int(minutes)) * 60 + float(seconds)) * 1000)


def after_label(line: list[Inline]) -> list[Inline]:
    """What follows a label's colon, as the runs it was written in."""
    for i, node in enumerate(line):
        if isinstance(node, Text) and ":" in node.text:
            rest = sliced(node, node.text.index(":") + 1)
            return ([rest] if rest.text else []) + line[i + 1 :]
    return []


TRAILING = re.compile(r"[\s.,;:!?]*")
"""What may follow a `Video:` line's link without being part of it: a full stop, say."""


def without_trailing(inlines: list[Inline]) -> list[Inline]:
    """`inlines` without the unlinked punctuation at their end.

    A `Video:` line ended with a full stop, as a caption is, is still a line
    naming one video. The stop stays in what the caption says.
    """
    end = len(inlines)
    while end:
        last = inlines[end - 1]
        if not isinstance(last, Text) or bool(last.href) or not TRAILING.fullmatch(last.text):
            break
        end -= 1
    return inlines[:end]


def embed_of(inlines: list[Inline], *, audio: bool = False) -> Embed | None:
    """The embed a `Video:` or `Audio:` line names, if it names only one link.

    Nothing but: every run with text in it carries the same link, and nothing
    else is there.
    """
    inlines = without_trailing(inlines)
    hrefs = {i.href for i in inlines if isinstance(i, Text) and i.text.strip()}
    if len(hrefs) != 1 or any(not isinstance(i, Text) for i in inlines):
        return None
    href = hrefs.pop()
    if href is None:
        return None
    if audio:
        parts = urlsplit(href)
        if parts.scheme not in {"http", "https"} or parts.hostname is None:
            return None
        if parts.hostname == "drive.google.com":
            key = Parser._drive_id(href)
            if not key:
                return None
            return Embed(url=href, platform=Platform.DRIVE, key=key, audio=True)
        return Embed(url=href, platform=Platform.AUDIO, key=href, audio=True)
    found = embedded(href)
    if found is None:
        return None
    platform, key, start = found
    vertical = platform is Platform.YOUTUBE and urlsplit(href).path.startswith("/shorts/")
    return Embed(url=href, platform=platform, key=key, start=start, vertical=vertical)


YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com"})
X_HOSTS = frozenset({"x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"})


def embedded(href: str) -> tuple[Platform, str, int] | None:
    """What `href` is a link to, if it is a video or a post this can embed.

    The platform, its own name for the thing, and for YouTube where to start.
    Everything else about the URL is ignored: `?si=` tracking, `/video/1` on a
    post, a `?usp=` on a Drive link.
    """
    parts = urlsplit(href)
    host = (parts.hostname or "").lower()
    path = [segment for segment in parts.path.split("/") if segment]
    query = parse_qs(parts.query)
    if host in YOUTUBE_HOSTS or host == "youtu.be":
        if host == "youtu.be" and path:
            video = path[0]
        elif path == ["watch"]:
            video = query.get("v", [""])[0]
        elif len(path) >= 2 and path[0] in ("live", "shorts", "embed"):
            video = path[1]
        else:
            return None
        if not video:
            return None
        return Platform.YOUTUBE, video, _seconds((query.get("t") or query.get("start") or [""])[0])
    if host in X_HOSTS and len(path) >= 3 and path[1] == "status" and path[2].isdigit():
        return Platform.X, path[2], 0
    if host == "bsky.app" and len(path) >= 4 and path[0] == "profile" and path[2] == "post":
        return Platform.BLUESKY, f"{path[1]}/{path[3]}", 0
    if host == "drive.google.com" and len(path) >= 3 and path[:2] == ["file", "d"]:
        return Platform.DRIVE, path[2], 0
    return None


def _seconds(t: str) -> int:
    """A YouTube `t=` as seconds: `911`, `911s`, or `15m11s`."""
    total = 0
    number = ""
    for character in t:
        if character.isdigit():
            number += character
            continue
        unit = {"h": 3600, "m": 60, "s": 1}.get(character)
        if unit is None or not number:
            return 0
        total += int(number) * unit
        number = ""
    return total + int(number or 0)


def bracketed(inlines: list[Inline]) -> list[tuple[int, int]]:
    """Where every `[...]` in `inlines` whose text is bold is, brackets included,
    as offsets into the line's plain text.

    A bold note in brackets is a placeholder for whoever comes back to it,
    as unfinished as a `TODO`. Whether the brackets themselves are bold does not matter;
    whether everything between them is does, so a bracketed aside with one
    bold word in it is still prose.
    """
    characters: list[tuple[str, bool]] = [
        (character, run.bold) for run in inlines if isinstance(run, Text) for character in run.text
    ]
    # Where each is in the line's plain text, which is what `characters` spells.
    found: list[tuple[int, int]] = []
    opened: int | None = None
    for i, (character, _) in enumerate(characters):
        if character == "[":
            opened = i
        elif character == "]" and opened is not None:
            inside = characters[opened + 1 : i]
            if any(not c.isspace() for c, _ in inside) and all(
                bold or c.isspace() for c, bold in inside
            ):
                found.append((opened, i + 1))
            opened = None
    return found


def _is_word(text: str) -> bool:
    """Whether `text` is a single word, by the same rule `_words` splits on."""
    return bool(text) and all(c.isalnum() or c == "_" for c in text)


# Editorial notes naming where an image came from, none of which is published.
# The real publication uses four spellings:
# `Source:` under an image, `Uncropped Source:` for one that was trimmed,
# and, after a caption,
# either `[Image Source](<url>)` or a bare `Image Source` whose whole text is the link.
# One optional qualifying word covers all of them and whatever the next one is.
SOURCE_LABEL = "source"

# The same idea for chart assets: `SVG:` and `PNG:` name the file to link beside a figure.
# Notes to whoever assembles the page; the live publication carries real links.
ASSET_LABELS = frozenset({"svg", "png", "pdf"})

CREDIT_LABEL = "credit"

TITLE_LABEL = "title"
"""A table's title, on the line directly under it.
Read only there, in the body."""

# What ends a label: a colon where the line was typed,
# a bracket where the label is the text of a link.
LABEL_MARKS = ":]"


@dataclass(frozen=True)
class Labelled:
    """A line read as the label it is headed with and what follows.

    The one shape behind both kinds of labelled line these documents write:
    a header's `SEO Description: Cheaper, shallower, faster.`
    and a figure's `Uncropped Source: sas-west-036.jpg`
    differ in which labels they allow and how they are spelled,
    not in where the label ends.
    """

    label: str
    """As written, without its modifiers. Header fields are case-sensitive
    and figure notes are not, so the casefolding is the caller's to do."""

    modifiers: tuple[str, ...]
    """What the label is qualified by, as written: the comma-separated
    `Copy` of `Video (Copy):`."""

    mark: str
    """`:` where the line was typed, `]` where the label is the text of a link,
    and empty where the line is all label, which only a bare note may be."""

    value: str
    """What follows the mark, with the space after it dropped."""

    bracketed: bool
    """Whether the label opened with `[`, which only a linked note does."""

    underlined: bool
    """Whether the label is underlined for its whole length.

    This is what tells a label from prose that happens to hold a colon.
    Nothing else does: `The answer was simple: build it shallower`
    reads as a label by every rule about capitals and length,
    and reads as the sentence it is by this one.

    Part of it may be a link, carried onto it from the line above:
    Docs underlines that part too, and the label is still the one it looks like."""

    linked: bool
    """Whether the label is the text of a link, for its whole length.

    A figure names its source by linking the file, and Docs underlines
    every link whatever the writer meant, so `parse.py` drops that underline
    and the link stands in for it. A header field is never written this way,
    which is why the two are separate: the `https` of a bare linked URL
    is not a field name.
    """

    bled: bool
    """Whether the underline ran past the label onto its colon or into the value.

    Docs carries a style forward as the writer keeps typing,
    so a label underlined and what follows underlined with it is the one
    mistake this convention invites. The line is still the label it looks like;
    the underline is what needs fixing, and the warning says so."""

    label_at: int
    """Where in the line's plain text the label starts, as written:
    `label` and then its modifiers, up to `mark_at`."""

    unmarked_at: int
    """Where in the line's plain text nothing but a link should be underlined from:
    the colon, or after any other mark."""

    mark_at: int
    """Where in the line's plain text the mark is, or its length where there is none.
    What follows the mark, `value` and the space before it, starts after this."""

    def modified_by(self) -> frozenset[str]:
        """The modifiers, casefolded, since they are matched like figure notes."""
        return frozenset(modifier.casefold() for modifier in self.modifiers)

    def unknown_modifiers(self) -> list[str]:
        """The modifiers this label does not take, as written."""
        allowed = LABEL_MODIFIERS.get(self.label.casefold(), frozenset())
        return [modifier for modifier in self.modifiers if modifier.casefold() not in allowed]


def _modified(label: str) -> tuple[str, tuple[str, ...]]:
    """`label` split from the parenthesized modifiers it ends with, if any.

    `Label (Modifier 1, Modifier 2)` is `Label` modified by both.
    """
    name, paren, rest = label.partition("(")
    if not paren or not rest.endswith(")"):
        return label, ()
    modifiers = tuple(m.strip() for m in rest.removesuffix(")").split(",") if m.strip())
    return name.strip(), modifiers


def labelled(content: list[Inline]) -> Labelled:
    """`content` split at the end of the label it is headed with.

    An underlined `Uncropped Source` before `: a.jpg` is the label
    `Uncropped Source` with the mark `:`, and a linked `[Image Source]`
    is the label `Image Source` with the mark `]`.

    The opening bracket is optional for every label, not only the linked ones.
    Wider than the lines the publications actually write,
    deliberately: a bracketed `[SVG: ...]` is the note it looks like,
    and publishing it as prose because of the bracket helps nobody.

    Only `Text` runs are read: an inline of any other kind adds no characters.
    """
    runs = [node for node in content if isinstance(node, Text)]
    line = "".join(run.text for run in runs)
    start = len(line) - len(line.lstrip())
    bracketed = line.startswith("[", start)
    if bracketed:
        start = len(line) - len(line[start + 1 :].lstrip())

    found = [i for i in (line.find(mark, start) for mark in LABEL_MARKS) if i >= 0]
    end = min(found) if found else len(line)
    # Nothing follows a line that is all label.
    after = end + 1 if found else len(line)
    unmarked_at = end if line.startswith(":", end) else after
    name, modifiers = _modified(line[start:end].strip())
    label = _written(runs, start, end)
    return Labelled(
        label=name,
        modifiers=modifiers,
        mark=line[end] if found else "",
        value=line[after:].lstrip(),
        bracketed=bracketed,
        # An empty label is neither: a line with nothing before its colon has no label.
        # A link on part of an underlined label stands in for the underline `_text_run` drops,
        # and `_check_label` reports it:
        # Docs carries a link onto the next line as it does an underline.
        underlined=any(run.underline for run in label)
        and all(run.underline or run.href is not None for run in label),
        linked=bool(label) and all(run.href is not None for run in label),
        bled=any(
            run.underline and run.href is None for run in _written(runs, unmarked_at, len(line))
        ),
        label_at=start,
        unmarked_at=unmarked_at,
        mark_at=end,
    )


def _written(runs: list[Text], start: int, end: int) -> list[Text]:
    """The runs that write something other than spaces in `start:end` of their joined text.

    A run's underline or link says nothing about the label
    where all it holds of the label is spaces.
    """
    out: list[Text] = []
    offset = 0
    for run in runs:
        if offset >= end:
            break
        piece = run.text[max(start - offset, 0) : end - offset]
        if piece and not piece.isspace():
            out.append(run)
        offset += len(run.text)
    return out


def _written_as_a_label(note: Labelled) -> bool:
    """Whether a figure's note is written as one: underlined, or linked.

    A figure names its source by linking the file, and the link is the label.
    A header field is read more strictly, because a bare link to a page
    would otherwise make a field of the `https` its text starts with.
    """
    return note.underlined or note.linked


def unmarked(line: list[Inline]) -> list[Inline]:
    """A claimed label with the underline that marked it taken off.

    The underline says "this is a label" rather than anything to a reader,
    so publishing it puts a stray rule under the `Credit` of every figure.
    The same reason `_text_run` drops the underline Docs draws under a link.
    """
    return [
        replace(node, underline=False) if isinstance(node, Text) and node.underline else node
        for node in line
    ]


def is_source_note(note: Labelled) -> bool:
    """Whether `note` is a `Source:` note rather than prose.

    The bare spelling needs no mark, which is why the label has to be
    the whole of what precedes it:
    a paragraph beginning "Source of the estimate is ..." is prose,
    and only one saying nothing but "Image Source" is a note.
    """
    if not _written_as_a_label(note):
        return False
    words = note.label.casefold().split()
    if not words or words[-1] != SOURCE_LABEL:
        return False
    # The qualifier is one word: `Uncropped Source`, `Image Source`.
    # Anything else before the label is a sentence that happens to end in it.
    return len(words) == 1 or (len(words) == 2 and _is_word(words[0]))


def is_asset_note(note: Labelled) -> bool:
    """Whether `note` is a `SVG:`/`PNG:`/`PDF:` note.

    A colon and nothing else: these are typed, never linked,
    and a bare `PDF` is a word.
    """
    return _written_as_a_label(note) and note.mark == ":" and note.label.casefold() in ASSET_LABELS


CAPTION_LABEL = "caption"


def starts_with_label(line: list[Inline], label: str) -> bool:
    """Whether `line` begins `Label:`, however it is styled."""
    head, colon, _ = plain_text(line).lstrip().partition(":")
    return bool(colon) and head.strip().casefold() == label


def is_chart_note(note: Labelled) -> bool:
    """Whether `note` is a `Chart:` line, under a table, saying to draw it as a chart."""
    return _written_as_a_label(note) and note.mark == ":" and note.label.casefold() == CHART_LABEL


def is_credit_note(note: Labelled) -> bool:
    """Whether `note` is a `Credit:` note. Never bare, for the same reason."""
    return _written_as_a_label(note) and bool(note.mark) and note.label.casefold() == CREDIT_LABEL


def _credit_edge(line: list[Inline], start: int, end: int, text: str) -> Replace | None:
    """Change a credit around its names if the text being changed is plain."""
    offset = 0
    for node in line:
        if not isinstance(node, Text):
            continue
        stop = offset + len(node.text)
        if (
            start < stop
            and offset < end
            and (
                node.href is not None
                or node.bold
                or node.italic
                or node.strike
                or node.color is not None
                or node.sup
                or node.sub
                or node.when is not None
            )
        ):
            return None
        offset = stop
    where = locate(line, start, end)
    return None if where is None else Replace(where, text)


# Regexes because these are short alternations over free text a writer typed,
# and each match's offsets are what the suggestion edits.
_ETA_CREDIT = re.compile(r"ETA,\s*(.+)|ETA\s*\((.+)\)|(.+?)\s*(?:,\s*ETA|\(ETA\))")
_BETWEEN_PEOPLE = re.compile(
    r"\s*(?:\(ETA\)\s*)?(?:,(?:\s*and\b)?|[/&;]|\band\b)\s*", re.IGNORECASE
)


def check_eta_credit(doc: Document, line: list[Inline], note: Labelled) -> None:
    """Keep each name where it is so its link and formatting survive the suggestion."""
    if note.mark != ":" or note.label.casefold() != CREDIT_LABEL:
        return
    value = note.value.rstrip()
    match = _ETA_CREDIT.fullmatch(value)
    if match is None:
        return
    group = match.lastindex
    assert group is not None
    first, last = match.span(group)
    # What to write over each stretch of `value` that is not a name.
    rewrites = [(0, first, "ETA (")]
    names: list[str] = []
    at = first
    for between in _BETWEEN_PEOPLE.finditer(value, first, last):
        names.append(value[at : between.start()])
        rewrites.append((between.start(), between.end(), ", "))
        at = between.end()
    names.append(value[at:last])
    rewrites.append((last, len(value), ")"))
    # ETA people are credited who are not contributors to the publication,
    # but one word that is not a contributor is likely an organization, as in `ETA, MTA`.
    contributors = {name.casefold() for name in doc.contributors}
    if any(
        name.casefold() not in contributors
        and (len(name.split()) < 2 or "(" in name or ")" in name)
        for name in names
    ):
        return
    canonical = f"ETA ({', '.join(names)})"
    if value == canonical:
        return
    tail = plain_text(line)[note.mark_at + 1 :]
    start = note.mark_at + 1 + len(tail) - len(tail.lstrip())
    where = locate(line, start, start + len(value))
    fix: tuple[Edit, ...] = ()
    if where is not None and where.end - where.start == utf16_length(value):
        edits = [
            _credit_edge(line, start + begin, start + end, text)
            for begin, end, text in rewrites
            if value[begin:end] != text
        ]
        whole = tuple(edit for edit in edits if edit is not None)
        if len(whole) == len(edits):
            fix = whole
    doc.warn(
        Check.ETA_CREDIT_ORDER,
        "the {} line credits {}; write {}",
        Shown("Credit:"),
        Shown(value),
        Shown(canonical),
        marks=[None if where is None else Mark(where, fix=fix)],
        about=value,
    )


def is_title_note(note: Labelled) -> bool:
    """Whether `note` is a `Title:` line, under a table, saying what the table is."""
    return _written_as_a_label(note) and note.mark == ":" and note.label.casefold() == TITLE_LABEL


def is_reference_note(note: Labelled) -> bool:
    """Whether `note` is a `Reference:` line, under a chart, saying what to draw across it."""
    return (
        _written_as_a_label(note) and note.mark == ":" and note.label.casefold() == REFERENCE_LABEL
    )


def trimmed(line: list[Inline]) -> list[Inline]:
    """`line` without the spaces at its two ends, which are the line's and not its words'."""
    out = list(line)
    while out and isinstance(first := out[0], Text) and not first.text.strip():
        out.pop(0)
    while out and isinstance(last := out[-1], Text) and not last.text.strip():
        out.pop()
    if out and isinstance(first := out[0], Text):
        out[0] = sliced(first, len(first.text) - len(first.text.lstrip()))
    if out and isinstance(last := out[-1], Text):
        out[-1] = sliced(last, 0, len(last.text.rstrip()))
    return out


def key_line(field: Labelled) -> tuple[str, str] | None:
    """One `Key: value` line split in two, or `None` where the line is prose.

    The name is underlined and the colon ends it.
    That is the whole rule, and it is the document's rule rather than a guess
    about which runs of capitals read as a name:
    `Digging Out of a Very Deep Hole: Saving Billions on 125th Street`
    is a headline and `Barbara Russo-Lennon, "Subway spots` is a citation,
    and neither is underlined, which is all that has to be said about either.
    """
    # A colon and no bracket: `[Image Source]` is a figure's note, not a field.
    if not field.underlined or field.mark != ":" or field.bracketed:
        return None
    return field.label, field.value


def header_field(line: list[Inline]) -> str:
    """The header field `line` writes, or nothing where it writes none.

    The name only, without its value,
    so `SEO Description: ...` answers `SEO Description`.
    A line naming no recognized field answers nothing,
    which is what keeps a sentence holding a colon from being read as one.
    """
    found = key_line(labelled(line))
    if found is None:
        return ""
    key = found[0]
    return key if key in KNOWN_FIELDS else ""


# How much of a line a warning quotes back before it is just repeating the document.
CLIP = 60


def clipped(line: str) -> str:
    """A line short enough to quote in a warning, cut on a word where it has to be."""
    if len(line) <= CLIP:
        return line
    return line[:CLIP].rsplit(" ", 1)[0] + "..."


def _cell(cell: list[Block]) -> str:
    """What a table cell says, as a warning quotes it."""
    return " ".join(plain_text(b.content) for b in cell if isinstance(b, Paragraph)).strip()


def _headed(table: Table) -> Shown:
    """The table as a warning names it: by its first row, which is usually its header."""
    return Shown(clipped(" | ".join(_cell(cell) for cell in next(iter(table.rows), []))))


def source_name(source: list[Inline]) -> str:
    """The file a `Source:` line names, or nothing if it names no file.

    The value after the colon:
    a Drive chip's title where the line links the file, plain text where it was typed.
    `Source: TODO` is a note rather than a name.
    A URL, typed after the colon or linked as `[Image Source](<url>)`,
    names the file at the end of its path, if it ends in one.
    A name copied out of a URL keeps its percent-encoding,
    as in `Interior_of_a_Peter_Witt_streetcar_of_the_TTC%2C_showing_the_pay_upon_exit_system.jpg`,
    and is handed on still encoded, as a URL's is,
    for `image_filename` to keep the comma that `%2C` is.
    """
    value = labelled(source).value.strip()
    if unfinished(value):
        return ""
    if value.startswith(("http:", "https:", "//")):
        return url_filename(value)
    if value:
        return value
    href = source_href(source)
    return url_filename(href) if href else ""


def source_href(source: list[Inline]) -> str:
    """Where a source line links, if it links anywhere.

    Not where a link carried onto part of its label goes:
    that is the line above's, and `_check_label` reports it.
    """
    note = labelled(source)
    # Only a label that is all link is the source's link.
    label_ends = 0 if note.linked else note.mark_at
    at = 0
    for node in source:
        if isinstance(node, Text):
            at += len(node.text)
            if bool(node.href) and at > label_ends:
                return node.href
    return ""


def card_source(doc: Document) -> str:
    """The file the `Social Title Card:` line links, as text or as a Drive chip, if it links one."""
    written = doc.header_lines.get(SOCIAL_CARD)
    if written is None:
        return ""
    return next((href for line in written.lines if (href := source_href(list(line)))), "")


DRIVE_HOST = "drive.google.com"

LIVE_OWNERS = frozenset({"effective-transit-alliance", "kkysen"})
"""The GitHub accounts whose file pages a `Source:` line links are read as the file itself."""


def github_raw(href: str) -> str:
    """The raw URL of the file `href` links in one of our GitHub repos, or nothing.

    A release asset is its own download link, `releases/download/<tag>/<file>`
    or `releases/latest/download/<file>`, so it is kept as it is.
    A link to a repo, a directory, a release page, or anyone else's repo
    is a citation, not the file.
    """
    split = urlsplit(href)
    parts = [unquote(p) for p in split.path.split("/") if p]
    host = split.netloc.lower()
    github = host in ("github.com", "www.github.com")
    if (
        github
        and len(parts) >= 5
        and parts[2] == "releases"
        and (
            (parts[3] == "download" and len(parts) >= 6)
            or (parts[3:5] == ["latest", "download"] and len(parts) >= 6)
        )
    ):
        if parts[0].lower() not in LIVE_OWNERS:
            return ""
        path = "/".join(quote(p) for p in parts)
        return f"https://github.com/{path}"
    if host == "raw.githubusercontent.com" and len(parts) >= 4:
        owner, repo, rest = parts[0], parts[1], parts[2:]
    elif github and len(parts) >= 5 and parts[2] in ("blob", "raw"):
        owner, repo, rest = parts[0], parts[1], parts[3:]
    else:
        return ""
    if owner.lower() not in LIVE_OWNERS:
        return ""
    path = "/".join(quote(p) for p in [owner, repo, *rest])
    return f"https://raw.githubusercontent.com/{path}"


def video_title(link: list[Inline]) -> str:
    """What a `Video:` line's link calls the video, or nothing.

    A link pasted bare reads as its own URL, which is no name for anything.
    """
    text = plain_text(link).strip()
    if text.startswith(("http:", "https:", "//")) or names_nothing(text):
        return ""
    return text


def chip_when(chip: JsonObject) -> date | datetime | None:
    """When a date smart chip says, as the document shows it, or `None` where it has no timestamp.

    Docs keeps every chip as an instant in UTC, which is only sometimes what it means.
    A chip with no time is a day, kept as noon UTC on it, so it is that `date`.
    A chip with a time and a time zone is an instant,
    shown as the day and time in that zone, so it is a `datetime` in that zone:
    `Dec 7, 2026 11:59 PM EST` is kept as 04:59 UTC on December 8.
    A chip with a time and no time zone names no instant:
    the time it shows is kept as if it were UTC, so it is that time, with no zone.
    """
    props = chip.get("dateElementProperties", {})
    try:
        # Docs writes the `Z` form, which `fromisoformat` has read since 3.11.
        moment = datetime.fromisoformat(json_str(props.get("timestamp", "")))
    except ValueError:
        return None
    if props.get("timeFormat") == "TIME_FORMAT_DISABLED":
        return moment.date()
    zone = json_str(props.get("timeZoneId") or "")
    try:
        return moment.astimezone(ZoneInfo(zone)) if zone else moment.replace(tzinfo=None)
    except ZoneInfoNotFoundError:
        # A zone this machine has no rules for: the time as Docs keeps it, saying so.
        return moment.astimezone(UTC)


def date_text(chip: JsonObject) -> str:
    """A date smart chip's day as the document shows it, e.g. `Aug 19, 2026`.

    Its day where it says it, which for a time in a time zone is that zone's:
    the day in UTC is the next one for a time late in the evening in New York.
    What the timestamp says, where it is not one.
    """
    when = chip_when(chip)
    if when is None:
        return json_str(chip.get("dateElementProperties", {}).get("timestamp", ""))
    # `.day` avoids the zero padding Docs does not show.
    return f"{when:%b} {when.day}, {when.year}"


def element_text(el: JsonObject) -> str:
    """The text an inline element contributes, smart chips included.

    Reading only `textRun` loses every chip.
    In the real publication that emptied `Project Manager:` and all three date fields,
    and dropped the first name from `Public Contributors:`,
    leaving it starting with a comma.
    """
    if "textRun" in el:
        # A soft break is a line break, so it reads as one here too.
        return json_str(el["textRun"].get("content", "")).replace(SOFT_BREAK, "\n")
    if "person" in el:
        props = el["person"].get("personProperties", {})
        return json_str(props.get("name") or props.get("email", ""))
    if "dateElement" in el:
        return date_text(el["dateElement"])
    if "richLink" in el:
        return json_str(el["richLink"].get("richLinkProperties", {}).get("title", ""))
    return ""


def strip_leading_space(blocks: list[Block]) -> list[Block]:
    """Drop the space Docs puts after a footnote's marker.

    It separates the marker from the text in the document
    rather than being part of what the note says,
    and left in it doubles the space after the number.
    """
    for block in blocks:
        if not isinstance(block, Paragraph) or not block.content:
            break
        first = block.content[0]
        if isinstance(first, Text):
            block.content[0] = sliced(first, len(first.text) - len(first.text.lstrip()))
        break
    return blocks


def split_lines(content: list[Inline]) -> list[list[Inline]]:
    """Break inline content at soft line breaks."""
    lines: list[list[Inline]] = [[]]
    for node in content:
        if isinstance(node, LineBreak):
            lines.append([])
        else:
            lines[-1].append(node)
    return lines


def _normalized(text: str) -> str:
    """A section name as written, for matching a reference to it.

    Case and spacing vary between the heading and the sentence referring to it;
    anything more forgiving starts matching prose."""
    return " ".join(text.split()).casefold()


def cross_references(
    content: list[Inline], anchors: dict[str, str], heading_ids: Mapping[str, str] | None = None
) -> list[Inline]:
    """Turn italicized names of `anchors` into links to them.

    The way ETA has linked a section, before Docs' own links to a heading were read,
    and still the only way to link a chart, which Docs cannot.
    `heading_ids` has the id Docs links to each section with, by anchor,
    which is kept on the link for `checks.py` to suggest linking it that way instead.

    Matching is on the whole italic run, not on each styled piece of one,
    so a section name with a bold word in it still resolves.
    The italics come off: they stood in for the link, and now there is one.
    """
    if not anchors:
        return content
    out: list[Inline] = []
    run: list[Text] = []

    def flush() -> None:
        anchor = anchors.get(_normalized("".join(t.text for t in run)))
        if anchor is None:
            out.extend(run)
        else:
            heading_id = (heading_ids or {}).get(anchor, "")
            href = f"#{quote(anchor)}"
            out.extend(
                replace(t, italic=False, href=href, italic_heading_id=heading_id) for t in run
            )
        run.clear()

    for node in content:
        if isinstance(node, Text) and node.italic and node.href is None:
            run.append(node)
            continue
        flush()
        out.append(node)
    flush()
    return out


def joined(first: Text, second: Text) -> Text | None:
    """`first` and `second` as one run, if they differ only in their text and where it is.

    Docs splits a run at the edges of past edits, though nothing about its style
    or its link changes there, and each piece of a link would otherwise be a link of its own,
    with a source number of its own.

    Where both say where they are, the second has to start where the first ends,
    so that the joined location is exactly the joined text's.
    """
    if first.written_href != second.written_href:
        return None
    a, b = first.location, second.location
    if replace(first, text=second.text) != second:
        return None
    if a is None or b is None:
        location = None
        if a is not b:
            return None
    else:
        if (a.tab_id, a.segment_id, a.end) != (b.tab_id, b.segment_id, b.start):
            return None
        location = replace(a, end=b.end)
    return replace(first, text=first.text + second.text, location=location)


def with_bullets(content: list[Inline]) -> list[Inline]:
    """`content` with each subway route in brackets as its bullet, however Docs splits it up,
    in the style of the route's own first letter,
    and a space between two with none in the document, so they read `N Q R W`.

    None in a `Source:` line or another naming a file, which is an address rather than prose,
    or in a smart chip, whose text is not the document's.
    """
    out: list[Inline] = []
    for number, line in enumerate(split_lines(content)):
        if number:
            out.append(LineBreak())
        note = labelled(line)
        if is_source_note(note) or is_asset_note(note):
            out.extend(line)
            continue
        for typed, nodes in groupby(line, lambda n: isinstance(n, Text) and not n.smart_chip):
            run = list(nodes)
            out.extend(_bulleted([n for n in run if isinstance(n, Text)]) if typed else run)
    return out


def _bulleted(runs: list[Text]) -> list[Text]:
    """`with_bullets` for a stretch of text."""
    text = "".join(run.text for run in runs)
    found = list(bracketed_routes(text))
    if not found:
        return runs
    out: list[Text] = []
    done = 0
    for start, end, route in found:
        out += _between(runs, done, start)
        (first,) = _between(runs, start + 1, start + 2)
        if out and out[-1].bullet and done == start:
            out.append(replace(first, text=" ", location=locate([*runs], start, start)))
        where = locate([*runs], start, end)
        out.append(replace(first, text=BULLETS[route].spoken, bullet=route, location=where))
        done = end
    return out + _between(runs, done, len(text))


def _between(runs: list[Text], start: int, end: int) -> list[Text]:
    """The pieces of `runs` that write `start:end` of their joined text."""
    out: list[Text] = []
    offset = 0
    for run in runs:
        first = max(start - offset, 0)
        last = min(end - offset, len(run.text))
        if first < last:
            out.append(sliced(run, first, last))
        offset += len(run.text)
    return out


def plain_with_bullets(para: JsonObject) -> str:
    """`plain`, with each subway route in brackets as its bullet says it."""
    return plain_text(with_bullets([Text(plain(para))]))


def plain(para: JsonObject) -> str:
    """The paragraph's text with styling dropped, for matching conventions."""
    return "".join(element_text(el) for el in para.get("elements", [])).strip()


def _shade(cell_style: JsonObject) -> str:
    """The color a table cell is shaded, as `#cc0000`,
    or nothing for one that is transparent or white, which look the same on the page.

    Docs writes a transparent background with no color in it,
    and leaves out each channel of a color that is 0, as it leaves out every zero."""
    color: JsonObject = cell_style.get("backgroundColor", {}).get("color", {})
    if "rgbColor" not in color:
        return ""
    channels = [color["rgbColor"].get(name, 0) for name in ("red", "green", "blue")]
    shade = "#" + "".join(f"{round(channel * 255):02x}" for channel in channels)
    return "" if shade == "#ffffff" else shade


def style_of(para: JsonObject) -> str:
    return json_str(para.get("paragraphStyle", {}).get("namedStyleType", "NORMAL_TEXT"))


def has_image(para: JsonObject) -> bool:
    return any("inlineObjectElement" in el for el in para.get("elements", []))


def _charted_below(content: list[JsonObject]) -> bool:
    """Whether `content`, what follows a table, says to draw the table as a chart:
    whether it starts with a `Chart:` line, but for the blank ones
    and the `Title:` and `Reference:` ones that may come before it."""
    for item in content:
        para = item.get("paragraph")
        if para is None or has_image(para):
            return False
        text = plain(para)
        # Not `inlines`, which warns about what it reads, and is read once.
        note = labelled([Text(text, underline=underlines(para))])
        if is_chart_note(note):
            return True
        if text and not is_title_note(note) and not is_reference_note(note):
            return False
    return False


def underlines(para: JsonObject) -> bool:
    """Whether any run of `para` is underlined, which a field's name has to be."""
    return any(
        el.get("textRun", {}).get("textStyle", {}).get("underline")
        for el in para.get("elements", [])
    )


@dataclass(frozen=True)
class _ChartWarning:
    """A warning about a chart linked from Sheets: why it is published as Docs' picture of it,
    or how what is drawn of it may differ from that picture."""

    object_id: str
    check: Check
    template: str
    """What the warning says, with `{}` first for the picture's name."""

    values: tuple[Part, ...]
    where: Location | None


class Parser:
    def __init__(
        self,
        doc_json: JsonObject,
        pixels: Mapping[str, str] | None = None,
        drive_names: Mapping[str, str] | None = None,
    ) -> None:
        self.json = doc_json
        self.drive_names: Mapping[str, str] = drive_names or {}
        """What each linked Drive file is called, by its id, where it is known: see `parse`."""
        self.pixels: Mapping[str, str] = pixels or {}
        """The hash of each picture's pixels, by object id, where it is known: see `parse`."""
        self.tab_id = str(doc_json.get("tabId", ""))
        self.segment: str | None = None
        """The footnote being read, or `None` while the body is."""
        self.inline_objects: JsonObject = doc_json.get("inlineObjects", {})
        self.linked_charts: JsonObject = doc_json.get(LINKED_CHARTS, {})
        self._chart_warnings: list[_ChartWarning] = []
        """What to warn about the linked charts, once the pictures are named."""
        self.lists: JsonObject = doc_json.get("lists", {})
        self.footnote_defs: JsonObject = doc_json.get("footnotes", {})
        self.doc = Document()
        self.anchors = AnchorAllocator()
        self._heading_anchors: dict[str, str] = {}
        self._heading_ids: dict[str, str] = {}
        """The anchor of each heading, by the id Docs links to it with."""
        self._anchor_heading_ids: dict[str, str] = {}
        """The same the other way: the id of each heading, by its anchor."""
        self._broken_links: list[tuple[JsonObject, str, Location | None]] = []
        """Each link to a place in the document that is not a published heading, with its text."""
        self._references: dict[str, list[FootnoteRef]] = {}
        # Warning positions whose image names are settled after the last source line.
        self._label_images: dict[int, Figure] = {}
        self._source_names: dict[str, str] = {}
        self._chart_tables: dict[str, Table] = {}
        """The numbers of each chart linked from Sheets that is drawn, by its object id."""
        self._chart_titles: dict[str, str] = {}
        """The title Sheets gives each chart the document links from it, by its object id."""
        self._has_social_card = False
        """Whether a `Social Title Card:` field had its picture under it."""

    def location(self, element: JsonObject) -> Location | None:
        """Where a structural or inline element of the response is, if it says.

        Docs leaves out an index that is 0, as it leaves out every zero,
        so a footnote's first element has an end and no start.
        A response with no indices at all is one written by hand, for a test.
        """
        if "endIndex" not in element:
            return None
        return Location(
            tab_id=self.tab_id,
            segment_id=self.segment,
            start=int(element.get("startIndex", 0)),
            end=int(element["endIndex"]),
        )

    def paragraph_location(self, para: JsonObject) -> Location | None:
        """Where a paragraph is, from its elements, for where only the paragraph is at hand."""
        elements: list[JsonObject] = para.get("elements", [])
        if not elements:
            return None
        first = self.location(elements[0])
        last = self.location(elements[-1])
        return None if first is None or last is None else first.through(last)

    def tab_start(self) -> Location | None:
        """The tab's first paragraph, for a warning about the whole tab.

        A stretch rather than the point at its start, so a comment has something to hang on."""
        for item in self.json.get("body", {}).get("content", []):
            if "paragraph" in item:
                return self.location(item)
        return None

    # ---- inline ------------------------------------------------------

    def inlines(self, para: JsonObject) -> list[Inline]:
        """What `para` says, with each subway route in brackets as its bullet."""
        return cross_references(
            with_bullets(self._typed(para)), self._heading_anchors, self._anchor_heading_ids
        )

    def _typed(self, para: JsonObject) -> list[Inline]:
        """What `para` says as it is typed, which is how a header field is read."""
        out: list[Inline] = []
        after_run = False
        """Whether the last element was a `textRun`: a smart chip is one unit of the document,
        and never part of the text beside it."""
        for el in para.get("elements", []):
            where = self.location(el)
            if "textRun" in el:
                pieces = self._text_run(el["textRun"], where)
                if after_run and out and pieces:
                    last, first = out[-1], pieces[0]
                    if isinstance(last, Text) and isinstance(first, Text):
                        both = joined(last, first)
                        if both is not None:
                            out[-1] = both
                            del pieces[0]
                out.extend(pieces)
                after_run = True
                continue
            after_run = False
            if "footnoteReference" in el:
                out.append(self._footnote_ref(el["footnoteReference"], where))
            elif "inlineObjectElement" in el:
                image = self._image(el["inlineObjectElement"], where)
                if image is not None:
                    out.append(image)
            elif "person" in el:
                out.append(self._person(el["person"], where))
            elif "dateElement" in el:
                out.append(self._date(el["dateElement"], where))
            elif "richLink" in el:
                out.append(self._rich_link(el["richLink"], where))
            elif not (IGNORED_ELEMENTS & el.keys()):
                kinds = sorted(k for k in el if k not in ("startIndex", "endIndex"))
                self.doc.warn(
                    Check.UNHANDLED_ELEMENT,
                    "unhandled document element {}, dropped",
                    Shown(", ".join(kinds)),
                    marks=[where],
                    about=", ".join(kinds),
                )
        self._soft_breaks(para)
        # A soft break at either end is spacing rather than part of what the paragraph says,
        # and renders as a stray line break with nothing on one side of it.
        while out and isinstance(out[0], LineBreak):
            out.pop(0)
        while out and isinstance(out[-1], LineBreak):
            out.pop()
        return out

    def _soft_breaks(self, para: JsonObject) -> None:
        """Warn about a paragraph broken with Shift+Enter rather than Enter.

        Docs draws the two almost the same and stores them differently:
        Enter starts another paragraph, Shift+Enter writes a vertical tab
        inside this one. Nothing on the page says which is which,
        so nobody finds out until something reads the two lines as one,
        which is how this brief's `Short:` and `SEO Description:`
        went unpublished for sharing a paragraph.

        Both spellings still publish: the line break is emitted where it was written.
        The warning is that the document does not mean what it looks like it means.
        """
        text = "".join(el.get("textRun", {}).get("content", "") for el in para.get("elements", []))
        if SOFT_BREAK not in text:
            return
        lines = [line.strip() for line in text.strip().split(SOFT_BREAK)]
        written = [line for line in lines if line]
        marks = [self._unbroken(para)]
        if len(written) < 2:
            # Nothing on one side of it, so it is blank space rather than a break
            # between two things, and it is dropped rather than published.
            self.doc.warn(
                Check.SHIFT_ENTER_BLANK_SPACE,
                "a paragraph has a stray {} standing in for blank space; "
                "it is dropped, and a paragraph's spacing belongs in its style: {}",
                Shown("Shift+Enter"),
                Shown(clipped(written[0]) if written else ""),
                marks=marks,
                about=clipped(written[0]) if written else "",
            )
            return
        self.doc.warn(
            Check.SHIFT_ENTER_BETWEEN_LINES,
            "a paragraph is broken with {} rather than {}, "
            "so lines that look separate are one paragraph; give each line its own:{}",
            Shown("Shift+Enter"),
            Shown("Enter"),
            Listed(*((Shown(clipped(line)),) for line in written)),
            marks=marks,
            about=clipped(written[0]),
        )

    def _unbroken(self, para: JsonObject) -> Mark | None:
        """The paragraph, with its Shift+Enters made what they stand in for.

        One after a line with something on it, and before another, is a paragraph
        break, and is replaced with one; any other, at either end or after another,
        is blank space, and is deleted, as the paragraph's spacing belongs in its style.
        No fix where a run has no indices, since then not every break can be found.
        """
        where = self.paragraph_location(para)
        if where is None:
            return None
        breaks: list[Location] = []
        lines: list[str] = [""]
        for el in para.get("elements", []):
            # Text runs only, as the warning reads the lines.
            content = json_str(el.get("textRun", {}).get("content", ""))
            if SOFT_BREAK not in content:
                lines[-1] += content
                continue
            run = self.location(el)
            if run is None:
                return Mark(where)
            for i, character in enumerate(content):
                if character == SOFT_BREAK:
                    breaks.append(run.part(content, i, i + 1))
                    lines.append("")
                else:
                    lines[-1] += character
        fix: list[Edit] = []
        for n, location in enumerate(breaks):
            # Something on the line before it, and on some line after.
            between = bool(lines[n].strip()) and any(line.strip() for line in lines[n + 1 :])
            fix.append(Replace(location, "\n" if between else ""))
        return Mark(where, fix=tuple(fix))

    def _link_chart_titles(self) -> None:
        """Link each italicized chart title to the chart, as a section name is to its section.

        Once the images are named, since a chart's name is its figure's id,
        and its `Title:` line can come long after a reference to it.
        A section by the same name has been linked by now, and keeps the link.
        """
        titles = self._image_titles()
        anchors: dict[str, str] = {}
        for figure in self.doc.figures:
            title = titles.get(figure.image.object_id, "")
            if title:
                anchors.setdefault(_normalized(title), figure.image.filename)
        for content, _ in self.doc.text_runs():
            content[:] = cross_references(content, anchors)

    def _person(self, chip: JsonObject, where: Location | None = None) -> Text:
        """A person smart chip renders as the person's name.

        The chip also carries their email address:
        contact information the document happens to hold rather than something
        the publication says, so it is not emitted.
        """
        props = chip.get("personProperties", {})
        return Text(
            text=props.get("name") or props.get("email", ""), location=where, smart_chip=True
        )

    def _date(self, chip: JsonObject, where: Location | None = None) -> Text:
        """A date smart chip renders the way the document shows it."""
        text = date_text(chip)
        if not text:
            self.doc.warn(
                Check.DATE_CHIP_WITHOUT_DATE,
                "a date chip carries no timestamp; dropped",
                marks=[where],
            )
        return Text(text=text, location=where, when=chip_when(chip), smart_chip=True)

    def _href(
        self, url: str | None, where: Location | None = None, chip: bool = False
    ) -> str | None:
        """A link as the tree holds it: the page it is of, not the capture of it.

        A `web.archive.org` URL typed into the document is a source already
        archived, so the wrapping comes off here and the capture it named is
        recorded as the one that source has. Doing it at the door means every
        output, the record, and the numbering all see one URL for one page,
        however the document happened to write it.
        """
        if url is None:
            return None
        if is_archive_today(url):
            return self._archive_today(url, where, chip)
        original, archived = unwrap_snapshot(url)
        if archived is not None:
            # Keyed by the document, which is what was captured: one PDF cited
            # at fifteen of its pages is one entry in the record.
            self.doc.archives.setdefault(document_url(original), archived)
        return original

    def _archive_today(self, url: str, where: Location | None, chip: bool) -> str:
        """An archive.today capture, cited as the page it captured where the link says which.

        That page is then archived on the Wayback Machine, as any source is,
        which dates its captures where archive.today's short links don't.
        A short link is cited as it is, as its own archived copy, undated.
        Either way it's warned about, so the document can cite the page itself.
        Where the link says which page, linking it is the fix, except on a chip,
        which links the file it is a chip of and cannot be pointed elsewhere.
        """
        original = archive_today_original(url)
        if original is None:
            self.doc.warn(
                Check.ARCHIVE_TODAY_SHORT_LINK,
                "{} is an archive.today link, which is undated; "
                "link the page itself instead, archived on {}",
                Shown(url),
                Shown("web.archive.org"),
                marks=[where],
                about=url,
            )
            return url
        relinked = None if where is None or chip else Mark(where, fix=(Link(where, original),))
        self.doc.warn(
            Check.ARCHIVE_TODAY_LINK,
            "{} is an archive.today link; link the page itself, {}, instead, archived on {}",
            Shown(url),
            Shown(original),
            Shown("web.archive.org"),
            marks=[relinked or where],
            about=url,
        )
        return original

    def _rich_link(self, chip: JsonObject, where: Location | None = None) -> Text:
        """A linked Drive file, which is how `Source:` lines name an asset."""
        props = chip.get("richLinkProperties", {})
        return Text(
            text=props.get("title", ""),
            href=self._href(props.get("uri"), where, chip=True),
            location=where,
            smart_chip=True,
        )

    def _heading_href(self, link: JsonObject) -> str | None:
        """Where a link Docs made to a heading in this tab goes, if the heading is published."""
        heading = link.get("heading", {})
        if heading.get("tabId", self.tab_id) != self.tab_id:
            return None
        # `headingId` is how Docs says it of a document with a single tab.
        anchor = self._heading_ids.get(heading.get("id") or link.get("headingId", ""))
        return None if anchor is None else f"#{quote(anchor)}"

    def _warn_of_broken_links(self) -> None:
        """Warn of each link into the document that goes nowhere, published as plain text."""
        whole: list[tuple[JsonObject, str, Location | None]] = []
        for link, text, where in self._broken_links:
            if whole and where is not None:
                before, start, last = whole[-1]
                # Docs splits one link into several runs at the edges of past edits.
                if before == link and last is not None and last.end == where.start:
                    whole[-1] = (link, start + text, last.through(where))
                    continue
            whole.append((link, text, where))
        for _, text, where in whole:
            self.doc.warn(
                Check.LINK_TO_NO_SECTION,
                "{} links to a place in the document that is not a heading of this publication, "
                "so it is published without the link; link it to a heading again",
                Shown(clipped(text)),
                marks=[where],
                about=clipped(text),
            )

    def _text_run(self, run: JsonObject, where: Location | None = None) -> list[Inline]:
        """One run, split at any soft line breaks it contains."""
        content = run.get("content", "")
        text = content
        # A trailing newline is paragraph structure, not content.
        if text.endswith("\n"):
            text = text[:-1]
        if not text:
            return []
        style = run.get("textStyle", {})
        offset = style.get("baselineOffset")

        link: JsonObject = style.get("link", {})
        written = link.get("url")
        section = self._heading_href(link) if link and written is None else None
        if link and written is None and section is None and text.strip():
            self._broken_links.append((link, text, where))

        def styled(part: str, at: int) -> Text:
            located = None if where is None else where.part(content, at, at + len(part))
            href = section or self._href(written, located)
            return Text(
                text=part,
                bold=bool(style.get("bold")),
                italic=bool(style.get("italic")),
                underline=bool(style.get("underline")) and "link" not in style,
                strike=bool(style.get("strikethrough")),
                color=None if "link" in style else text_color(style),
                sup=offset == "SUPERSCRIPT",
                sub=offset == "SUBSCRIPT",
                href=href,
                written_href=None if href == written else written,
                location=located,
            )

        out: list[Inline] = []
        at = 0
        for n, part in enumerate(text.split(SOFT_BREAK)):
            if n:
                out.append(LineBreak())
            if part:
                out.append(styled(part, at))
            at += len(part) + len(SOFT_BREAK)
        return out

    def _footnote_ref(self, ref: JsonObject, where: Location | None = None) -> FootnoteRef:
        fid = ref["footnoteId"]
        # Numbered in document order,
        # so a reference and its definition cannot disagree the way hand-written ones did.
        refs = self._references.setdefault(fid, [])
        node = FootnoteRef(fid, refs[0].number if refs else len(self._references), where)
        refs.append(node)
        return node

    def _image(self, ioe: JsonObject, where: Location | None = None) -> Image | None:
        object_id = ioe.get("inlineObjectId", "")
        embedded = (
            self.inline_objects.get(object_id, {})
            .get("inlineObjectProperties", {})
            .get("embeddedObject", {})
        )
        if "imageProperties" not in embedded:
            self.doc.warn(
                Check.OBJECT_NOT_A_PICTURE,
                "inline object {} is not a picture (a drawing or chart, perhaps), "
                "so it is missing from every output; replace it with an image",
                Shown(object_id),
                marks=[where],
                about=object_id,
            )
            return None
        image_props = embedded["imageProperties"]
        # `contentUri` says where to fetch this image, not whether it is one:
        # a saved response has none, since they expire and are dropped rather
        # than committed, and everything but the download still works.
        uri = image_props.get("contentUri")
        crop = self._crop(object_id, image_props.get("cropProperties", {}), where)
        image = Image(
            object_id=object_id,
            filename=image_filename(object_id, crop_key=crop.key),
            alt=embedded.get("description") or embedded.get("title") or "",
            source_uri=uri,
            crop=crop,
            location=where,
        )
        if chart_reference(embedded) is None:
            return image
        return self._linked_chart(
            replace(image, linked_chart=True), embedded.get("description") or "", where
        )

    def _linked_chart(self, image: Image, written: str, where: Location | None) -> Image:
        """`image`, a chart linked from Sheets, drawn from what the fetch recorded of it,
        or the picture Docs has of it, warning why, where it cannot be drawn.

        `written` is the alt text the writer gave it in Docs: its `description` alone,
        since Docs titles a linked chart "Chart", which says nothing of it.
        Warned once the images are named, by the name the picture is published under.
        """
        saved = self.linked_charts.get(image.object_id)
        if saved is None:
            self._chart_warnings.append(
                _ChartWarning(
                    image.object_id,
                    Check.LINKED_CHART_UNSAVED,
                    "the chart {} is linked from Sheets, but nothing was saved of it "
                    "to draw it from, so the picture Docs has of it is published; "
                    "build it online to read the chart",
                    (),
                    where,
                )
            )
            return image
        try:
            chart = saved_chart(saved)
        except ValueError as e:
            # A record that is not the shape `read_chart` writes cannot be drawn from.
            self._chart_warnings.append(
                _ChartWarning(
                    image.object_id,
                    Check.LINKED_CHART_UNREAD,
                    "the chart {} could not be read from Sheets, "
                    "so the picture Docs has of it is published: {}",
                    (f"the record saved of it is damaged: {e}",),
                    where,
                )
            )
            return image
        if chart["failed"]:
            self._chart_warnings.append(
                _ChartWarning(
                    image.object_id,
                    Check.LINKED_CHART_UNREAD,
                    "the chart {} could not be read from Sheets, "
                    "so the picture Docs has of it is published: {}",
                    (chart["failed"],),
                    where,
                )
            )
            return image
        # Its name whether or not it can be drawn: a picture Docs has of it is still this chart.
        self._chart_titles[image.object_id] = chart["title"]
        try:
            plot = linked_plot(chart)
        except Unplottable as e:
            self._chart_warnings.append(
                _ChartWarning(
                    image.object_id,
                    Check.LINKED_CHART_NOT_DRAWN,
                    f"the chart {{}} from Sheets cannot be drawn, "
                    f"so the picture Docs has of it is published: {e.template}",
                    e.values,
                    where,
                )
            )
            return image
        if chart["exportFailed"]:
            self._chart_warnings.append(
                _ChartWarning(
                    image.object_id,
                    Check.LINKED_CHART_NAMED_BY_CELLS,
                    "the chart {} from Sheets is drawn with each series named by its cells, "
                    "which may not be the names its legend has, since the spreadsheet's export {}",
                    (chart["exportFailed"],),
                    where,
                )
            )
        if not plot.title:
            self._chart_warnings.append(
                _ChartWarning(
                    image.object_id,
                    Check.LINKED_CHART_UNTITLED,
                    "the chart {} from Sheets has no title, so it is drawn without one; "
                    "set the chart's title in Sheets",
                    (),
                    where,
                )
            )
        table = linked_table(chart, plot)
        for paragraph in (b for row in table.rows for cell in row for b in cell):
            if isinstance(paragraph, Paragraph):
                paragraph.content = with_bullets(paragraph.content)
        self._chart_tables[image.object_id] = table
        # The writer's own alt text wins where Docs has it, as for any picture.
        return replace(image, alt=written or plot.description, source_uri=None, plot=plot)

    # Where a Drive link keeps the file id, in either shape Docs produces.
    DRIVE_PATH = "/file/d/"
    DRIVE_QUERY = "id"

    @classmethod
    def _drive_id(cls, uri: str) -> str:
        """The Drive file id a link names, or nothing where it names none."""
        split = urlsplit(uri)
        _, found, rest = split.path.partition(cls.DRIVE_PATH)
        if found:
            return rest.partition("/")[0]
        ids = parse_qs(split.query).get(cls.DRIVE_QUERY, [])
        return ids[0] if ids else ""

    def _vector(self, para: JsonObject) -> Vector | None:
        """The vector original a `SVG:` line links, if it links one.

        Any link counts: a Drive file, or a URL anywhere else.
        Whether it really is an SVG is settled when it is downloaded,
        except for a Drive chip, which says its type itself.
        `SVG: TODO` is a note, with nothing to publish for it.
        """
        for el in para.get("elements", []):
            props = el.get("richLink", {}).get("richLinkProperties", {})
            uri = props.get("uri", "")
            title = props.get("title", "")
            if uri and "image/svg" not in props.get("mimeType", ""):
                self.doc.warn(
                    Check.SVG_LINE_NOT_SVG,
                    "the {} line links {}, which is not an SVG; the raster is used",
                    Shown("SVG:"),
                    Shown(title or uri),
                    marks=[self.location(el)],
                    about=title or uri,
                )
                return None
            if not uri:
                run = el.get("textRun", {})
                uri = run.get("textStyle", {}).get("link", {}).get("url", "")
                title = run.get("content", "").strip()
            if not uri:
                continue
            return self._linked_vector(uri, title)
        return None

    def _linked_vector(self, uri: str, title: str = "") -> Vector:
        """The vector original at `uri`, called `title`, or by its address where it has none."""
        file_id = self._drive_id(uri)
        # What tells two Drive files with one name apart.
        apart = ""
        if not title or title == uri:
            # Still percent-encoded, as `url_filename` leaves a name,
            # for `image_filename` to keep what the URL encoded.
            # A Drive link names no file, since every one ends in `view`: Drive does.
            split = urlsplit(uri)
            if split.hostname == DRIVE_HOST:
                title = self.drive_names.get(file_id, "")
                if list(self.drive_names.values()).count(title) > 1:
                    apart = file_id
            else:
                title = split.path.rpartition("/")[2]
        return Vector(
            file_id=file_id,
            # The linked file's name names the picture,
            # the same as a `Source:` line does.
            # No crop's key: the crop is applied to pixels.
            filename=image_filename(file_id or uri, extension=".svg", crop_key=apart, name=title),
            title=title,
            uri=uri,
        )

    def _crop(self, object_id: str, props: JsonObject, where: Location | None = None) -> Crop:
        """How much of the image the document trims from each side.

        Docs stores tiny negative offsets for an edge that is not trimmed,
        so the values are clamped rather than trusted.
        """
        if props.get("angle"):
            self.doc.warn(
                Check.IMAGE_ROTATED,
                "image {} is rotated in the document; the rotation is not applied",
                Shown(object_id),
                marks=[where],
                about=object_id,
            )

        def side(name: str) -> float:
            return max(0.0, min(1.0, float(props.get(name, 0.0) or 0.0)))

        return Crop(
            left=side("offsetLeft"),
            right=side("offsetRight"),
            top=side("offsetTop"),
            bottom=side("offsetBottom"),
        )

    # ---- lists -------------------------------------------------------

    def _list_kind(self, list_id: str, level: int) -> ListKind:
        levels = self.lists.get(list_id, {}).get("listProperties", {}).get("nestingLevels", [])
        glyph = levels[level] if level < len(levels) else {}
        numbered = glyph.get("glyphType") not in (None, "GLYPH_TYPE_UNSPECIFIED")
        return ListKind.NUMBER if numbered else ListKind.BULLET

    def _consume_list(self, content: list[JsonObject], start: int) -> tuple[List, int]:
        """Absorb the run of consecutive bulleted paragraphs starting at `start`.

        Docs gives each paragraph a flat `nestingLevel` rather than nesting them,
        so the tree is rebuilt here with a stack of sibling lists.
        """
        list_id = content[start]["paragraph"]["bullet"].get("listId", "")
        root: list[ListItem] = []
        stack: list[list[ListItem]] = [root]

        i = start
        while i < len(content):
            para = content[i].get("paragraph")
            if para is None or "bullet" not in para:
                break
            if para["bullet"].get("listId", "") != list_id:
                break

            level = para["bullet"].get("nestingLevel", 0)
            while len(stack) > level + 1:
                stack.pop()
            while len(stack) < level + 1:
                siblings = stack[-1]
                if not siblings:
                    # Docs permits an indented item with no item above it.
                    siblings.append(ListItem())
                stack.append(siblings[-1].children)
            inlines = self.inlines(para)
            self._label_links(inlines)
            stack[-1].append(ListItem(content=inlines, location=self.location(content[i])))
            i += 1

        first = self.location(content[start])
        last = self.location(content[i - 1])
        where = None if first is None or last is None else first.through(last)
        return List(kind=self._list_kind(list_id, 0), items=root, location=where), i

    # ---- blocks ------------------------------------------------------

    def blocks(self, content: list[JsonObject]) -> list[Block]:
        out: list[Block] = []
        # 1 while the paragraph directly after a figure is still unclaimed.
        caption_slot = 0
        # The embed whose `Captions:` the indented lines that follow belong to.
        captioning: Embed | None = None

        i = 0
        while i < len(content):
            item = content[i]

            if "table" in item:
                caption_slot = 0
                i += 1
                charted = _charted_below(content[i:])
                out.append(self.table(item["table"], self.location(item), charted=charted))
                continue

            para = item.get("paragraph")
            if para is None:
                i += 1
                continue

            if "bullet" in para:
                caption_slot = 0
                captioning = None
                node, i = self._consume_list(content, i)
                out.append(node)
                continue

            i += 1
            style = style_of(para)
            text = plain(para)

            if not text and not has_image(para):
                caption_slot = 0
                continue

            if captioning is not None and captioning.captions is not None:
                if indented(para):
                    lines = split_lines(self.inlines(para))
                    captioning.captions += self._cues(
                        (plain_text(line), span(line)) for line in lines
                    )
                    continue
                captioning = None

            if style in HEADING_LEVELS and not text and has_image(para):
                # An image inserted while a heading style was still active.
                # Treating it as a heading yields an empty one
                # whose anchor is a published URL, and buries the image inside it.
                where = self.location(item)
                self.doc.warn(
                    Check.IMAGE_STYLED_AS_HEADING,
                    "an image is styled as a {}; treating it as a figure. "
                    "Set that paragraph to {} in the doc.",
                    Shown("Heading"),
                    Shown("Normal text"),
                    marks=[
                        None
                        if where is None
                        else Mark(where, fix=(ParagraphStyle(where, "NORMAL_TEXT"),))
                    ],
                )
                style = "NORMAL_TEXT"

            if style in HEADING_LEVELS:
                caption_slot = 0
                out.append(
                    Heading(
                        level=HEADING_LEVELS[style],
                        anchor=self.anchors.allocate(plain_with_bullets(para)),
                        content=self.inlines(para),
                        location=self.location(item),
                    )
                )
                continue

            if unfinished(text):
                self.doc.warn(
                    Check.UNFINISHED_TEXT,
                    "unfinished text in the document: {}",
                    Shown(text[:80]),
                    marks=[self.location(item)],
                    about=clipped(text),
                )

            # Read once, here: what a line is depends on how it is styled,
            # and parsing a paragraph twice says everything it has to say twice.
            inlines = self.inlines(para)
            note = labelled(inlines)
            first_warning = len(self.doc.warnings)
            self._label_links(inlines)
            links = range(first_warning, len(self.doc.warnings))
            written = plain_text(inlines)
            for start, end in bracketed(inlines):
                self.doc.warn(
                    Check.UNFINISHED_TEXT,
                    "unfinished text in the document: {}",
                    Shown(written[start:end][:80]),
                    marks=[locate(inlines, start, end)],
                    about=clipped(written[start:end]),
                )

            above = out[-1] if out else None
            if (
                self.doc.board is not None
                and isinstance(above, Heading | SpokenComment)
                and any(is_comment_note(labelled(line)) for line in split_lines(inlines))
            ):
                if isinstance(above, Heading):
                    above = SpokenComment(topic=above.content, location=self.location(item))
                    out.append(above)
                for line in split_lines(inlines):
                    if plain_text(line).strip():
                        self._comment_line(above, line, labelled(line))
                continue

            if is_source_note(note) or is_asset_note(note):
                self._check_label(inlines, note)
                last = out[-1] if out else None
                if isinstance(last, Figure):
                    # A source line after a figure sits between the image and
                    # its caption, so it belongs to the figure above it.
                    source = unmarked(inlines)
                    if last.caption or last.credit:
                        where = self.location(item) if i < len(content) else None
                        last.late_assets.append(
                            (inlines, where if style == "NORMAL_TEXT" else None)
                        )
                    last.source = last.source + source
                    self._label_images.update(dict.fromkeys(links, last))
                    self._claim_name(last, source)
                    if is_asset_note(note) and starts_with_label(inlines, "svg"):
                        self._attach_vector(last, para)
                    continue
                # Only ever under its image: one anywhere else names no image.
                self.doc.warn(
                    Check.SOURCE_LINE_WITHOUT_IMAGE,
                    "{} line not under an image, dropped: {}",
                    Shown(f"{note.label}:"),
                    Shown(text[:80]),
                    marks=[self.location(item)],
                    about=clipped(text.strip()),
                )
                caption_slot = 0
                continue

            audio = note.underlined and note.mark == ":" and note.label.casefold() == "audio"
            if audio or is_video_note(note):
                self._check_label(inlines, note)
                embed = embed_of(after_label(inlines), audio=audio)
                if embed is None:
                    if audio:
                        self.doc.warn(
                            Check.AUDIO_LINE_WITHOUT_AUDIO,
                            "an {} line needs one link to an audio file, publishing it as text: {}",
                            Shown("Audio:"),
                            Shown(text[:80]),
                            marks=[self.location(item)],
                            about=clipped(text),
                        )
                    else:
                        self.doc.warn(
                            Check.VIDEO_LINE_WITHOUT_VIDEO,
                            "a {} line has to be followed by one link to a YouTube video, "
                            "an X or Bluesky post, or a video in Drive; publishing it as text: {}",
                            Shown("Video:"),
                            Shown(text[:80]),
                            marks=[self.location(item)],
                            about=clipped(text),
                        )
                    out.append(Paragraph(content=unmarked(inlines), location=self.location(item)))
                    continue
                embed.location = self.location(item)
                embed.label = locate(inlines, note.label_at, note.label_at + len(note.label))
                embed.modifiers = note.modifiers
                embed.copy = is_copied_video_note(note)
                embed.title = video_title(after_label(inlines))
                embed.name = video_title(
                    [i for i in after_label(inlines) if isinstance(i, Text) and bool(i.href)]
                )
                caption_slot = 0
                if isinstance(above, SpokenComment):
                    above.embed = embed
                    continue
                out.append(embed)
                continue

            # An inline object that isn't a picture, such as a drawing, was already warned about
            # and dropped from `inlines`, so the paragraph is prose.
            if any(isinstance(i, Image) for i in inlines):
                figure = Figure(
                    image=self._only_image(inlines, self.location(item)),
                    location=self.location(item),
                )
                out.append(figure)
                caption_slot = 1
                continue

            # A caption is the one paragraph directly after a figure,
            # and before its `Credit:` line, which closes the caption's slot;
            # `Credit:` and `Source:` lines keep attaching after that.
            # Matching on length would swallow short body paragraphs,
            # and a publication with 50-odd figures has a great many.
            last = out[-1] if out else None
            if is_chart_note(note):
                self._check_label(inlines, note)
                if isinstance(last, Table):
                    out[-1] = self._charted(last, note, self.location(item))
                    continue
                self.doc.warn(
                    Check.CHART_LINE_NOT_UNDER_TABLE,
                    "{} line not directly under a table, dropped: {}",
                    Shown("Chart:"),
                    Shown(clipped(text.strip())),
                    marks=[self.location(item)],
                )
                continue
            if is_title_note(note) and (
                (isinstance(last, Table) and not last.title)
                or (isinstance(last, Chart) and not last.table.title)
            ):
                # Above or below its `Chart:` and `Credit:` lines, as long as it is among them.
                self._check_label(inlines, note)
                title = trimmed(unmarked(after_label(inlines)))
                if isinstance(last, Table):
                    last.title = title
                else:
                    last.table.title = title
                    plot = replace(last.plot, title=" ".join(plain_text(title).split()))
                    last.figure.image = self._chart(last.table, plot).figure.image
                continue
            # Under a figure, read with its caption and `Credit:` line, below.
            if is_reference_note(note) and not isinstance(last, Figure):
                self._check_label(inlines, note)
                if isinstance(last, Chart):
                    plot = self._referenced(last.plot, last.table, note, self.location(item))
                    last.figure.image = self._chart(last.table, plot).figure.image
                    continue
                self.doc.warn(
                    Check.REFERENCE_LINE_NOT_UNDER_CHART,
                    "{} line not directly under a chart, dropped: {}",
                    Shown("Reference:"),
                    Shown(clipped(text.strip())),
                    marks=[self.location(item)],
                )
                continue
            if (
                isinstance(last, Embed)
                and not last.audio
                and not last.warning
                and is_warning_note(note)
            ):
                self._check_label(inlines, note)
                kind = note.value.partition(":")[0].strip()
                if not kind:
                    self.doc.warn(
                        Check.WARNING_LINE_WITHOUT_KIND,
                        "a {} line has to say what it warns of, as in {}; ignoring it",
                        Shown("Warning:"),
                        Shown("Warning: Graphic Content"),
                        marks=[self.location(item)],
                        about=last.url,
                    )
                    continue
                last.warning = unmarked(inlines)
                last.warning_kind = kind
                continue
            if isinstance(last, Embed) and not last.audio and is_captions_note(note):
                # On the same line, or indented on the lines after it,
                # up to the first that is not.
                self._check_label(inlines, note)
                lines = split_lines(inlines)
                written = [(labelled(lines[0]).value, span(lines[0]))] + [
                    (plain_text(line), span(line)) for line in lines[1:]
                ]
                last.captions = (last.captions or []) + self._cues(written)
                captioning = last
                continue
            if isinstance(last, Embed) and not last.credit and is_credit_note(note):
                # Credited the way a figure is, by the line right under it.
                self._check_label(inlines, note)
                last.credit = unmarked(inlines)
                continue
            if isinstance(last, Chart) and not last.figure.credit and is_credit_note(note):
                # Credited the way a chart's figure is, by the line right under its table.
                self._check_label(inlines, note)
                last.figure.credit = unmarked(inlines)
                self._label_images.update(dict.fromkeys(links, last.figure))
                continue
            if isinstance(last, Figure):
                # A caption and its credit are often one paragraph split by a soft line break,
                # so each line is classified separately.
                claimed = False
                for line in split_lines(inlines):
                    if not plain_text(line).strip():
                        continue
                    line_note = labelled(line)
                    if is_credit_note(line_note):
                        self._figure_details_start(last, line, item, style)
                        self._check_label(line, line_note)
                        last.credit = unmarked(line)
                        caption_slot = 0
                        claimed = True
                    elif is_source_note(line_note) or is_asset_note(line_note):
                        if last.caption or last.credit:
                            last.late_assets.append((line, None))
                        self._check_label(line, line_note)
                        last.source = last.source + unmarked(line)
                        self._claim_name(last, line)
                        claimed = True
                    elif is_reference_note(line_note):
                        self._check_label(line, line_note)
                        self._reference_figure(last, line, line_note)
                        claimed = True
                    elif caption_slot:
                        self._figure_details_start(last, line, item, style)
                        if starts_with_label(line, CAPTION_LABEL):
                            # Nothing reads a `Caption:` label, so the word is
                            # published as the first of the caption.
                            self.doc.warn(
                                Check.CAPTION_STARTS_WITH_LABEL,
                                "the caption of image {} starts with {}, which is published "
                                "as part of it; take it out in the doc",
                                Shown(last.image.filename),
                                Shown("Caption:"),
                                marks=[_without_label(line)],
                                about=last.image.filename,
                            )
                        last.caption = line
                        caption_slot = 0
                        claimed = True
                if claimed:
                    self._label_images.update(dict.fromkeys(links, last))
                    continue

            caption_slot = 0
            out.append(Paragraph(content=inlines, location=self.location(item)))

        for block in out:
            if isinstance(block, Figure) and not block.image.alt and block.caption:
                # The published page uses the caption as alt text as well as showing it,
                # so an image with no description in Docs is not left unlabelled.
                caption = plain_text(block.caption)
                block.image = replace(block.image, alt=_unannounced(caption.strip()))
        return out

    def _figure_details_start(
        self, figure: Figure, line: list[Inline], item: JsonObject, style: str
    ) -> None:
        """Record a paragraph boundary before the first caption or credit line."""
        if figure.caption or figure.credit or style != "NORMAL_TEXT":
            return
        first = span(line)
        paragraph = self.location(item)
        if first is not None and paragraph is not None and first.start == paragraph.start:
            figure.caption_or_credit_start = replace(first, end=first.start)

    def _claim_name(self, figure: Figure, source: list[Inline]) -> None:
        """Note what a source line calls this figure's image, if it calls it anything.

        Kept until the whole document has been read rather than applied here:
        what an image ends up called
        depends on whether another one further down names the same file.

        The first line to name a file wins, so a figure with both a `Source:`
        and an `Image Source` link takes its name from the `Source:`,
        and from the link only where the `Source:` names nothing.
        """
        if labelled(source).label.casefold().split() == ["image", SOURCE_LABEL]:
            # One label for every image: `Source:` takes a URL too.
            self.doc.warn(
                Check.IMAGE_SOURCE_LABEL,
                "write {} as a {} line in its place; it takes a URL as well: {}",
                Shown("Image Source"),
                Shown("Source:"),
                Shown(source_href(source) or plain_text(source).strip()[:80]),
                marks=[_as_source(source) or span(source)],
                about=source_href(source) or clipped(plain_text(source).strip()),
            )
        elif labelled(source).label.casefold().split() == ["uncropped", SOURCE_LABEL]:
            # The crop is the document's, so every source links the uncropped file.
            self.doc.warn(
                Check.UNCROPPED_SOURCE_LABEL,
                "write {} as just {}: one label for every image",
                Shown("Uncropped Source:"),
                Shown("Source:"),
                marks=[_without_qualifier(source)],
                about=source_href(source) or clipped(plain_text(source).strip()),
            )
        name = source_name(source)
        if name:
            self._source_names.setdefault(figure.image.object_id, name)
        href = source_href(source)
        live = github_raw(href)
        if live.lower().endswith(".svg"):
            if not figure.image.live_uri and figure.image.vector is None:
                # Exactly what an `SVG:` line linking the same file would be.
                title = url_filename(live)
                figure.image = replace(
                    figure.image,
                    vector=Vector(
                        file_id="",
                        filename=image_filename(
                            live,
                            extension=".svg",
                            crop_key=figure.image.crop.key if figure.image.crop.trims else "",
                            name=title,
                        ),
                        title=title,
                        uri=live,
                    ),
                )
        elif live or labelled(source).label.casefold().split()[-1:] == [SOURCE_LABEL]:
            figure.image = self._sourced(figure.image, href)

    def _sourced(self, image: Image, href: str) -> Image:
        """`image`, to be downloaded from the file `href` links, unless it already has one.

        Any web link is taken for the file:
        whether it is a picture or a page about one is settled by downloading it.
        """
        split = urlsplit(href)
        if image.live_uri or image.vector is not None or split.scheme not in ("http", "https"):
            return image
        ours = github_raw(href)
        return replace(
            image,
            live_uri=ours or href,
            live_is_ours=bool(ours),
            live_file_id=self._drive_id(href) if split.hostname == DRIVE_HOST else "",
        )

    def _attach_vector(self, figure: Figure, para: JsonObject) -> None:
        """Promote a `SVG:` line's link from a note to the figure's file."""
        vector = self._vector(para)
        if vector is None:
            return
        crop = figure.image.crop
        if crop.trims:
            # Named for the crop as well, as a cropped raster is:
            # recropping it in the doc publishes a different picture.
            vector = replace(
                vector,
                filename=image_filename(
                    vector.file_id or vector.uri,
                    extension=".svg",
                    crop_key=crop.key,
                    name=vector.title,
                ),
            )
        figure.image = replace(figure.image, vector=vector)

    def _only_image(self, inlines: list[Inline], where: Location | None = None) -> Image:
        images = [i for i in inlines if isinstance(i, Image)]
        if len(images) > 1:
            # Each of the others, which is what is left out.
            self.doc.warn(
                Check.IMAGES_SHARE_PARAGRAPH,
                f"{len(images)} images share one paragraph; only the first becomes a figure",
                marks=[image.location for image in images[1:]],
            )
        prose = plain_text(inlines).strip()
        if prose:
            self.doc.warn(
                Check.TEXT_BESIDE_IMAGE,
                "text sharing a paragraph with an image was dropped: {}",
                Shown(prose[:80]),
                marks=[where],
                about=clipped(prose),
            )
        return images[0]

    def _charted(self, table: Table, note: Labelled, where: Location | None) -> Table | Chart:
        """`_drawn_as` its `Chart:` line asks,
        warning about each picture in its header that is not drawn."""
        charted = self._drawn_as(table, note, where)
        drawn = charted.pictures if isinstance(charted, Chart) else []
        stacked = isinstance(charted, Chart) and charted.plot.kind is ChartKind.STACKED_BAR
        for images in table.pictures.values():
            for image in images:
                if stacked and image.vector is None:
                    self.doc.warn(
                        Check.CHART_PICTURE_WITHOUT_SVG,
                        "a picture in the header of the table headed {} is not drawn on its chart, "
                        "since it links no SVG; link the picture to the SVG it is a copy of",
                        _headed(table),
                        marks=[image.location],
                        about=image.object_id,
                    )
                elif not any(image is each for each in drawn):
                    self.doc.warn(
                        Check.CHART_PICTURE_NOT_DRAWN,
                        "a picture in the header of the table headed {} is not drawn; "
                        "only a {} draws them, one for each series, "
                        "from the cell that names the series",
                        _headed(table),
                        Shown("Chart: stacked bar"),
                        marks=[image.location],
                        about=image.object_id,
                    )
        return charted

    def _drawn_as(self, table: Table, note: Labelled, where: Location | None) -> Table | Chart:
        """`table` as the chart its `Chart:` line asks for, or as itself, warning why,
        where it cannot be drawn as one."""
        kind = chart_kind(note.value)
        first = _headed(table)
        if kind is None:
            self.doc.warn(
                Check.CHART_KIND_UNKNOWN,
                "the {} line under the table headed {} names no chart this draws, "
                "so it is published as a table; write {}, {}, {}, or {}",
                Shown(f"Chart: {note.value.strip()}"),
                first,
                Shown("Chart: bar"),
                Shown("Chart: stacked bar"),
                Shown("Chart: column"),
                Shown("Chart: line"),
                marks=[where],
            )
            return table
        try:
            plot = plotted(table, kind)
        except Unplottable as e:
            self.doc.warn(
                Check.TABLE_NOT_A_CHART,
                f"the table headed {{}} cannot be drawn as a chart, "
                f"so it is published as a table: {e.template}",
                first,
                *e.values,
                marks=[table.location],
            )
            return table
        return self._chart(table, plot)

    def _reference_figure(self, figure: Figure, line: list[Inline], note: Labelled) -> None:
        """`figure`, a chart linked from Sheets, drawn with what its `Reference:` line `note` asks,
        or left as it was, warning why, where nothing is drawn to put it on."""
        image = figure.image
        if image.plot is None:
            dropped = Shown(clipped(plain_text(line).strip()))
            if image.linked_chart:
                self.doc.warn(
                    Check.REFERENCE_LINE_UNDER_UNDRAWN_CHART,
                    "{} line under a linked chart published as the picture Docs has of it, "
                    "dropped: {}",
                    Shown("Reference:"),
                    dropped,
                    marks=[span(line)],
                )
            else:
                self.doc.warn(
                    Check.REFERENCE_LINE_NOT_UNDER_CHART,
                    "{} line not directly under a chart, dropped: {}",
                    Shown("Reference:"),
                    dropped,
                    marks=[span(line)],
                )
            return
        table = self._chart_tables[image.object_id]
        plot = self._referenced(image.plot, table, note, span(line))
        # The writer's own alt text stays, as it does without a reference.
        alt = plot.description if image.alt == image.plot.description else image.alt
        figure.image = replace(image, plot=plot, alt=alt)

    def _referenced(self, plot: Plot, table: Table, note: Labelled, where: Location | None) -> Plot:
        """`plot`, of `table`, with the line or range `note` asks for across it,
        or as it was, warning why, where the line cannot be read."""
        try:
            drawn = reference(note.value, plot)
        except Unplottable as e:
            self.doc.warn(
                Check.REFERENCE_UNREADABLE,
                f"the {{}} line under the chart headed {{}} cannot be read, "
                f"so the chart is drawn without it: {e.template}",
                Shown("Reference:"),
                _headed(table),
                *e.values,
                marks=[where],
            )
            return plot
        return replace(plot, references=(*plot.references, drawn))

    @staticmethod
    def _chart(table: Table, plot: Plot) -> Chart:
        """`table` drawn as `plot`, known by what it is drawn from.

        Named by that too until `_name_images` names a titled one for its title.
        """
        name = chart_id(plot)
        image = Image(object_id=name, filename=name, alt=plot.description, plot=plot)
        table.header_rows = header_rows(table)
        return Chart(figure=Figure(image=image), table=table)

    def table(
        self, table: JsonObject, where: Location | None = None, *, charted: bool = False
    ) -> Table:
        """The table, with the pictures in its header taken out of its cells
        if it is `charted`, since they are its chart's to draw rather than figures."""
        pictures: dict[tuple[int, int], list[Image]] = {}
        if charted:
            table, pictures = self._header_pictures(table)
        spans: dict[tuple[int, int], CellSpan] = {}
        shades: dict[tuple[int, int], str] = {}
        for r, row in enumerate(table.get("tableRows", [])):
            for c, cell in enumerate(row.get("tableCells", [])):
                style = cell.get("tableCellStyle", {})
                span = CellSpan(columns=style.get("columnSpan", 1), rows=style.get("rowSpan", 1))
                if span != CellSpan():
                    spans[r, c] = span
                shade = _shade(style)
                if shade:
                    shades[r, c] = shade
        return Table(
            rows=[
                [self.blocks(cell.get("content", [])) for cell in row.get("tableCells", [])]
                for row in table.get("tableRows", [])
            ],
            spans=spans,
            shades=shades,
            pictures=pictures,
            location=where,
        )

    def _header_pictures(
        self, table: JsonObject
    ) -> tuple[JsonObject, dict[tuple[int, int], list[Image]]]:
        """`table` without the pictures in its header's cells, and those pictures.

        The header is the first row and each one under it with nothing in its first cell,
        as `header_rows` reads it, but for a row of values, which no chart is drawn from."""
        pictures: dict[tuple[int, int], list[Image]] = {}
        rows: list[JsonObject] = []
        in_header = True
        for r, row in enumerate(table.get("tableRows", [])):
            cells: list[JsonObject] = row.get("tableCells", [])
            label = cells[0].get("content", []) if cells else []
            in_header = in_header and (
                not r or not any(plain(item.get("paragraph", {})) for item in label)
            )
            if not in_header:
                rows.append(row)
                continue
            bare: list[JsonObject] = []
            for c, cell in enumerate(cells):
                content: list[JsonObject] = []
                for item in cell.get("content", []):
                    elements: list[JsonObject] = item.get("paragraph", {}).get("elements", [])
                    kept = [el for el in elements if "inlineObjectElement" not in el]
                    if len(kept) == len(elements):
                        content.append(item)
                        continue
                    content.append({**item, "paragraph": {**item["paragraph"], "elements": kept}})
                    for el in elements:
                        if "inlineObjectElement" not in el:
                            continue
                        placed: JsonObject = el["inlineObjectElement"]
                        image = self._image(placed, self.location(el))
                        uri = placed.get("textStyle", {}).get("link", {}).get("url", "")
                        if image is not None and uri:
                            image = replace(image, vector=self._linked_vector(uri))
                        if image is not None:
                            pictures.setdefault((r, c), []).append(image)
                bare.append({**cell, "content": content})
            rows.append({**row, "tableCells": bare})
        return {**table, "tableRows": rows}, pictures

    # ---- document ----------------------------------------------------

    def _split_at_title(
        self, content: list[JsonObject]
    ) -> tuple[list[JsonObject], list[JsonObject]]:
        """What sits above the headline, and the publication itself below it.

        A document with no headline has nothing above it: everything is the publication.
        """
        for i, item in enumerate(content):
            if "paragraph" in item and style_of(item["paragraph"]) == "TITLE":
                return content[:i], content[i + 1 :]
        return [], content

    def subtitle(self, below: list[JsonObject]) -> list[JsonObject]:
        """Take the `Subtitle`-styled paragraph directly under the headline,
        and return the publication without it.

        Only there: it is the style that shows,
        and a subtitle anywhere else is not one a reader sees under the headline.
        Blank lines between the two are skipped, as the document shows them as nothing.
        """
        for i, item in enumerate(below):
            para = item.get("paragraph")
            if para is None or "bullet" in para:
                break
            if style_of(para) == "SUBTITLE" and plain(para):
                self.doc.subtitle = self.inlines(para)
                return below[:i] + below[i + 1 :]
            if plain(para) or has_image(para):
                break
        return below

    def card(self, above: list[JsonObject]) -> Image | None:
        """The share card, which is an image the document puts above the headline.

        ETA publications open with a wide image with the title set into it,
        for whatever is linking to the publication to show as a thumbnail.
        It is metadata, publishing as `og:image` rather than as a figure,
        and recognized by position, since an image above the headline
        is not in the publication.
        """
        for item in above:
            para = item.get("paragraph")
            if para is None:
                continue
            for el in para.get("elements", []):
                if "inlineObjectElement" not in el:
                    continue
                image = self._image(el["inlineObjectElement"], self.location(el))
                if image is not None:
                    return image
        return None

    def front_matter(self, content: list[JsonObject]) -> list[JsonObject]:
        """Consume the leading `Header` section into `doc.meta`.

        Front matter is the `Key: value` paragraphs following the `Header` heading.
        It ends at the last of them before a heading of any level or the `Title`-styled headline.
        A paragraph between fields that is not one, such as a writer's note
        whose label is not underlined, is the header's and is skipped;
        one after the last field is ordinary prose and stays in the body.
        A picture does not end it. It is kept for the body where it was, and the
        fields after it are still the header's.

        Not "until the next heading of the same or higher level".
        In the real doc `Header` is an `h2` while the body sections are `h1`,
        so that rule runs past the headline and the hero image to the first
        body section, and the image would vanish without a warning.

        Unrecognized keys are kept rather than ending the scan,
        so adding a header field to a future publication cannot leak that line into the body.

        Anything before `Header` is production scaffolding rather than the publication,
        and is dropped, one reported line at a time.
        A document with no `Header` at all is left untouched
        instead of being eaten a paragraph at a time.
        """
        start = self._header_index(content)
        if start is None:
            self.doc.warn(
                Check.NO_HEADER,
                "no front matter found; expected a leading {} section with {}, {}, and {} lines",
                Shown("Header"),
                Shown("URL:"),
                Shown("SEO Description:"),
                Shown("Social Title Card:"),
                marks=[self.tab_start()],
            )
            return content

        self.doc.has_header = True
        self.doc.header = self.location(content[start])
        self.doc.board = self._board_meeting(content[start + 1 :])

        for item in content[:start]:
            para = item.get("paragraph")
            text = plain(para) if para is not None else ""
            if text:
                self.doc.warn(
                    Check.LINE_BEFORE_HEADER,
                    "dropped a line before the {} section: {}",
                    Shown("Header"),
                    Shown(text[:80]),
                    marks=[self.location(item)],
                    about=clipped(text),
                )

        end = start + 1
        # Pictures the header section holds, which are the publication's and not
        # the header's: stepped over rather than ending it, and handed back.
        pictures: list[int] = []
        # The field the last header line set, so the picture under a
        # `Social Title Card:` line is known to be the card rather than the publication's.
        last_key = ""
        last_field = start
        writer_notes: list[tuple[int, int]] = []
        # Whether a paragraph that is not a field has been passed since the last one.
        unread = False
        for i in range(start + 1, len(content)):
            para = content[i].get("paragraph")
            if para is None:
                break

            style = style_of(para)
            text = plain(para)

            if style == "TITLE" or HEADING_LEVELS.get(style) is not None:
                break

            if has_image(para) and not text and last_key == SOCIAL_CARD:
                self._social_card(para)
                end = i + 1
                continue

            if has_image(para) and not self._names_social_card(para):
                # Monthly Passes puts its picture in the `Header` section with a
                # `Description:` line after it. Ending the section at the picture
                # left that line in the body, warned about as a field somewhere
                # no field goes, when it is a header field nothing recognizes.
                pictures.append(i)
                continue

            if not text:
                # A blank line is the header's only while nothing unread sits before it.
                if not unread:
                    end = i + 1
                continue

            # A paragraph can hold more than one field:
            # the real brief writes `Short:` and `SEO Description:`
            # with a Shift+Enter between them rather than a paragraph break.
            # The two read alike in the document and are not alike here,
            # so every line of the paragraph is considered, not just the first.
            lines = split_lines(self._typed(para)) if underlines(para) else []
            notes = [labelled(line) for line in lines]
            first = next((note for note in notes if key_line(note) is not None), None)
            if first is None:
                # Not a field, and not yet known to be past the last one:
                # a note for writers between fields is the header's,
                # and prose after the last field is the body's.
                # Only a field below it says which, so `end` waits for one.
                unread = True
                continue
            if pictures and (
                is_source_note(first)
                or is_asset_note(first)
                or is_credit_note(first)
                or is_reference_note(first)
            ):
                # A `Credit:`, `Source:`, or `Reference:` under a picture is that picture's,
                # however much it reads like a field, so the header ends here
                # and the picture keeps its notes.
                break

            key = ""
            for line, note in zip(lines, notes, strict=True):
                field = key_line(note)
                if field is None and not key:
                    continue  # a note ahead of the paragraph's first field
                if field is None:
                    # A line that names no field continues the value above it.
                    # Ending the scan here would drop the rest of the paragraph,
                    # and every field after it, over a value that merely wrapped.
                    wrapped = plain_text(line).strip()
                    self.doc.meta[key] = f"{self.doc.meta[key]} {wrapped}".strip()
                    written = self.doc.header_lines[key]
                    self.doc.header_lines[key] = replace(
                        written, lines=(*written.lines, tuple(line))
                    )
                    continue
                self._spilled_link(line, note)
                self._check_label(line, note)
                if field[0] == "Related Document" and len(lines) == 1 and not has_image(para):
                    writer_notes.append((i, len(self.doc.warnings)))
                paragraph = (
                    self.location(content[i])
                    if len(lines) == 1 and not has_image(para) and style == "NORMAL_TEXT"
                    else None
                )
                key = self._meta_line(*field, line, note, paragraph)
                last_field = i
            if key == SOCIAL_CARD and has_image(para):
                # The picture a Shift+Enter under the field rather than a paragraph.
                self._social_card(para)
            last_key = key
            unread = False
            end = i + 1

        for index, warning in writer_notes:
            # Only unmark a standalone note if another field keeps it inside the header.
            notice = self.doc.warnings[warning]
            if index < last_field and notice.marks:
                (mark,) = notice.marks
                fix = (Underline(mark.location, False),)
                self.doc.warnings[warning] = replace(notice, marks=(replace(mark, fix=fix),))

        if not self.doc.meta:
            self.doc.warn(
                Check.HEADER_WITHOUT_FIELDS,
                "the {} section holds no {} lines; expected {}, {}, and {}",
                Shown("Header"),
                Shown("Key: value"),
                Shown("URL:"),
                Shown("SEO Description:"),
                Shown("Social Title Card:"),
                marks=[self.location(content[start])],
            )
        return [content[i] for i in pictures if i < end] + content[end:]

    def _is_pseudo_field(self, para: JsonObject | None) -> bool:
        """Whether `para` opens with a `Label:` that is not underlined.

        Writers keep such a line above the headline on purpose, as a note to
        themselves that looks like a field without being one, so it is left
        alone rather than warned about as dropped.
        """
        if para is None:
            return False
        note = labelled(split_lines(self._typed(para))[0])
        return note.mark == ":" and bool(note.label) and not note.underlined

    def _names_social_card(self, para: JsonObject) -> bool:
        """Whether `para` opens with the `Social Title Card:` field."""
        field = key_line(labelled(split_lines(self._typed(para))[0]))
        return field is not None and field[0] == SOCIAL_CARD

    def _social_card(self, para: JsonObject) -> None:
        """Take the picture in `para` as the share card."""
        for el in para.get("elements", []):
            if "inlineObjectElement" in el:
                image = self._image(el["inlineObjectElement"], self.location(el))
                if image is not None:
                    self.doc.card = self._sourced(image, card_source(self.doc))
                    self._has_social_card = True
                    # Named for the file the field links, as a figure is for its `Source:`.
                    name = self.doc.meta.get(SOCIAL_CARD, "")
                    self._source_names.setdefault(image.object_id, name)
                    return

    def _cues(self, lines: Iterable[tuple[str, Location | None]]) -> list[Cue]:
        """The captions `lines` write, warning about each line that is not one.

        Each line with where it is, for the warning."""
        cues: list[Cue] = []
        for line, where in lines:
            if not line.strip():
                continue
            found = cue(line)
            if found is None:
                self.doc.warn(
                    Check.VIDEO_CAPTION_UNREADABLE,
                    "a caption has to be a time range and what is said in it, as in {}; "
                    "leaving it out: {}",
                    Shown("0:04\u20130:04.7 Jesus"),
                    Shown(clipped(line.strip())),
                    marks=[where],
                    about=clipped(line.strip()),
                )
            elif found.end <= found.start:
                self.doc.warn(
                    Check.VIDEO_CAPTION_ENDS_BEFORE_START,
                    "a caption ends before it starts; leaving it out: {}",
                    Shown(clipped(line.strip())),
                    marks=[where],
                    about=clipped(line.strip()),
                )
            else:
                cues.append(found)
        return cues

    def _check_label(self, line: list[Inline], note: Labelled) -> None:
        """Warn about anything wrong with how `note`, the label heading `line`, is written."""
        self._bleed(line, note)
        self._modifiers(line, note)
        if is_credit_note(note):
            check_eta_credit(self.doc, line, note)

    def _label_links(self, content: list[Inline]) -> None:
        """Check each labelled line, even a field written outside its usual place."""
        for line in split_lines(content):
            note = labelled(line)
            if note.underlined and (note.mark or is_source_note(note)):
                self._spilled_link(line, note)

    def _spilled_link(self, line: list[Inline], note: Labelled) -> None:
        """Warn about each part of a label that is linked, where the whole of it is not.

        Docs carries a link forward onto the next line as it does an underline,
        and Docs underlines the linked letters, so the label looks right in the doc:
        `Source:` with its `S` linked to the article credited on the line above.
        A label that is all link is a linked note's, as `[Image Source]` is.
        """
        if note.linked:
            return
        linked: list[tuple[int, int, str]] = []
        at = 0
        for node in line:
            if not isinstance(node, Text):
                continue
            start = max(at, note.label_at)
            at += len(node.text)
            end = min(at, note.mark_at)
            if node.href is None or start >= end:
                continue
            href = node.written_href or node.href
            # Docs splits one link into several runs, which are one part of the label.
            if linked and linked[-1][1:] == (start, href):
                start = linked.pop()[0]
            linked.append((start, end, href))
        text = plain_text(line)
        for start, end, href in linked:
            part = text[start:end].strip()
            if not part:
                continue
            where = locate(line, start, end)
            self.doc.warn(
                Check.LABEL_PARTLY_LINKED,
                "the {} of {} is linked to {}, probably from the line above; "
                "take the link off it: {}",
                Shown(part),
                Shown(text[note.label_at : note.mark_at + len(note.mark)]),
                Shown(href),
                Shown(clipped(text.strip())),
                marks=[None if where is None else Mark(where, fix=(Link(where, ""),))],
                about=clipped(text.strip()),
            )

    def _modifiers(self, line: list[Inline], note: Labelled) -> None:
        """Warn about a modifier its label does not take.

        Likeliest a misspelling, and a misspelled `Graphic Warning`
        publishes a graphic video with no warning at all.
        """
        text = plain_text(line)
        for modifier in note.unknown_modifiers():
            at = text.find(modifier, note.label_at, note.mark_at)
            self.doc.warn(
                Check.UNKNOWN_MODIFIER,
                "{} is not a modifier {} takes; ignoring it: {}",
                Shown(modifier),
                Shown(f"{note.label}:"),
                Shown(clipped(text.strip())),
                marks=[locate(line, at, at + len(modifier)) if at >= 0 else span(line)],
                about=modifier,
            )

    def _bleed(self, line: list[Inline], note: Labelled) -> None:
        """Warn where the underline marking a label ran on onto its colon or into its value.

        Docs carries a style forward as the writer keeps typing,
        which is the one mistake this convention invites.
        The line still reads as the label it looks like:
        what is wrong is the underline, and the warning says so
        rather than quietly publishing a rule under half the caption.
        """
        if note.bled:
            self.doc.warn(
                Check.LABEL_UNDERLINE_RUNS_ON,
                "the underline on {} runs past its name; "
                "underline only the name, not the colon or anything after it: {}",
                Shown(f"{note.label}:"),
                Shown(clipped(plain_text(line).strip())),
                marks=[_unbled(line, note)],
                about=clipped(plain_text(line).strip()),
            )

    def _meta_line(
        self, key: str, value: str, line: list[Inline], note: Labelled, paragraph: Location | None
    ) -> str:
        """Record one `Key: value` header line, labelled `note`, and answer which key it set."""
        value = value.strip()
        named = locate(line, note.label_at, note.label_at + len(note.label))
        written = HeaderLine(lines=(tuple(line),), key=named, paragraph=paragraph)
        if key in RETIRED_FIELDS:
            self.doc.warn(
                Check.HEADER_FIELD_RETIRED,
                "the {} line is no longer used; rename it {}",
                Shown(f"{key}:"),
                Shown("Short:"),
                marks=[None if named is None else Mark(named, fix=(Replace(named, "Short"),))],
                about=key,
            )
        elif key == MEETING_VIDEO and self.doc.board is not None:
            self.doc.board.video = self._meeting_video(value, line, named)
        elif key not in KNOWN_FIELDS:
            # A field nothing reads is a field nobody notices is missing.
            # Worth a warning even though the value is kept,
            # because the likeliest reason for one is a misspelling,
            # and a misspelled `URL:` publishes nowhere at all.
            self.doc.warn(
                Check.HEADER_FIELD_UNKNOWN,
                "the {} section has an unrecognized {} line; check it for a typo, "
                "or take the underline off its label if it is a note for writers",
                Shown("Header"),
                Shown(f"{key}:"),
                marks=[named],
                about=key,
            )
        if key in self.doc.meta:
            # The later line wins, and says so: a corrected line pasted
            # below the original and a duplicate nobody meant look
            # identical, and neither is visible in what gets published.
            self.doc.warn(
                Check.HEADER_FIELD_REPEATED,
                "the {} section has more than one {} line; using {} and ignoring {}",
                Shown("Header"),
                Shown(f"{key}:"),
                Shown(value),
                Shown(self.doc.meta[key]),
                marks=[self.doc.header_lines[key].location, written.location],
                about=key,
            )
        self.doc.meta[key] = value
        self.doc.header_lines[key] = written
        return key

    def _board_meeting(self, content: list[JsonObject]) -> BoardMeeting | None:
        """The board meeting the header's `URL:` line is for, if it is for one.

        Read ahead of the rest of the header, whose fields it decides."""
        for item in content:
            para = item.get("paragraph")
            if para is None:
                continue
            if style_of(para) in HEADING_LEVELS or style_of(para) == "TITLE":
                break
            for line in split_lines(self._typed(para)):
                note = labelled(line)
                if note.underlined and note.label == "URL":
                    return board_meeting(note.value)
        return None

    def _meeting_video(
        self, value: str, line: list[Inline], named: Location | None
    ) -> Embed | None:
        """The video the header's `Video:` line links, or `None` for one left empty."""
        embed = embed_of(after_label(line))
        if embed is not None and embed.platform is Platform.YOUTUBE:
            return embed
        if value:
            self.doc.warn(
                Check.BOARD_VIDEO_UNREADABLE,
                "the {} line has to link the meeting's video on YouTube, "
                "or be empty for it to be found by the date: {}",
                Shown(f"{MEETING_VIDEO}:"),
                Shown(clipped(value)),
                marks=[named],
            )
        return None

    def _comment_line(self, comment: SpokenComment, line: list[Inline], note: Labelled) -> None:
        """Read a `Speaker:`, `Time:`, or `Clip:` line into `comment`."""
        self._check_label(line, note)
        value = note.value.strip()
        label = note.label.casefold()
        if label == "speaker":
            comment.speaker = value
            return
        found = spoken(value) if label == "time" else clip(value)
        if label == "time":
            comment.time = found
        else:
            comment.clip = found
        if found is None and value:
            self.doc.warn(
                Check.COMMENT_TIME_UNREADABLE,
                "the {} line has to be a time or a range of them, as in {}; ignoring it: {}",
                Shown(f"{note.label}:"),
                Shown("9:17:28\u20139:18:49 AM" if label == "time" else "20:19\u201321:40"),
                Shown(clipped(value)),
                marks=[span(line)],
                about=clipped(value),
            )

    def _finish_comments(self) -> None:
        """What each comment's lines say only once all of them are read."""
        if self.doc.board is None:
            return
        if not self.doc.comments:
            self.doc.warn(
                Check.BOARD_WITHOUT_COMMENTS,
                "no comment has a {} line; each needs one directly under its heading, "
                "with a {} line for when it was given",
                Shown("Speaker:"),
                Shown("Time:"),
                marks=[self.doc.header],
            )
        for comment in self.doc.comments:
            missing = [] if comment.speaker else ["Speaker:"]
            if comment.time is None and comment.clip is None and comment.embed is None:
                missing.append("Time:")
            for label in missing:
                self.doc.warn(
                    Check.COMMENT_LINE_MISSING,
                    "the comment under {} has no {} line",
                    Shown(plain_text(comment.topic)),
                    Shown(label),
                    marks=[comment.location],
                    about=label,
                )
            embed = comment.embed
            if embed is None or comment.clip is None:
                continue
            if embed.platform is not Platform.YOUTUBE or embed.copy:
                self.doc.warn(
                    Check.CLIP_NOT_OF_YOUTUBE,
                    "a {} line only cuts a video YouTube plays; playing the whole of {}",
                    Shown("Clip:"),
                    Shown(embed.url),
                    marks=[comment.location],
                    about=embed.url,
                )
                continue
            if embed.start and embed.start != comment.clip.start:
                self.doc.warn(
                    Check.CLIP_STARTS_ELSEWHERE,
                    "the {} link starts at {} and its {} line at {}; using the {} line",
                    Shown("Video:"),
                    Shown(clock_text(embed.start)),
                    Shown("Clip:"),
                    Shown(clock_text(comment.clip.start)),
                    Shown("Clip:"),
                    marks=[comment.location],
                    about=embed.url,
                )
            cut(embed, comment.clip)
        for comment in self.doc.comments:
            if comment.embed is not None:
                comment.embed.cited = False

    def _header_index(self, content: list[JsonObject]) -> int | None:
        """Where the `Header` heading is, if the publication has one.

        Found before anything is consumed, so a document without one is left untouched.
        The search stops at the headline or the first figure,
        since past either the publication has already started.
        """
        for i, item in enumerate(content):
            para = item.get("paragraph")
            if para is None:
                continue
            style = style_of(para)
            if HEADING_LEVELS.get(style) is not None and plain(para).strip().lower() == "header":
                return i
            if style == "TITLE" or has_image(para):
                return None
        return None

    def title(self, content: list[JsonObject]) -> str:
        """The headline, which is the `Title`-styled paragraph and only that.

        The Drive filename is the last resort and a warning, not a third way:
        it is a working name, and the SAS West report lives in a doc called
        `SAS West Feasibility Response`.
        """
        for item in content:
            para = item.get("paragraph")
            if para is not None and style_of(para) == "TITLE" and plain(para):
                self.doc.headline = self.inlines(para)
                return plain_with_bullets(para)

        if self.doc.board is not None:
            # Made of the comments' headings, once they are read: see `board_meeting.describe`.
            return ""
        filename = json_str(self.json.get("title", ""))
        self.doc.warn(
            Check.NO_TITLE,
            "no {}-styled paragraph, so the document name {} is being used as the "
            "headline; style the headline as {} in the doc",
            Shown("Title"),
            Shown(filename),
            Shown("Title"),
            marks=[self.tab_start()],
        )
        return filename

    def footnotes(self) -> list[Footnote]:
        """Only footnotes the body actually references, in reference order.

        A definition with no reference cannot be numbered,
        so it is reported rather than emitted with a number that means nothing.
        """
        for fid in self.footnote_defs:
            if fid not in self._references:
                self.doc.warn(
                    Check.FOOTNOTE_UNREFERENCED,
                    "footnote {} is defined but never referenced; omitted",
                    Shown(fid),
                    marks=[self._segment_location(fid)],
                    about=fid,
                )
        notes: list[Footnote] = []
        for fid, refs in list(self._references.items()):
            candidate = self._footnote(fid, len(notes) + 1)
            # Parsed blocks compare formatting and link destinations, ignoring Docs locations.
            # An empty or missing definition says nothing about whether two notes agree.
            note = next(
                (n for n in notes if candidate.content and n.content == candidate.content),
                None,
            )
            if note is None:
                note = candidate
                note.references = len(refs)
                notes.append(note)
            else:
                note.references += len(refs)
            for ref in refs:
                ref.footnote_id = note.footnote_id
                ref.number = note.number
        return notes

    def _segment_location(self, fid: str) -> Location | None:
        """Where the whole of a footnote is, in its own segment."""
        content: list[JsonObject] = self.footnote_defs.get(fid, {}).get("content", [])
        if not content:
            return None
        self.segment = fid
        try:
            first = self.location(content[0])
            last = self.location(content[-1])
        finally:
            self.segment = None
        return None if first is None or last is None else first.through(last)

    def _footnote(self, fid: str, number: int) -> Footnote:
        """One footnote, read as the segment of the document it is."""
        content: list[JsonObject] = self.footnote_defs.get(fid, {}).get("content", [])
        self.segment = fid
        try:
            blocks = strip_leading_space(self.blocks(content))
        finally:
            self.segment = None
        return Footnote(
            footnote_id=fid,
            number=number,
            content=blocks,
            location=self._segment_location(fid),
        )

    def parse(self) -> Document:
        content: list[JsonObject] = self.json.get("body", {}).get("content", [])
        content = self.front_matter(content)
        self.doc.title = self.title(content)
        self.doc.doc_id = self.json.get("documentId", "")
        self.doc.file_title = self.json.get("title", "")
        self.doc.tab_id = self.tab_id
        self.doc.tab_title = self.json.get("tabTitle", "")
        read_review(self.doc, self.json)

        # Allocated knowing every heading up front,
        # so two headings that slugify alike keep their anchors when the document reorders.
        headings: list[JsonObject] = [
            item["paragraph"]
            for item in content
            if "paragraph" in item and style_of(item["paragraph"]) in HEADING_LEVELS
        ]
        heading_texts = [plain_with_bullets(heading) for heading in headings]
        self.anchors = AnchorAllocator(heading_texts, reserved=RESERVED_ANCHORS)
        # Built before the body is walked,
        # because a section can be referred to from above itself:
        # the publication links to `Station Depth` long before reaching it.
        self._heading_anchors = {}
        for heading, text in zip(headings, heading_texts, strict=True):
            if not text:
                continue
            anchor = self.anchors.allocate(text)
            heading_id = heading.get("paragraphStyle", {}).get("headingId")
            if heading_id:
                self._heading_ids[heading_id] = anchor
                self._anchor_heading_ids[anchor] = heading_id
            self._heading_anchors.setdefault(_normalized(text), anchor)
            # The part before the colon names the section and the part after
            # describes it, so `Appendix A: Freedom Tunnel` is referred to as
            # `Appendix A`.
            name, colon, _ = text.partition(":")
            if colon and name.strip():
                self._heading_anchors.setdefault(_normalized(name), anchor)
        # Finding the front matter read some of the body before the headings were known.
        self._broken_links.clear()

        above, below = self._split_at_title(content)
        # A `Social Title Card:` names the card outright; a picture above the
        # headline is the older way of saying the same, and only stands in for one.
        if SOCIAL_CARD in self.doc.meta and not self._has_social_card:
            self.doc.warn(
                Check.SOCIAL_CARD_WITHOUT_PICTURE,
                "the {} line has no picture under it; paste the card itself on the next line",
                Shown(f"{SOCIAL_CARD}:"),
                marks=[self.doc.header_lines[SOCIAL_CARD].location],
            )
        if self.doc.card is None:
            self.doc.card = self.card(above)
        for item in above:
            para = item.get("paragraph")
            text = plain(para).strip() if para is not None else ""
            if text and not self._is_pseudo_field(para):
                # Nothing publishes what sits between the header and the headline,
                # so a line there is lost unless it is said.
                self.doc.warn(
                    Check.LINE_BEFORE_TITLE,
                    "dropped a line between the {} section and the headline: {}",
                    Shown("Header"),
                    Shown(text[:80]),
                    marks=[self.location(item)],
                    about=clipped(text),
                )
        below = self.subtitle(below)
        if self.doc.subtitle and self.doc.title.rstrip().endswith(":"):
            # The headline set over two lines, the second as its subtitle:
            # what the page, the search result, and a link preview are called
            # is the whole of it, not the half that ends in a colon.
            self.doc.title = f"{self.doc.title.rstrip()} {plain_text(self.doc.subtitle).strip()}"
            self.doc.subtitle_ends_title = True
        self.doc.blocks = self.blocks(below)
        self._finish_comments()
        describe(self.doc)
        if self.doc.board is not None:
            self._source_names[PHOTO] = PHOTO_NAME
        # After the body, so that every reference has been numbered.
        self.doc.footnotes = self.footnotes()
        # Last, because a name is only known to be unambiguous
        # once every image in the document has claimed one.
        self._name_images()
        for index, figure in self._label_images.items():
            warning = self.doc.warnings[index]
            self.doc.warnings[index] = replace(
                warning, parts=(*warning.parts, " (image ", Shown(figure.image.filename), ")")
            )
        self._link_chart_titles()
        self._warn_of_broken_links()
        for figure in self.doc.figures:
            figure.data = self._chart_tables.get(figure.image.object_id)
        names = {image.object_id: image.filename for image in self.doc.images}
        for warning in self._chart_warnings:
            if warning.object_id not in names:
                # Not published: a paragraph's second image is left out, and warned about as such.
                continue
            self.doc.warn(
                warning.check,
                warning.template,
                Shown(names[warning.object_id]),
                *warning.values,
                marks=[warning.where],
                about=warning.object_id,
            )
        # Once the body is read, since a `Title:` line may follow the `Chart:` line.
        for chart in self.doc.charts:
            if not chart.plot.title:
                self.doc.warn(
                    Check.CHART_UNTITLED,
                    "the chart drawn from the table headed {} has no title, "
                    "so it is drawn without one; add a {} line directly under the table",
                    _headed(chart.table),
                    Shown("Title:"),
                    marks=[chart.table.location],
                )
        return self.doc

    def _image_titles(self) -> dict[str, str]:
        """The title of each chart that has one a file could be named for, by its object id."""
        titles = {chart.figure.image.object_id: chart.plot.title for chart in self.doc.charts}
        return {
            object_id: title
            for object_id, title in (titles | self._chart_titles).items()
            if not names_nothing(title)
        }

    def _name_images(self) -> None:
        """Rename every figure the document named a source file for.

        Settled here rather than where the images are read,
        because an image's name depends on what the other images are called,
        and the publication goes on naming them for several pages after the first is built.

        Only figures and the share card: a source line is written under a figure,
        and `Social Title Card:` names the card,
        so an image inside a paragraph keeps the name it was given.

        A chart is named for its title, so its figure's id is its title too:
        one drawn from a table, or one linked from Sheets with no `Source:` line naming a file,
        whether or not it can be drawn, since Sheets still says what it is called.
        An untitled chart drawn from a table keeps the name its plot hashes to.
        """
        titles = self._image_titles()

        def name_of(object_id: str) -> str:
            # A `Source:` line is the document naming the file, which wins over the title.
            source = self._source_names.get(object_id, "")
            return titles.get(object_id, "") if names_nothing(source) else source

        def pixels_of(image: Image) -> str:
            # Only a `Source:` line says two placements are one file:
            # a picture named for nothing, or for a chart's title, is never merged,
            # nor is a drawn or linked chart, whose file is no download's pixels.
            source = self._source_names.get(image.object_id, "")
            if names_nothing(source) or image.plot is not None or image.vector is not None:
                return ""
            return self.pixels.get(image.object_id, "")

        names = image_filenames(
            (image.object_id, image.crop.key, name_of(image.object_id), pixels_of(image))
            for image in self.doc.images
        )
        drawn = [chart.figure for chart in self.doc.charts]
        for figure in self.doc.figures:
            if any(figure is chart for chart in drawn):
                if figure.image.object_id in titles:
                    figure.image = replace(figure.image, filename=names[figure.image.object_id])
                continue
            name = name_of(figure.image.object_id)
            figure.image = replace(
                figure.image,
                filename=names[figure.image.object_id],
                named=not names_nothing(name),
            )
        card = self.doc.card
        if card is not None and card.object_id in self._source_names:
            claimed = self._source_names[card.object_id]
            self.doc.card = replace(
                card, filename=names[card.object_id], named=not names_nothing(claimed)
            )


def _as_source(line: list[Inline]) -> Mark | None:
    """A linked `Image Source` line made the `Source:` line it stands for, in its place:
    `Image` deleted, `Source` unlinked and underlined, and its URL after the colon.

    Only for a line that is that and nothing else, which is how the documents write it.
    The URL goes in after the plain colon, so it takes none of the label's link and underline.
    """
    note = labelled(line)
    url = source_href(line)
    if not (note.linked and url and note.mark == ":" and not note.value.strip()):
        return None
    if not all(isinstance(node, Text) for node in line):
        return None
    word = note.label_at + len(note.label) - len(SOURCE_LABEL)
    after = note.mark_at + 1
    said = " "
    qualifier = locate(line, note.label_at, word)
    label = locate(line, word, note.mark_at)
    point = locate(line, after, after)
    if qualifier is None or label is None or point is None:
        return None
    start = utf16_length(said)
    fix = (
        Replace(qualifier, ""),
        Link(label, ""),
        Replace(point, said + url, links=((start, start + utf16_length(url), url),)),
    )
    return Mark(qualifier, fix=fix)


def _without_qualifier(line: list[Inline]) -> Mark | None:
    """A source line's qualifying word deleted, with the space after it:
    `Uncropped Source:` made `Source:`."""
    text = plain_text(line)
    start = len(text) - len(text.lstrip())
    if text.startswith("[", start):
        start = len(text) - len(text[start + 1 :].lstrip())
    end = start
    while end < len(text) and not text[end].isspace():
        end += 1
    while end < len(text) and text[end].isspace():
        end += 1
    where = locate(line, start, end)
    return None if where is None else Mark(where, fix=(Replace(where, ""),))


def _without_label(line: list[Inline]) -> Mark | None:
    """A caption's `Caption:` label deleted, with the space after it."""
    text = plain_text(line)
    start = len(text) - len(text.lstrip())
    end = text.index(":", start) + 1
    while end < len(text) and text[end].isspace():
        end += 1
    where = locate(line, start, end)
    return None if where is None else Mark(where, fix=(Replace(where, ""),))


def _unbled(line: list[Inline], note: Labelled) -> Mark | None:
    """A label's line with the underline taken off everything after its name."""
    rest = locate(line, note.unmarked_at, len(plain_text(line)))
    if rest is None:
        return None
    fix: list[Edit] = []
    at = 0
    for node in line:
        if not isinstance(node, Text):
            continue
        start = max(at, note.unmarked_at)
        end = at + len(node.text)
        at = end
        if node.underline and start < end:
            where = locate(line, start, end)
            if where is None:
                return Mark(rest)
            fix.append(Underline(where, underline=False))
    return Mark(rest, fix=tuple(fix))


def read_review(doc: Document, document: JsonObject) -> None:
    """Tell `doc` what the fetch recorded about the editing still open on it.

    Its own function because it is read twice:
    once when the response is parsed,
    and again once a run that could not read it
    has carried the last answer over from the saved one.
    """
    doc.open_suggestions = int(document.get("openSuggestions", 0))
    doc.suggestions_accepted = document.get("suggestions") == "accepted"
    doc.open_comments = int(document.get("openComments", 0))


def parse(
    doc_json: JsonObject,
    pixels: Mapping[str, str] | None = None,
    drive_names: Mapping[str, str] | None = None,
) -> Document:
    """The document `doc_json` is.

    `pixels` is the hash of each picture's pixels, by object id, as `images.json` records it:
    pictures with one `Source:` name, one crop, and one hash are one picture placed twice,
    published as one file under its plain name (see `image_filenames`).
    Without it, every placement is its own file.

    `drive_names` is what each SVG in Drive is called there, by its file id,
    for those linked by nothing but their address, which does not say.
    Without it, such an SVG is named for its id.
    """
    return Parser(doc_json, pixels, drive_names).parse()


# A screen reader already says it is reading an image,
# so a caption that opens by saying so says it twice once it is the alt text.
_ANNOUNCED = re.compile(r"(?:an? )?(?:image|photo|picture)(?: of)?\s+", re.IGNORECASE)


def _unannounced(caption: str) -> str:
    """A caption as alt text, less an opening "A photo" a screen reader would say again.

    Only the opening, where the words are only ever saying what the picture is:
    elsewhere they can carry meaning, as in "composite image",
    and only a person can tell what a sentence still needs without them.
    """
    match = _ANNOUNCED.match(caption)
    if not match or match.end() == len(caption):
        return caption
    rest = caption[match.end() :]
    return rest[0].upper() + rest[1:]
