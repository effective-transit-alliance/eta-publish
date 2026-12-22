"""The shape every emitter shares.

Emitters are pure: tree in, string out.
Nothing here touches the network or the filesystem,
so an emitter can be tested against a fixture tree without credentials.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from urllib.parse import unquote

from ..board_meeting import byline, clock_text
from ..naming import Kind, about_us_url, path_kind
from ..nodes import (
    Block,
    Card,
    Chart,
    Cut,
    Document,
    Embed,
    Figure,
    FootnoteRef,
    Heading,
    Highlighted,
    Image,
    Inline,
    LineBreak,
    List,
    Listed,
    Notice,
    Paragraph,
    Platform,
    Quoted,
    Shown,
    Span,
    SpokenComment,
    Table,
    Text,
    bullet_runs,
    is_source,
)
from ..sentences import NOTE_FIRST, split


def warning_markup(
    notice: Notice,
    *,
    code: Callable[[str], str],
    cut: Callable[[str], str],
    text: Callable[[str], str],
    quote: Callable[[str], str] | None = None,
    bullets: Callable[[list[str]], str] | None = None,
    marked: Callable[[str, str, str], str] | None = None,
    link: Callable[[str], str] | None = None,
) -> str:
    """`notice` rendered: its shown values, its quoted and listed lines, the rest as `text`.

    A walk over the pieces a warning is made of, not a parse of a string,
    so a value holding a backtick is a value holding a backtick
    rather than the end of one span and the start of another.

    An emitter that cannot set a quotation or a list apart passes neither,
    and gets the lines run together as the text they are.

    `marked` is the same bargain for the part of a value a warning is pointing
    at: an emitter that can draw a highlight takes the three pieces and draws
    one, and an emitter that cannot gets the value whole, with the middle dot
    standing in for what it cannot show.

    `link` is for a shown value that is a URL and nothing else, such as a source
    that could not be archived: an emitter that can link one makes it a link to itself,
    so the page is a click away rather than a copy and a paste.
    """
    out: list[str] = []
    for part in notice.parts:
        match part:
            case Shown(value):
                out.append(_shown(value, code, link))
            case Cut(value):
                out.append(cut(value))
            case Highlighted():
                out.append(_highlighted(part, code, marked))
            case Quoted(spans):
                rendered = _spans(spans, code, cut, text, marked, link)
                out.append(quote(rendered) if quote is not None else rendered)
            case Listed(items):
                lines = [_spans(item, code, cut, text, marked, link) for item in items]
                out.append(bullets(lines) if bullets is not None else "".join(lines))
            case _:
                out.append(text(part))
    return "".join(out)


def _shown(value: str, code: Callable[[str], str], link: Callable[[str], str] | None) -> str:
    """One shown value, linked where it is a URL and the emitter can link one."""
    if link is not None and is_source(value) and not any(c.isspace() for c in value):
        return link(value)
    return code(value)


def _highlighted(
    part: Highlighted,
    code: Callable[[str], str],
    marked: Callable[[str, str, str], str] | None,
) -> str:
    """One highlighted value, marked where the emitter can mark part of one."""
    if marked is None:
        return code(part.value)
    return marked(part.before, part.marked, part.after)


def _spans(
    spans: tuple[Span, ...],
    code: Callable[[str], str],
    cut: Callable[[str], str],
    text: Callable[[str], str],
    marked: Callable[[str, str, str], str] | None = None,
    link: Callable[[str], str] | None = None,
) -> str:
    """The spans of one line, which hold no lines of their own."""
    out = []
    for span in spans:
        match span:
            case Shown(value):
                out.append(_shown(value, code, link))
            case Cut(value):
                out.append(cut(value))
            case Highlighted():
                out.append(_highlighted(span, code, marked))
            case _:
                out.append(text(span))
    return "".join(out)


def contributors_note(doc: Document) -> str:
    """The line a publication introduces its contributors with, calling it what it is.

    The header block names who they are; this says what naming them means.
    A report by default: the build refuses a path that is neither before anything is emitted.
    """
    kind = path_kind(doc.slug) or Kind.REPORT
    return (
        "We wish to acknowledge the following ETA members who contributed to "
        f"this {kind}, and without whose hard work it would not be possible:"
    )


def fragment(href: str) -> str:
    """The place in this publication a link goes to, or nothing for a link out of it."""
    return unquote(href[1:]) if href.startswith("#") else ""


class Emitter(ABC):
    """Walks a `Document` and returns source in one output format.

    Every node kind is an abstract method, so adding one
    fails loudly in every emitter rather than being skipped by one.

    `list_` carries a trailing underscore because a method named `list`
    would shadow the builtin throughout the class body,
    and every `list[...]` annotation in this file would resolve to the method.
    """

    extension: str = ""

    separator: str = "\n"
    """What `join` puts between blocks.

    A newline is enough for HTML, where the tags say where a block ends.
    """

    def __init__(self) -> None:
        # Set by `emit`, the only entry point.
        # Node methods read it for document-wide context, so calling one directly fails.
        self.doc = Document()
        self.source_numbers: dict[str, int] = {}
        self.linked: set[str] = set()
        """Each heading's anchor and figure's name that a link in the text goes to."""
        self._marked_places: set[str] = set()
        self._notes: list[str] | None = None
        """Each footnote reference rendered so far in the paragraph `sentences` is splitting,
        which its stand-in in the text is put back as; `None` outside one."""

    def emit(self, doc: Document) -> str:
        self.doc = doc
        self.number_sources(doc)
        self.find_linked(doc)
        return self.document(doc)

    def number_sources(self, doc: Document) -> None:
        """Fix the number each source is cited by, once per document.

        Once, because every link asks: `Document.sources` walks the whole tree
        to answer, and asking it per link would walk the publication once per
        citation of it.
        """
        self.source_numbers = {source: n for n, source in enumerate(doc.sources, start=1)}

    def source_number(self, href: str | None) -> int:
        """Which source `href` is, or zero if it is not one of them.

        Zero for a link no output points at: the `Source:` line of a figure is
        kept in the Markdown archive as a comment, and a comment is not a
        citation.
        """
        return self.source_numbers.get(href or "", 0)

    def find_linked(self, doc: Document) -> None:
        """Find which headings and figures the text links to, once per document."""
        places = {figure.image.filename for figure in doc.figures}
        places |= {heading.anchor for heading in doc.headings()}
        hrefs = {
            node.href
            for content, _ in doc.text_runs()
            for node in content
            if isinstance(node, Text) and node.href is not None
        }
        self.linked = {place for href in hrefs if (place := fragment(href)) in places}
        self._marked_places = set()

    def mark_place(self, place: str) -> bool:
        """Whether to mark this heading or figure for a link to land on.

        Only one a link goes to, since a mark for nothing is clutter in a file people read,
        and only the first of a name, which is where the page's link goes too.
        """
        if place not in self.linked or place in self._marked_places:
            return False
        self._marked_places.add(place)
        return True

    # ---- dispatch ---------------------------------------------------

    def blocks(self, blocks: list[Block]) -> str:
        return self.join([self.block(b) for b in blocks])

    def block(self, node: Block) -> str:
        match node:
            case Heading():
                return self.heading(node)
            case Paragraph():
                return self.paragraph(node)
            case List():
                return self.list_(node)
            case Figure():
                return self.join([self.figure(node), *self.figure_data(node)])
            case Table():
                return self.table(node)
            case Chart():
                return self.chart(node)
            case Embed():
                card = self.doc.playable(node)
                if card is None:
                    # What it was before anything could embed it, and still a citation.
                    return self.linked_embed(node, node.title or node.url)
                return self.embed(node, card)
            case SpokenComment():
                return self.comment(node)

    def comment(self, node: SpokenComment) -> str:
        """Who gave a public comment and when, then the video of it."""
        board = self.doc.board
        if board is None:
            raise ValueError("a public comment is only parsed for a board meeting")
        about = about_us_url(node.speaker, self.doc.staff)
        line = self.paragraph(Paragraph(byline(node, board.day, about)))
        return self.join([line, *([self.block(node.embed)] if node.embed is not None else [])])

    def linked_embed(self, node: Embed, label: str, href: str = "", cite: str = "") -> str:
        """An embed as a link saying what it is, for wherever it cannot play.

        The warning is a line of its own ahead of the link, rather than the
        start of the link's text: the link is named for the video, and the
        warning is something to read before following it.
        """
        # `cite` is the post's citation, for a link that goes somewhere else.
        target = href or ("" if node.copy else node.url)
        link = self.paragraph(Paragraph([Text(label, href=target)])) + cite
        # One run, however the line was written, so it reads as one bold line.
        written = "".join(i.text for i in node.warning if isinstance(i, Text)).strip()
        warning = self.paragraph(Paragraph([Text(written, bold=True)]))
        credit = self.paragraph(Paragraph(node.credit))
        return self.join(
            [*([warning] if node.warning else []), link, *([credit] if node.credit else [])]
        )

    def inlines(self, content: list[Inline]) -> str:
        return "".join(
            self.text(*node) if isinstance(node, tuple) else self.inline(node)
            for node in bullet_runs(content)
        )

    def sentences(self, content: list[Inline]) -> str:
        """`content` with one line per sentence, for a format whose source is diffed.

        Split with each footnote reference standing in as one character,
        so a sentence ending in one, as the house style ends it, `day.[^1] Only`,
        ends after the reference, whatever markup the format writes it in.
        A footnote's own paragraphs are split as they are rendered, inside a reference,
        so the references being collected are set aside for them and then taken back.
        """
        held = self._notes
        self._notes = []
        try:
            text = self.inlines(content)
            notes = self._notes
        finally:
            self._notes = held
        lines = "\n".join(split(text))
        return lines.translate({NOTE_FIRST + n: note for n, note in enumerate(notes)})

    def inline(self, node: Inline) -> str:
        match node:
            case Text():
                return self.text(node)
            case LineBreak():
                return self.line_break(node)
            case FootnoteRef():
                rendered = self.footnote_ref(node)
                if self._notes is None:
                    return rendered
                self._notes.append(rendered)
                return chr(NOTE_FIRST + len(self._notes) - 1)
            case Image():
                return self.image(node)

    # ---- overridable ------------------------------------------------

    def join(self, parts: list[str]) -> str:
        return self.separator.join(p for p in parts if p)

    @abstractmethod
    def document(self, doc: Document) -> str: ...

    @abstractmethod
    def heading(self, node: Heading) -> str: ...

    @abstractmethod
    def paragraph(self, node: Paragraph) -> str: ...

    @abstractmethod
    def list_(self, node: List) -> str: ...

    @abstractmethod
    def figure(self, node: Figure) -> str: ...

    @abstractmethod
    def table(self, node: Table) -> str: ...

    def chart(self, node: Chart) -> str:
        """The chart as a figure, and the table it is drawn from under it, for its numbers."""
        return self.join([self.figure(node.figure), self.chart_data(node.table)])

    def figure_data(self, node: Figure) -> list[str]:
        """The table under a figure that is a chart linked from Sheets, if it is one."""
        return [self.chart_data(node.data)] if node.data is not None else []

    def chart_data(self, node: Table) -> str:
        """The table a chart is drawn from."""
        return self.table(node)

    @abstractmethod
    def embed(self, node: Embed, card: Card) -> str:
        """A video or post its platform described, which `playable` vouches for."""

    @abstractmethod
    def text(self, node: Text, *more: Text) -> str:
        """`node`, and `more` of the same style and link around its route bullets,
        as `bullet_runs` puts them together."""

    @abstractmethod
    def line_break(self, node: LineBreak) -> str: ...

    @abstractmethod
    def footnote_ref(self, node: FootnoteRef) -> str: ...

    @abstractmethod
    def image(self, node: Image) -> str: ...


PLATFORM_NAMES = {
    Platform.YOUTUBE: "YouTube",
    Platform.X: "X",
    Platform.BLUESKY: "Bluesky",
    Platform.DRIVE: "",
}


def embed_label(node: Embed, card: Card) -> str:
    """One line saying what an embed is, for an output that cannot play it.

    A video is its title and who posted it; a post is who posted it and what it says,
    in full, because on paper there is no clicking through to read the rest.
    The `Video:` line's own name for it comes first, where it gave one.
    """
    where = PLATFORM_NAMES[node.platform]
    match node.platform:
        case Platform.YOUTUBE:
            played = (
                ""
                if node.end is None
                else f", {clock_text(node.start)}\u2013{clock_text(node.end)}"
            )
            return f"Video: {node.title or card.text} ({card.author} on {where}{played})"
        case Platform.DRIVE:
            return node.title or "Video"
        case _:
            said = f"{card.author} on {where}: \u201c{card.text}\u201d"
            return f"{node.title}, from {said}" if node.title else said


TEXT_FRAGMENT = "#:~:text="
"""The start of a link's text fragment, which tells the browser what to highlight.

Not part of the address: it is 300 characters of percent-encoded sentence on
some of these, and a reader checking where a citation goes is reading the host
and the path. The link still carries it, so the page still opens on the
sentence it was citing.

Cut on the marker rather than on the `#`: an ordinary fragment is an anchor in
the page and belongs in what is shown.
"""


def shown_url(url: str) -> str:
    """A source URL as the entry prints it: the address, without the machinery.

    The scheme goes, the way every address written for a person to read drops
    it, and so does a text fragment, and a leading `www.`. Only what is shown
    is shortened; the link is the URL the document holds.
    """
    return url.split("://", 1)[-1].partition(TEXT_FRAGMENT)[0].removeprefix("www.")
