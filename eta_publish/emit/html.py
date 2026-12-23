"""HTML two ways: a fragment to embed, and a page to read.

Scoped to `.eta-report` so the same CSS works inlined into the pasted fragment
and injected once site-wide under Custom CSS.
A Squarespace code block applies no styling of its own,
so without this the captions, table of contents, and footnotes
render as undifferentiated body text.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path
from typing import cast, override
from urllib.parse import quote

import htpy
from htpy import Element, Node
from htpy._types import Renderable
from markupsafe import Markup

from ..assets import read
from ..board_meeting import clock_text
from ..naming import (
    ASSET_DIR,
    CAPTIONS_LANGUAGE,
    IMAGE_DIR,
    VIDEO_DIR,
    WEB_FORMATS,
    Kind,
    about_us_url,
    avatar_name,
    column_letters,
    content_anchor,
    has_png,
    has_web_copies,
    media_address,
    media_fragment,
    motion_href,
    path_kind,
    png_href,
    video_frame_name,
    warning_poster_name,
    web_href,
    web_widths,
)
from ..nodes import (
    VIDEO_TYPES,
    Archived,
    Block,
    Card,
    Document,
    Embed,
    Figure,
    Footnote,
    FootnoteRef,
    Heading,
    Image,
    Inline,
    LineBreak,
    List,
    ListItem,
    ListKind,
    Notice,
    Paragraph,
    Platform,
    Table,
    Text,
    bullet_runs,
    plain_text,
)
from ..routes import BULLETS, Bullet
from ..squarespace import SITE_NAME
from .base import (
    PLATFORM_NAMES,
    Emitter,
    contributors_note,
    shown_url,
    warning_markup,
)

# Only styles what the emitter produces, inheriting the rest from the theme,
# so a publication does not fight the site around it.
PUBLICATION_CSS = read("publication.css")

# Positions the footnote tooltip, which the stylesheet cannot:
# whether there is room under the reference is a question about the window,
# and the answer changes with the scroll position.
# Without this the tooltip still appears on hover, under the reference,
# and is only in the wrong place near an edge of the screen.
PUBLICATION_JS = read("publication.js")


# A Squarespace code block holds 400 KB.
# Warn well before that: the limit is what the editor accepts,
# not what is pleasant to paste, and 200 KB into a textarea is already slow to save.
CODE_BLOCK_LIMIT = 400_000
CODE_BLOCK_WARN = 250_000


type Piece = Renderable | str | int | bool | None | Iterable[Piece]
"""`htpy`'s `Node`, less the callable, which nothing here is.

Leaving it out is what lets `pyrefly` read the file:
it matches an element against every other member of that union on its own,
and against the whole union only once the callable is gone.
The narrowing is this file's, not a doubt about the library.
"""


@dataclass
class Lightbox:
    """A figure as its lightbox shows it, gathered on the walk and written after the back matter."""

    address: str
    """Its id, which a link's `#` opens it at: see `media_address`."""
    anchor: str
    """The figure's id, which closing it goes back to."""
    media: Piece
    label: str
    captions: Piece
    downloads: Piece = None
    """The file in other formats, for an SVG: see `HtmlEmitter.downloads`."""


class Tag(Element):
    """An element that takes the children this file has to give it.

    One place says the narrowing is deliberate, rather than every tag on the page.
    """

    @override
    # A parameter narrowed on purpose, which is worth saying out loud twice
    # rather than turning either checker off over.
    # pyrefly: ignore[bad-override]
    def __getitem__(self, children: Piece) -> Tag:  # ty: ignore[incompatible-method-override]
        return super().__getitem__(cast(Node, children))


class Tags:
    """Every tag, by name, as a `Tag`.

    Void elements are not here: `htpy.br` and `htpy.img` hold nothing,
    and a `Tag` would offer to put something in them.
    """

    def __getattr__(self, name: str) -> Tag:
        return Tag(name.rstrip("_"))


tag = Tags()


def joined(separator: Piece, parts: Iterable[Piece]) -> Piece:
    """`parts` with `separator` between them, still as nodes.

    The string equivalent would flatten each part on the way past,
    which is where escaping gets lost.
    """
    out: list[Piece] = []
    for i, part in enumerate(parts):
        if i:
            out.append(separator)
        out.append(part)
    return out


def lines(parts: Iterable[Piece]) -> Piece:
    """One part per line.

    A newline between two blocks is whitespace HTML collapses,
    and it is what makes a diff of a rebuilt publication readable.
    """
    return joined("\n", parts)


def words(*runs: Text) -> Piece:
    """What `runs` say, each route bullet drawn as one, with no other formatting."""
    return [bullet_piece(BULLETS[run.bullet]) if run.bullet else run.text for run in runs]


def bullet_piece(bullet: Bullet) -> Piece:
    """A route bullet, as the text it says with `publication.css` drawing it.

    Its colors are its own rather than the stylesheet's, which no page's dark mode changes.
    What an express one says after its number is there to be heard, copied, and searched for,
    and not seen, since the diamond shows it.
    """
    shape = "diamond" if bullet.express else "circle"
    long = " route-long" if len(bullet.letters) > 1 else ""
    said = bullet.spoken.removeprefix(bullet.letters)
    return tag.span(
        class_=f"route route-{shape}{long}",
        style=f"background-color: {bullet.color}; color: {bullet.text_color}",
    )[bullet.letters, tag.span(class_="route-said")[said] if said else None]


def markup(node: Piece) -> Markup:
    """A tree of `htpy` nodes as the string the rest of the emitter passes around.

    `Markup` rather than a bare `str` because the difference matters on the way
    back in: a value that has already been escaped must not be escaped again
    when it is placed inside the next element.
    """
    return Markup(htpy.fragment[node])


HTML_H2 = 2
"""The heading level a piece is cut at.

`h2` is what a publication's sections are: `Heading 1` in the document,
which publishes one level down because the headline is the `h1`.
"""


def link_mark(anchor: str, what: str = "section") -> Tag:
    """The link a block carries to itself.

    Ahead of the block's own content rather than after it,
    so every mark on the page hangs in one column.
    The `#` is the stylesheet's,
    so quoting a heading does not copy a character nobody wrote.
    """
    return tag.a(class_="link-mark", href=f"#{quote(anchor)}", aria_label=f"Link to this {what}")


def credited(name: str, staff: tuple[str, ...]) -> Piece:
    """A contributor's name, linked to their entry on ETA's staff page if `staff` lists them."""
    href = about_us_url(name, staff)
    return tag.a(href=href)[name] if bool(href) else name


BANNER_CSS = read("banner.css")
"""How a `Banner` looks, carried in the page it is on, since only a build with banners has one:
in `page.css` it would be linked by every page, including those that show none."""

BUILT_CSS = read("built.css")
"""How a `Banner` says what the drafts site was built from,
carried only by a page that says it:
in `BANNER_CSS` it would change every committed page with a banner, for a line none shows."""

BUILT_JS = read("built.js")
"""What shows the title of the pull request a `Banner` names on a long press,
carried only by a page that says what it was built from, as `BUILT_CSS` is."""

LOCAL_TIME_JS = read("local-time.js")
"""What shows a time a page says in the reader's own time zone, where its markup has it in UTC:
when a `Banner`'s commit was made, and when a draft in the site index is due.
Carried only by a page that says one."""


@dataclass(frozen=True)
class Banner:
    """Which kind of publication a preview page is, said across the top of it.

    Only the preview page carries one:
    the fragment that is published never does.
    """

    label: str
    """The kind: `Automatically Published`, for one."""

    says: Piece
    """What that kind is, in a sentence, linking where a live publication is live."""

    doc: str = ""
    """The Google Doc the page is built from, for a reviewer to comment on or fix what they read."""

    squarespace: str = ""
    """The page beside this one showing the publication as etany.org would,
    `report.squarespace.min.html`, relative to it."""

    built: Piece | None = None
    """On the drafts site, what it was built from (see `provenance.says`), in one short line;
    None anywhere else, where the page is the same whichever commit built it."""


def kind_class(label: str) -> str:
    """The class `banner.css` colors the kind called `label` by:
    `kind-manually-published` for `Manually Published`."""
    return "-".join(["kind", *label.lower().split()])


def banner_markup(banner: Banner, phase: str = "") -> str:
    """`banner` as the strip at the top of a page, with the stylesheet it needs.

    A draft's `phase` goes last, after what the banner says,
    on a line of its own on a phone: it is one more thing about the kind of page this is,
    so it shares the strip rather than adding one under it.
    On the drafts site, what the page was built from goes in the strip too,
    which a reviewer already reads to know what they are looking at:
    in its upper right on a wider screen, and under all of the rest on a phone.
    The rest is then held in one `kind-main`, the column `built.css` sets beside it.

    The Google Doc and the Squarespace preview first, in the banner's upper left,
    where a reviewer looks first, on a line of their own on a phone,
    where beside the kind they would wrap into the sentence.
    """
    links: list[Piece] = []
    if banner.doc:
        links.append(tag.a(class_="kind-doc", href=banner.doc)["Google Doc"])
    if banner.squarespace:
        if links:
            links.append(" \N{MIDDLE DOT} ")
        links.append(
            tag.a(class_="kind-squarespace", href=banner.squarespace)["Squarespace Preview"]
        )
    doc: list[Piece] = []
    if links:
        doc = [tag.span(class_="kind-links")[*links], " "]
    main: list[Piece] = [
        *doc,
        tag.strong(class_="kind-label")[banner.label],
        " ",
        banner.says,
        *([" ", tag.span(class_="kind-phase")[_phase_parts(phase)]] if phase else []),
    ]
    if banner.built is None:
        return markup(
            [
                tag.style[Markup(f"\n{BANNER_CSS}")],
                "\n",
                tag.div(class_=f"kind-banner {kind_class(banner.label)}", role="note")[*main],
            ]
        )
    return markup(
        [
            tag.style[Markup(f"\n{BANNER_CSS}\n{BUILT_CSS}")],
            "\n",
            tag.div(class_=f"kind-banner {kind_class(banner.label)}", role="note")[
                tag.span(class_="kind-main")[*main],
                " ",
                tag.span(class_="kind-built built")[banner.built],
            ],
            tag.script[Markup(f"\n{LOCAL_TIME_JS}\n{BUILT_JS}")],
        ]
    )


SITE_URL = "https://www.etany.org/"
"""Where the page's header bar links: the organization's own site."""


def site_header_markup(asset_base: str) -> str:
    """The bar above a preview page's headline that says whose publication it is:
    the logo and the organization's name, linking to the organization's site.

    Not the site's header, which carries its navigation and its donate button:
    a preview is not a page of the site, and a link to one that goes nowhere is worse than none.
    The name is text rather than part of a picture, so it is read, selected, and translated.
    The picture is decoration beside it, with no text of its own.
    """
    return markup(
        tag.header(class_="site-header")[
            tag.a(href=SITE_URL)[
                htpy.img(src=f"{asset_base}/logo.svg", alt="", width="32", height="32"),
                tag.span["Effective Transit Alliance"],
            ]
        ]
    )


def _phase_parts(phase: str) -> list[Piece]:
    """`Phase: ` and the phase, as `phase_markup` and the banner both write them."""
    return [tag.span(class_="phase-label")["Phase: "], phase]


def phase_markup(phase: str) -> str:
    """What a reader of a draft has to be told before reading it.

    Labelled `Phase:`, because the state on its own is a word like `Compositing`
    that means nothing to a reader who does not already know what it is a phase of.

    A function rather than only a method,
    because `publication_page` writes it above the headline
    and never walks to it.
    A page with a banner puts the phase in the banner instead, with `banner_markup`.
    """
    if not phase:
        return ""
    return markup(tag.p(class_="phase")[_phase_parts(phase)])


def player_url(node: Embed, card: Card) -> str:
    """The platform's own player for `node`, which the script loads on click.

    Each is an `iframe` of the platform's, rather than its embed script,
    so nothing of theirs runs in the publication's page even once it is playing.
    `youtube-nocookie.com` is YouTube's own address for a player that sets
    no cookie until the video is played.
    """
    match node.platform:
        case Platform.YOUTUBE:
            start = f"&start={node.start}" if node.start else ""
            end = f"&end={node.end}" if node.end is not None else ""
            return f"https://www.youtube-nocookie.com/embed/{node.key}?autoplay=1{start}{end}"
        case Platform.X:
            return f"https://platform.twitter.com/embed/Tweet.html?id={node.key}&dnt=true"
        case Platform.BLUESKY:
            rkey = node.key.split("/", 1)[1]
            return f"https://embed.bsky.app/embed/{card.did}/app.bsky.feed.post/{rkey}"
        case Platform.DRIVE | Platform.AUDIO:
            return ""


PDF_ICON = (
    '<svg aria-hidden="true" viewBox="0 0 16 16" width="1em" height="1em" fill="none" '
    'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M8 2v8M4.5 6.5 8 10l3.5-3.5M3 13h10"/></svg>'
)
"""A download arrow, drawn in the text's color so it follows the site's."""

YOUTUBE_BUTTON = (
    '<svg aria-hidden="true" viewBox="0 0 68 48" width="68" height="48">'
    '<path fill="#f03" d="M66.5 7.7c-.8-2.9-2.5-5.4-5.4-6.2C55.8.1 34 0 34 0S12.2.1 6.9 1.6'
    "C4 2.3 2.3 4.8 1.5 7.7.1 13 0 24 0 24s.1 11 1.5 16.3c.8 2.9 2.5 5.4 5.4 6.2"
    "C12.2 47.9 34 48 34 48s21.8-.1 27.1-1.6c2.9-.7 4.6-3.2 5.4-6.1C67.9 35 68 24 68 24"
    's-.1-11-1.5-16.3z"/><path fill="#fff" d="M45 24 27 14v20"/></svg>'
)
"""The play button YouTube's own player has."""


class HtmlEmitter(Emitter):
    extension = ".html"

    def __init__(
        self,
        image_base: str = "",
        inline_css: bool = True,
        inline_js: bool = True,
        inline_phase: bool = True,
        asset_base: str = "",
        pdf_href: str = "",
        source_brackets: bool = False,
        page_assets: str = "",
        *,
        site_url: str,
    ) -> None:
        super().__init__()
        self.image_base = image_base.rstrip("/")
        # Where the site is served, for what a fragment links there with no `asset_base`.
        self.site_url = site_url
        # Where a page finds the site's assets beside it, as it links its stylesheet;
        # empty for the fragment, whose `asset_base` says where they are.
        self.page_assets = page_assets
        # Turn off once `PUBLICATION_CSS` lives in the site's Custom CSS.
        self.inline_css = inline_css
        # Off for a page, which links one copy; on for the fragment, which
        # is pasted somewhere with nothing to link to.
        self.inline_js = inline_js
        # Where the fragment links what it does not carry: the site's copies.
        # Empty for a page, which links its own.
        self.asset_base = asset_base
        # Off for a page, which writes the phase above the headline itself;
        # on for the fragment, which emits it with the rest of the publication.
        self.inline_phase = inline_phase
        # Where the publication's PDF is, as the masthead links it; empty for no link.
        self.pdf_href = pdf_href
        # Whether a cited link shows its `[n]` where it hovers. Off, the
        # number is still in the markup, where the backlinks land, and is the
        # first thing in the box the link carries.
        self.source_brackets = source_brackets
        self._in_tip = False
        """Whether what is being emitted is the box a reference carries,
        which is a copy of a note and so cannot carry boxes of its own."""
        self._copying = False
        """Whether what is being emitted is a lightbox's copy of a caption:
        no ids, which the caption has, and no uses, which the caption counted,
        but links the keyboard stops at, since nothing else in the lightbox is the way there."""
        self._lightboxes: list[Lightbox] = []
        self._taken: set[str] = set()
        # A paragraph's id is its section's id and its place in that section,
        # so both reset at every heading.
        self._scope = ""
        self._paragraphs = 0
        self._marked = True
        self._footnote_uses: dict[int, int] = {}
        self._source_uses: dict[str, int] = {}
        """How many times each source has been cited so far in this walk,
        which is which backlink letter the next citation of it gets."""
        self._lead: Piece = None
        """Markup for the next paragraph to open with, inside its own tag.

        A footnote's way back into the text belongs in the first line of the
        note rather than on a line of its own above it.
        The paragraph that takes it clears it, so it is placed once.
        """

    @override
    def join(self, parts: list[str]) -> str:
        """As the base class, but joined as nodes so the markup survives the join.

        The base class joins with a separator, flattening to a plain string,
        which is exactly what the next element would escape on the way in.
        """
        return markup(joined(self.separator, [part for part in parts if part]))

    @override
    def inlines(self, content: list[Inline]) -> str:
        """As `join`, for the run of inline nodes inside a block."""
        return markup(
            [
                self.text(*node) if isinstance(node, tuple) else self.inline(node)
                for node in bullet_runs(content)
            ]
        )

    def anchor(self, prefix: str, text: str) -> str:
        """An id for a block, unique within the page.

        Two blocks saying exactly the same thing hash the same,
        and the second gets a counted suffix.
        That suffix is positional, which nothing else here is,
        but the blocks are indistinguishable.
        """
        return self.take(content_anchor(prefix, text))

    def take(self, base: str, extension: str = "") -> str:
        """`base` and `extension`, or the first counted variant not already used,
        counted before the extension: `name-2.png`, as a second file of that name would be."""
        candidate = base + extension
        n = 1
        while candidate in self._taken:
            n += 1
            candidate = f"{base}-{n}{extension}"
        self._taken.add(candidate)
        return candidate

    def take_media(self, file: str) -> str:
        """A `media_address` for `file` not already used:
        a picture placed twice has two lightboxes."""
        extension = Path(file).suffix
        return self.take(media_address(file).removesuffix(extension), extension)

    @override
    def document(self, doc: Document) -> str:
        return self.join(self.wrapped(self.whole(doc)))

    def restart(self, doc: Document) -> None:
        """Forget what the last document allocated.

        Every id on the page is allocated while walking it,
        so a second walk of the same document has to start where the first did
        or it produces the same ids suffixed to avoid themselves.

        Called by `groups`, which is the walk. A publication emitted whole and the
        same publication emitted in pieces are two walks of one document,
        and the pieces have to carry the ids the whole one published.

        The document is set here as well as by `emit`, because a walk needs it:
        a footnote reference carries a copy of its note, which is read off the
        document rather than passed down the tree.
        """
        self.doc = doc
        self.number_sources(doc)
        self._taken = {
            "title",
            "subtitle",
            "table-of-contents",
            "footnotes",
            "sources",
            "contributors",
        }
        self._footnote_uses.clear()
        self._source_uses = {}
        self._scope = ""
        self._paragraphs = 0
        self._marked = True
        self._lead = None
        self._lightboxes = []
        self._taken.update(b.anchor for b in doc.blocks if isinstance(b, Heading))

    def whole(self, doc: Document) -> list[str]:
        """Everything in the publication, in one group."""
        return [part for group in self.groups(doc) for part in group]

    def wrapped(self, group: list[str]) -> list[str]:
        """One group as a standalone fragment: what a piece is, and what a publication is.

        The stylesheet and the script ride on each, and each is its own
        `.eta-report` div, so consecutive code blocks still pick up the same CSS.
        """
        shell = []
        if self.inline_css:
            shell.append(markup(tag.style[Markup(f"\n{PUBLICATION_CSS}")]))
        elif self.asset_base:
            href = f"{self.asset_base}/publication.css"
            shell.append(markup(htpy.link(rel="stylesheet", href=href)))
        # Unlike the stylesheet, which a site can carry once under Custom CSS,
        # this travels with the publication: it is small, and a fragment pasted
        # without it puts a tooltip off the edge of the screen.
        if self.inline_js:
            shell.append(markup(tag.script[Markup(f"\n{PUBLICATION_JS}")]))
        elif self.asset_base:
            src = f"{self.asset_base}/publication.js"
            shell.append(markup(htpy.script(src=src, defer=True)))
        # The one pair of tags written out rather than built:
        # a group is a list of lines the caller joins, and the wrapper opens
        # before the first and closes after the last, so there is no element
        # here whose children they are. Both hold nothing from the document,
        # which is what makes writing them safe.
        root = "eta-report" if self.source_brackets else "eta-report no-source-brackets"
        return [*shell, Markup(f'<div class="{root}">'), *group, Markup("</div>")]

    def groups(self, doc: Document) -> list[list[str]]:
        """The publication in the groups a split cuts it into: one per `h2` in the body.

        Everything ahead of the first heading goes with the first group,
        and the back matter with the last, which is where they read.

        Cut here rather than out of the finished markup:
        the emitter knows which block is a second-level heading,
        where the markup only knows that some line starts with `<h2 id=`.
        """
        self.restart(doc)
        parts = []
        parts.append(self.phase(doc))
        parts.append(self.masthead(doc))
        parts.append(self.toc(doc))

        groups: list[list[str]] = [[part for part in parts if part]]
        for block, markup in self.chunks(doc.body):
            if isinstance(block, Heading) and block.level == HTML_H2:
                groups.append([])
            if markup:
                groups[-1].append(markup)

        back = [
            part
            for part in (
                self.footnotes(doc),
                self.sources(doc),
                self.contributors(doc),
                self.lightboxes(),
            )
            if part
        ]
        groups[-1].extend(back)
        return [group for group in groups if group]

    def masthead(self, doc: Document) -> str:
        """The headline, standfirst and dateline, beside the hero where there is room.

        The site's own publications set the title beside the picture on a wide
        screen, so this does too, and the stylesheet stacks them on a phone.

        The warnings come between the dateline and the hero,
        because stacked, the hero fills the screen
        and a warning under it is a warning nobody scrolls to;
        side by side, the stylesheet moves them under both.
        In the fragment as well as the page, so that a publication pasted into the
        live site with warnings still on it says so at the top.

        Only a report's is on the navy band: any other kind's is `plain`.
        That is the kind marked, so the reports pasted into the live site before keep their band.
        """
        report = (path_kind(doc.slug) or Kind.REPORT) is Kind.REPORT
        text = tag.div(class_="masthead-text")[
            Markup(self.publication_title(doc)),
            Markup(self.standfirst(doc)),
            Markup(self.dateline(doc)),
            Markup(self.pdf_link()),
        ]
        hero = self.blocks([doc.hero] if doc.hero is not None else [])
        return markup(
            tag.div(class_="masthead" if report else "masthead plain")[
                "\n",
                Markup(self.overline(doc)),
                text,
                "\n",
                Markup(self.warnings(doc)) if doc.warnings else None,
                Markup(hero) if hero else None,
                "\n",
            ]
        )

    def overline(self, doc: Document) -> str:
        """What the publication is one of, across the top of both the headline and the hero."""
        if doc.overline is None:
            return ""
        left, right = doc.overline
        return markup(tag.p(class_="overline")[tag.span[left], " ", tag.span[right]]) + "\n"

    def publication_title(self, doc: Document) -> str:
        """The headline, which belongs to the fragment as it does the page."""
        headline = self.inlines(doc.headline) if doc.headline else doc.title
        return markup(tag.h1(id="title")[self.mark("title", "title"), headline])

    def standfirst(self, doc: Document) -> str:
        """The document's `Subtitle`, under the headline, and nothing when it has none."""
        if not doc.subtitle:
            return ""
        return markup(
            tag.p(class_="standfirst", id="subtitle")[
                self.mark("subtitle", "standfirst"), Markup(self.inlines(doc.subtitle))
            ]
        )

    def contributors(self, doc: Document) -> str:
        """Who is credited, in a section at the end, the way ETA credits them.

        Not a byline under the title: a publication is the work of most of a chapter,
        and nine names above the first paragraph read as a masthead rather than a credit.

        The names come from `Public Contributors:`, in the order the document lists them,
        because the header block is the one place the credits are maintained.
        No `Public Contributors:` means no section at all.

        A name on ETA's staff page links to its entry there, see `about_us_url`.
        """
        names = doc.credits
        if not names:
            return ""
        return markup(
            tag.section(class_="contributors", id="contributors")[
                "\n",
                tag.h2[self.mark("contributors"), "Contributors"],
                "\n",
                tag.p[contributors_note(doc)],
                "\n",
                tag.ul["\n", lines(tag.li[credited(name, doc.staff)] for name in names), "\n"],
                "\n",
            ]
        )

    def phase(self, doc: Document) -> str:
        """What a reader of a draft has to be told before reading it.

        Above the dateline rather than below it, because it qualifies the whole page:
        the date a draft is due says nothing useful
        until you know it is a draft you are holding.
        """
        return phase_markup(doc.phase) if self.inline_phase else ""

    def dateline(self, doc: Document) -> str:
        """When the publication went out, from `Final Due Date:` in the header.

        Plain text rather than a `<time>`,
        which only carries machine-readable meaning with an ISO stamp:
        `date_text` keeps the string the chip displays and drops the timestamp behind it.
        """
        date = doc.dateline
        if not date:
            return ""
        return markup(tag.p(class_="dateline", id="date")[self.mark("date", "date"), date])

    def pdf_link(self) -> str:
        """A link to the publication as a PDF, for a reader who wants to print or keep it."""
        if not self.pdf_href:
            return ""
        return markup(
            tag.p(class_="pdf", id="pdf")[
                tag.a(class_="pdf-button", href=self.pdf_href)[Markup(PDF_ICON), "Download PDF"]
            ]
        )

    def warnings(self, doc: Document) -> str:
        """Everything the build has to say about this publication, where it will be read.

        A warning names a field, a file, or a line in backticks,
        rendered as code rather than shown with the backticks in it.
        """
        if not doc.warnings:
            return ""
        return markup(
            tag.div(class_="warnings")[
                tag.strong["Warnings"],
                tag.ul[lines(tag.li[self.marked_up(w)] for w in doc.warnings)],
            ]
        )

    def marked_up(self, warning: Notice) -> str:
        """One warning as HTML: names as code, what gets cut struck through,
        and what the warning is pointing at highlighted inside the value.

        The highlight is what a browser has and a file does not:
        a pair of spaces is a space here, however it is written,
        so the dots say how many there are and the mark says which they are.
        """
        return Markup(
            warning_markup(
                warning,
                code=lambda c: markup(tag.code[c]),
                cut=lambda c: markup(tag.s[c]),
                text=lambda t: markup(t),
                quote=lambda q: markup(tag.blockquote[Markup(q)]),
                bullets=lambda items: markup(tag.ul[[tag.li[Markup(i)] for i in items]]),
                marked=lambda before, mark, after: markup(tag.code[before, tag.mark[mark], after]),
                link=lambda u: markup(tag.a(href=u)[tag.code[u]]),
            )
        )

    def toc(self, doc: Document) -> str:
        """The sections, as a list rather than the run of pipe-separated links
        the live publication uses, which has nowhere to put a subsection.

        Every heading the page shows is listed, the back matter this emitter
        writes included, rather than the live publication's top two levels.

        A document with no headings of its own gets no table of contents:
        a table listing only the footnotes is a link.
        """
        headings = doc.headings()
        if not headings:
            return ""
        headings = headings + self.back_matter(doc)
        return markup(
            tag.nav(class_="toc", id="table-of-contents", aria_label="Table of contents")[
                "\n",
                # Collapsed, so a reader reaches the text without scrolling past
                # every heading first; the summary is the one line left showing.
                tag.details[
                    "\n",
                    # A heading, as the back matter's are, so it reads as one of them.
                    tag.summary[
                        tag.h2[
                            self.mark("table-of-contents", "table of contents"), "Table of Contents"
                        ]
                    ],
                    "\n",
                    self.toc_list(headings),
                    "\n",
                ],
                "\n",
            ]
        )

    def back_matter(self, doc: Document) -> list[Heading]:
        """The sections this emitter appends, as headings a table can list.

        At the top level, so they close the appendices rather than joining them:
        the footnotes are not part of the last section,
        whatever level the document gives that section's neighbours.
        """
        sections = []
        if doc.footnotes:
            sections.append(Heading(level=2, anchor="footnotes", content=[Text("Footnotes")]))
        if doc.sources:
            sections.append(Heading(level=2, anchor="sources", content=[Text("Sources")]))
        if doc.credits:
            sections.append(Heading(level=2, anchor="contributors", content=[Text("Contributors")]))
        return sections

    def toc_list(self, headings: list[Heading]) -> Tag:
        """The headings as nested lists, one level of nesting per level.

        A heading that skips a level, an `h4` directly under an `h2`,
        opens one list rather than two:
        the empty list a strict reading emits is an indent with nothing in it.
        """
        # The shallowest level rather than the first heading's:
        # a document may open with a subsection, and the outermost list has to
        # hold every heading or the ones above it are left with nowhere to go.
        entries, rest = self.toc_level(headings, min(h.level for h in headings))
        assert not rest, "the outermost list holds every heading"
        return entries

    def toc_level(self, headings: list[Heading], depth: int) -> tuple[Tag, list[Heading]]:
        """A list of everything at `depth` or below, and the headings left over.

        A heading deeper than the one before it opens a list under that entry,
        which this calls itself to build;
        one shallower than `depth` ends this list and is handed back
        to whichever call has a level shallow enough to hold it.
        """
        items: list[Piece] = []
        while headings and headings[0].level >= depth:
            heading, headings = headings[0], headings[1:]
            runs = [node for node in heading.content if isinstance(node, Text)]
            link = tag.a(href=f"#{heading.anchor}")[words(*runs)]
            if headings and headings[0].level > heading.level:
                nested, headings = self.toc_level(headings, headings[0].level)
                items.append(tag.li[link, "\n", nested])
            else:
                items.append(tag.li[link])
        return tag.ul["\n", lines(items), "\n"], headings

    def source_ref(self, href: str) -> Piece:
        """The `[12]` after a link, which is the way to its entry in Sources.

        Hovering shows the pair, but a phone has no hover and a printed page
        has no links at all, so the way to the archived copy cannot be the
        tooltip. This is the one that always works.

        Bracketed, where a footnote reference is a bare number: the two ride
        at the same height and there are two numbering schemes on one page, so
        the brackets are what tells `[12]` from footnote 12 at a glance.

        Built as a `sup` around an `a`, the same shape `footnote_ref` writes,
        rather than one `a` carrying both, for the symmetry. (`biome` 2.3.14
        also failed to lay out a long caption with the flatter form, with an
        internal error; 2.5.15 lays out either.)

        Inside the box a reference carries it gets no id and does not count as
        a use: that box is a copy of a note emitted a second time, and the
        note's own citation is the one the backlink has to land on.
        """
        number = self.source_number(href)
        if not number:
            return None
        if self._in_tip or self._copying:
            return tag.sup(class_="source-ref")[
                tag.a(tabindex="-1" if self._in_tip else None, href=f"#src{number}")[f"[{number}]"]
            ]
        use = self._source_uses[href] = self._source_uses.get(href, 0) + 1
        return tag.sup(class_="source-ref", id=f"srcref{number}-{use}")[
            tag.a(href=f"#src{number}")[f"[{number}]"]
        ]

    def sources(self, doc: Document) -> str:
        """Every source the publication cites, with the archived copy beside it.

        The original first, because that is what the publication read and where the
        page still lives while it lives. The capture after it, because that is
        what is left when it does not.
        """
        if not doc.sources:
            return ""
        uses = doc.source_uses
        items = [
            self.source(number, url, uses.get(url, 1))
            for number, url in enumerate(doc.sources, start=1)
        ]
        return markup(
            tag.section(class_="sources", id="sources")[
                "\n",
                tag.h2[self.mark("sources"), "Sources"],
                "\n",
                tag.ol["\n", lines(items), "\n"],
                "\n",
            ]
        )

    def source(self, number: int, url: str, uses: int) -> Tag:
        """One entry: the ways back to it, its archived copy, and the source.

        Each of the three in a box of its own, so that the list can line them
        up in columns: the arrows, then the archives, then the addresses.
        The archive before the address rather than after it, so that it stays
        beside the arrows where a long address would push it onto a line of its own.

        A source cited once gets a bare arrow, as a footnote does. One cited
        six times gets an arrow per citation, lettered, because an arrow that
        can only return to the first of six is wrong five times.
        Past `z` the letters go on as a spreadsheet's columns do, `aa` and `ab`.
        """
        back: list[Piece] = []
        for use in range(1, uses + 1):
            mark = "\u2191" if uses == 1 else f"\u2191{column_letters(use - 1).lower()}"
            where = f"citation {use} of this source" if uses > 1 else "this source"
            back.extend(
                [
                    tag.a(
                        href=f"#srcref{number}-{use}",
                        class_="source-back",
                        aria_label=f"Back to {where} in the text",
                    )[mark],
                    " ",
                ]
            )
        return tag.li(id=f"src{number}")[
            tag.span(class_="source-backs")[back],
            tag.span(class_="source-archived")[self.source_archive(self.doc.archived(url))],
            # A space the grid ignores, and the line of text needs.
            " ",
            tag.a(class_="source-url", href=url)[shown_url(url)],
        ]

    def source_archive(self, archived: Archived | None) -> Piece:
        """What is said about the capture: where it is, or that there is none.

        A source nothing has captured says so rather than saying nothing.
        A link with no archive beside it and a link whose archive failed look
        identical on the page otherwise, and they are not the same thing.
        """
        if archived is None:
            return tag.span(class_="source-none")["(not archived)"]
        if archived.error and archived.version:
            return [
                "(versioned ",
                tag.a(class_="source-archive", href=archived.version)[archived.version_date],
                ")",
            ]
        if archived.error:
            return tag.span(class_="source-none")[f"(not archived: {archived.reason})"]
        return [
            "(archived ",
            tag.a(class_="source-archive", href=archived.snapshot)[archived.date],
            ")",
        ]

    def footnotes(self, doc: Document) -> str:
        if not doc.footnotes:
            return ""
        return markup(
            tag.section(class_="footnotes", id="footnotes")[
                "\n",
                tag.h2[self.mark("footnotes"), "Footnotes"],
                "\n",
                tag.ol["\n", lines(self.footnote(f) for f in doc.footnotes), "\n"],
                "\n",
            ]
        )

    def footnote(self, note: Footnote) -> str:
        uses = self._footnote_uses.get(note.number, 1)
        arrows: list[Piece] = []
        for use in range(1, uses + 1):
            suffix = "" if use == 1 else f"-{use}"
            where = "" if uses == 1 else f"reference {use} to "
            arrows.extend(
                [
                    tag.a(
                        href=f"#fnref{note.number}{suffix}",
                        class_="footnote-back",
                        aria_label=f"Back to {where}footnote {note.number} in the text",
                    )["↑" if uses == 1 else f"↑{use}"],
                    " ",
                ]
            )
        back = markup(arrows)
        # Inside the note's first paragraph, not before it: a paragraph is a
        # block, so an arrow ahead of one sits on a line of its own with the
        # note beginning underneath.
        # Handed to the paragraph to open with rather than spliced into the
        # markup afterwards, which would mean reading the tree back out of it.
        leads = bool(note.content) and isinstance(note.content[0], Paragraph)
        if leads:
            self._lead = back
        body = self.within(f"fn{note.number}", lambda: self.blocks(note.content))
        # The mark hangs outside the footnote's own number
        # rather than beside the arrow, which it crowded.
        mark = self.mark(f"fn{note.number}", "footnote")
        return markup(tag.li(id=f"fn{note.number}")[mark, None if leads else back, body])

    def tip(self, blocks: list[Block]) -> str:
        """A footnote as it reads, for the box its reference carries.

        Inline markup only, though the note is made of blocks:
        the box lives inside a `sup` inside a paragraph,
        where a `p` of its own would end the paragraph around it,
        so each block becomes a line and the lines are separated by breaks.
        A figure or a table has nothing to say in a line and says nothing.
        """
        shown: list[str] = []
        self._in_tip = True
        for block in blocks:
            match block:
                case Paragraph():
                    shown.append(self.inlines(block.content))
                case List():
                    shown.extend(
                        f"{'•' if block.kind is ListKind.BULLET else f'{n}.'} "
                        f"{self.inlines(item.content)}"
                        for n, item in enumerate(block.items, 1)
                    )
                case _:
                    continue
        self._in_tip = False
        return markup(htpy.fragment[joined(htpy.br, [line for line in shown if line])])

    def tip_text(self, blocks: list[Block]) -> str:
        """A footnote as one line of text, for deciding whether it has a box to show.

        Every kind of markup is dropped: what is being asked is whether the
        note says anything, and `tip` is what renders it once the answer is yes.
        """
        words: list[str] = []
        for block in blocks:
            content: list[Inline] = []
            if isinstance(block, Paragraph):
                content = block.content
            elif isinstance(block, List):
                content = [i for item in block.items for i in item.content]
            for node in content:
                if isinstance(node, Text):
                    words.append(node.text)
                elif isinstance(node, LineBreak):
                    words.append(" ")
            words.append(" ")
        return " ".join("".join(words).split())

    # ---- blocks -----------------------------------------------------

    @override
    def blocks(self, blocks: list[Block]) -> str:
        """Blocks in order, with runs of figures kept together in a row.

        The document has no way to say "these two go side by side",
        but it says they belong together
        by putting them one after another with nothing in between.
        A lone figure is left alone.
        """
        return self.join([markup for _, markup in self.chunks(blocks)])

    def chunks(self, blocks: list[Block]) -> list[tuple[Block, str]]:
        """The same markup, each piece paired with the block it starts at.

        What `blocks` joins, and what a split cuts between.
        A run of figures is one chunk paired with the first of them,
        because cutting into a row would leave half of it at the end of a piece.
        The tables of the charts among them come after it, in order, each with its chart's title,
        since one in the row would be set beside the charts as if it were another.
        """
        out: list[tuple[Block, str]] = []
        i = 0
        while i < len(blocks):
            run = list(takewhile(lambda block: isinstance(block, Figure), blocks[i:]))
            figures = [block for block in run if isinstance(block, Figure)]
            if len(figures) > 1:
                row = lines(self.figure(figure) for figure in figures)
                data = [table for figure in figures for table in self.figure_data(figure)]
                div = markup(tag.div(class_="figure-row")["\n", row, "\n"])
                out.append((blocks[i], self.join([div, *data])))
                i += len(figures)
            else:
                out.append((blocks[i], self.block(blocks[i])))
                i += 1
        return out

    def within(self, scope: str, emit: Callable[[], str]) -> str:
        """`emit()`, with the paragraphs inside it numbered from `scope`.

        A footnote and a table cell are made of paragraphs,
        but they are not passages of the publication:
        numbering them along with it would put 43 between 12 and 13.
        """
        was = self._scope, self._paragraphs, self._marked
        # And unmarked:
        # a footnote already has a mark and an arrow back to the text,
        # and a table cell has no margin to hang one in.
        # The ids are still there, for a link written by hand.
        self._scope, self._paragraphs, self._marked = scope, 0, False
        try:
            return emit()
        finally:
            self._scope, self._paragraphs, self._marked = was

    def mark(self, anchor: str, what: str = "section") -> Tag:
        return link_mark(anchor, what)

    def link(self, href: str) -> Tag:
        """An `a` for the prose, opened but not yet given what it holds.

        Inside the box a reference carries, every link is a copy of one the
        note already has, and the note is a jump away: the keyboard should
        walk past the copy rather than stop at it.
        """
        return tag.a(tabindex="-1" if self._in_tip else None, href=href)

    @override
    def heading(self, node: Heading) -> str:
        """Every heading carries a link to itself.

        A section of a publication this long is what people send each other,
        and the anchor is already there:
        this only gives the reader something to copy it from.
        """
        # The section every paragraph after this one is numbered within,
        # until the next heading opens the next one.
        self._scope, self._paragraphs = node.anchor, 0
        # The level is a number the document chose, so the element is looked up
        # by name.
        heading = getattr(tag, f"h{node.level}")
        return markup(heading(id=node.anchor)[self.mark(node.anchor), self.inlines(node.content)])

    @override
    def paragraph(self, node: Paragraph) -> str:
        """A paragraph is linkable, because a publication this long gets quoted
        a paragraph at a time.
        One holding no text is not: nothing to hash, and nothing anyone would link to."""
        lead, self._lead = self._lead, None
        if not plain_text(node.content):
            return markup(tag.p[lead, self.inlines(node.content)])
        self._paragraphs += 1
        counted = f"{self._scope}-p{self._paragraphs}" if self._scope else f"p{self._paragraphs}"
        anchor = self.take(counted)
        mark = self.mark(anchor, "paragraph") if self._marked else None
        return markup(tag.p(id=anchor)[lead, mark, self.inlines(node.content)])

    @override
    def list_(self, node: List) -> str:
        """The list is linkable; its items are not.

        An item is a line rather than a passage,
        and each would want an id derived from a few words a copy edit moves around."""
        listing = tag.ol if node.kind is ListKind.NUMBER else tag.ul
        text = " ".join(plain_text(item.content) for item in node.items)
        items = listing[self.items(node.items, listing)]
        if not text:
            return markup(items)
        # Wrapped, because a list may hold only list items:
        # the mark cannot be a child of the `ul` the way it is a child of a `p`,
        # and inside the first item it would hang beside that item's bullet.
        anchor = self.anchor("list", text)
        return markup(tag.div(class_="list-block", id=anchor)[self.mark(anchor, "list"), items])

    def items(self, items: list[ListItem], listing: Tag) -> Piece:
        out: list[Piece] = []
        for item in items:
            nested = listing[self.items(item.children, listing)] if item.children else None
            out.append(tag.li[self.inlines(item.content), nested])
        return out

    @override
    def figure(self, node: Figure) -> str:
        # `Figure.source` is not emitted:
        # it names the original file in Drive, for whoever assembles the publication,
        # and does not appear on the published page.
        # A figure whose SVG could not be had is published without a picture,
        # never with the raster standing in for it.
        unpublished = node.image.object_id in self.doc.unpublished
        # The caption as the picture's `title` too, which a pointer resting on
        # the picture shows, beside the `alt` that says what is in it.
        title = plain_text(node.caption) if node.caption else None
        anchor = self.take(node.image.filename)
        parts: list[Piece] = []
        if not unpublished:
            # Opening its lightbox, which links the file as the document holds it.
            file = self.doc.image_href(node.image)
            address = self.take_media(file)
            picture = self.picture(node.image, title)
            parts.append(tag.a(class_="full-size", href=media_fragment(address))[picture])
            self._lightboxes.append(
                Lightbox(
                    address=address,
                    anchor=anchor,
                    media=tag.a(
                        class_="lightbox-media",
                        href=self.image_src(file),
                        target="_blank",
                        rel="noopener",
                    )[self.picture(node.image, title, lightbox=True)],
                    label="Picture",
                    captions=self.copied(lambda: self.figure_captions(node.caption, node.credit)),
                    downloads=self.downloads(file, node.image.object_id in self.doc.image_animated),
                )
            )
        parts.append(self.figure_captions(node.caption, node.credit))
        # The stylesheet reads `--aspect` twice:
        # to divide a line between the figures of a row,
        # and to cap how tall any one figure gets.
        aspect = self.doc.image_aspect(node.image)
        shape = f"--aspect: {aspect:.3f}" if aspect is not None else None
        return markup(tag.figure(id=anchor, style=shape)[self.mark(anchor, "figure"), parts])

    def downloads(self, file: str, animated: bool) -> Piece:
        """An SVG's download links, in its lightbox: the SVG first, then the PNG,
        or for an `animated` one, its GIF and MP4.

        The SVG is the one to have and to pass on, sharp at any size,
        and is also what clicking the picture opens; the others are for whoever
        needs something an SVG will not go into. So only here, and after it,
        in the same quiet type as the count across the bar from it.
        An animated SVG has no PNG, which would show it stopped.
        """
        if not has_png(file):
            return None
        if animated:
            others = [("GIF", motion_href(file, "gif")), ("MP4", motion_href(file, "mp4"))]
        else:
            others = [("PNG", png_href(file))]
        links: list[Piece] = [tag.a(href=self.image_src(file), download=True)["SVG"]]
        for label, href in others:
            links += [" \u00b7 ", tag.a(href=self.image_src(href), download=True)[label]]
        return tag.span(class_="lightbox-download")["Download: ", links]

    def figure_captions(self, caption: list[Inline], credit: list[Inline]) -> Piece:
        return [
            tag.figcaption(class_="figure-caption")[self.inlines(caption)] if caption else None,
            tag.figcaption(class_="figure-credit")[self.inlines(credit)] if credit else None,
        ]

    def copied[T](self, emit: Callable[[], T]) -> T:
        """What `emit` writes, as a lightbox's copy of it: see `_copying`."""
        self._copying = True
        try:
            return emit()
        finally:
            self._copying = False

    def lightboxes(self) -> str:
        """Every figure's lightbox, in the order the figures read, hidden until opened.

        Written out rather than built by the script, so one opens with the stylesheet alone:
        `:target` shows the one the address's `#` names, and its links are
        its way to the next, the previous, and back to the figure.
        The script, where it runs, opens the same one as a modal `dialog`,
        above whatever the site around the publication stacks,
        and adds the keys and a history that Back closes in one step.

        After the back matter, so nothing reads as being in the last section,
        and never in the way of the page as it reads: a `dialog` is hidden until opened.
        """
        boxes = self._lightboxes
        out: list[Piece] = []
        for at, box in enumerate(boxes):
            steps = None
            if len(boxes) > 1:
                before = boxes[at - 1].address
                after = boxes[(at + 1) % len(boxes)].address
                steps = [
                    tag.a(
                        class_="lightbox-prev",
                        href=media_fragment(before),
                        aria_label="Previous picture",
                    )["\u2039"],
                    tag.a(
                        class_="lightbox-next",
                        href=media_fragment(after),
                        aria_label="Next picture",
                    )["\u203a"],
                ]
            count = f"{at + 1} / {len(boxes)}" if len(boxes) > 1 else None
            out.append(
                tag.dialog(class_="lightbox", id=box.address, aria_label=box.label)[
                    tag.div(class_="lightbox-bar")[
                        tag.span(class_="lightbox-count")[count],
                        box.downloads,
                        tag.a(
                            class_="lightbox-close",
                            href=f"#{quote(box.anchor)}",
                            aria_label="Close",
                        )["\u00d7"],
                    ],
                    tag.div(class_="lightbox-stage")[box.media, steps],
                    tag.div(class_="lightbox-caption")[box.captions],
                ]
            )
        return markup(out) if out else ""

    @override
    def embed(self, node: Embed, card: Card) -> str:
        """A card for the video or post, which becomes the platform's player when clicked.

        A card rather than the player, so reading the publication asks nothing of
        YouTube, X, or Bluesky until the reader does. The card is a link to the
        post, so without the script, or in a reader that strips it, it is still
        the way there. The player's address rides on the figure for the script.

        A video in Drive, or one copied from a `Video (Copy):` line, is served
        from here, so it has nobody to keep out and plays where it is.
        """
        audio = self.doc.served_audio(node)
        if audio is not None:
            return self.served_audio(node, audio)
        file = self.doc.media_files.get(node.url)
        served = self.doc.served_video(node)
        if served is not None:
            return self.served_video(node, served)
        anchor = self.take(f"embed-{node.platform.value}-{node.key.replace('/', '-')}")
        ref = "" if node.copy else self.source_ref(node.url)
        # In a `cited` of its own, the way a link's is, since that is what the
        # script hangs a source's box off; the card is not in it,
        # because the card's hover is a click away from playing.
        if ref is not None:
            ref = tag.span(class_="cited")[ref]
        # Outside the card, so it stays above the player that replaces the card.
        # A notice rather than a heading: the `#` that links to the embed goes
        # on its name, so the warning is not what the embed reads as called.
        warning = (
            tag.p(class_="embed-warning", role="note")[self.inlines(node.warning)]
            if node.warning
            else None
        )
        what = "post" if node.platform in (Platform.X, Platform.BLUESKY) else "video"
        # The citation follows the name, where there is one, as it follows a link.
        title = (
            tag.figcaption(class_="embed-title")[self.mark(anchor, what), node.title, ref]
            if node.title
            else None
        )
        mark = None if title is not None else self.mark(anchor, what)
        if title is not None:
            ref = None
        # Under the name, as an image's credit is under its caption.
        credit = (
            tag.figcaption(class_="figure-credit")[self.inlines(node.credit)]
            if node.credit
            else None
        )
        where = PLATFORM_NAMES[node.platform]
        hero = self.doc.hero is node
        picture = None
        if file is not None and Path(file).suffix not in VIDEO_TYPES.values():
            picture = htpy.img(
                src=self.media_src(file, IMAGE_DIR),
                alt="",
                loading=None if hero else "lazy",
                fetchpriority="high" if hero else None,
            )
        if node.platform is Platform.YOUTUBE:
            card_contents = self.youtube_details(node, card, picture)
        else:
            card_contents = [
                picture,
                # A post's own line breaks as `br`, since the formatter that lays
                # out the page is free to break the text anywhere else.
                tag.span(class_="embed-text")[joined(htpy.br, card.text.split("\n"))],
                tag.span(class_="embed-meta")[
                    tag.span(class_="embed-author")[card.author],
                    tag.span(class_="embed-play")[f"View on {where}"],
                ],
            ]
        card_link = (
            tag.a(class_="embed-card", href=node.url)[card_contents]
            if not node.copy
            else tag.div(class_="embed-card")[card_contents]
        )
        return markup(
            tag.figure(
                id=anchor,
                class_=f"embed embed-{node.platform.value}"
                + (" embed-vertical" if node.vertical else ""),
                data_player=player_url(node, card) if not node.copy else None,
                data_title=f"{card.author} on {where}",
            )[
                mark,
                warning,
                card_link,
                title,
                credit,
                ref,
            ]
        )

    def youtube_details(self, node: Embed, card: Card, picture: Piece) -> list[Piece]:
        """What YouTube's player draws on a video before it plays, on ours:
        the channel's picture and name and the video's title over the top, and the play button.

        And how long the part that plays is, since the title is the whole video's.
        """
        avatar = None
        if card.avatar and card.avatar not in self.doc.missing_avatars:
            avatar = htpy.img(
                class_="embed-avatar",
                src=self.media_src(avatar_name(card.avatar), IMAGE_DIR),
                alt="",
            )
        length = "" if node.end is None else clock_text(node.end - node.start)
        says = f"Play on YouTube ({length})" if length else "Play on YouTube"
        return [
            picture,
            tag.span(class_="embed-top")[
                avatar,
                tag.span(class_="embed-names")[
                    tag.span(class_="embed-text")[card.text],
                    tag.span(class_="embed-author")[card.author],
                ],
            ],
            tag.span(class_="embed-play", role="img", aria_label=says)[Markup(YOUTUBE_BUTTON)],
            tag.span(class_="embed-length", aria_hidden="true")[length] if length else None,
        ]

    def served_audio(self, node: Embed, file: str) -> str:
        """Label each player so adjacent recordings can be compared by ear."""
        anchor = self.take(Path(file).stem)
        src = self.media_src(file, VIDEO_DIR)
        title = node.title or Path(file).stem
        return markup(
            tag.figure(id=anchor)[
                tag.figcaption(class_="figure-caption")[self.mark(anchor, "audio"), title],
                tag.p(class_="embed-warning", role="note")[self.inlines(node.warning)]
                if node.warning
                else None,
                tag.audio(src=src, aria_label=title, controls=True, preload="none")[
                    tag.a(href=src)[title]
                ],
                tag.p(class_="figure-credit")[self.inlines(node.credit)] if node.credit else None,
            ]
        )

    def served_video(self, node: Embed, file: str) -> str:
        """A video the site serves, a copy or one from Drive, as a figure like an image's.

        Not a stand-in for a post elsewhere, so none of an embed's card or
        styling: its anchor is its file's name, its `#` is on the figure,
        and its name is a caption, as an image's are.
        """
        anchor = self.take(Path(file).stem)
        address = self.take_media(file)

        def parts() -> tuple[Piece, Piece, Piece, Piece]:
            # A copy is ETA's to show, so nothing points back at the post it came from.
            ref = None if node.copy else self.source_ref(node.url)
            cited = tag.span(class_="cited")[ref] if bool(ref) else None
            caption = (
                tag.figcaption(class_="figure-caption")[node.title, cited] if node.title else None
            )
            credit = (
                tag.figcaption(class_="figure-credit")[self.inlines(node.credit)]
                if node.credit
                else None
            )
            warning = (
                tag.p(class_="embed-warning", role="note")[self.inlines(node.warning)]
                if node.warning
                else None
            )
            return warning, caption, credit, cited if caption is None else None

        def video(preload: str) -> Tag:
            # A video has no `alt`; its name is what it is labeled by, and what
            # resting the pointer on it shows, as a picture's caption is.
            return tag.video(
                src=self.media_src(file, VIDEO_DIR),
                title=node.title or None,
                aria_label=node.title or None,
                controls=True,
                preload=preload,
                # The first frame, as the PDF shows it, rather than whichever the browser picks.
                poster=self.warning_poster(node.warning_kind)
                if node.warning
                else self.media_src(video_frame_name(file), IMAGE_DIR),
            )[
                self.captions_track(node),
                tag.a(href=node.url)["Watch the video"] if not node.copy else None,
            ]

        warning, caption, credit, cited = parts()
        copy_warning, copy_caption, copy_credit, copy_cited = self.copied(parts)
        self._lightboxes.append(
            Lightbox(
                address=address,
                anchor=anchor,
                # Its warning still before it, which is what the warning is for.
                # Nothing fetched until it is played: the page's own copy has already asked.
                media=tag.div(class_="lightbox-media")[copy_warning, video("none")],
                label="Video",
                captions=[copy_caption, copy_credit, copy_cited],
            )
        )
        # A click on a video is the player's, so a video opens by a link of its own.
        opener = tag.a(
            class_="lightbox-open", href=media_fragment(address), aria_label="Open larger"
        )["\u2922"]
        return markup(
            tag.figure(id=anchor)[
                self.mark(anchor, "video"),
                warning,
                opener,
                video("metadata"),
                caption,
                credit,
                cited,
            ]
        )

    def warning_poster(self, kind: str) -> str:
        """What a video with a `Warning:` shows until it is played, rather than its first frame:
        ETA's logo beside "WARNING: Graphic Content", as the site's own videos open with.

        From the site's assets, beside the stylesheet; a fragment that carries
        its stylesheet inline links the site's copy, since Squarespace has none.
        The stylesheet fills the rest of a video of another shape with its background.
        """
        base = self.page_assets or self.asset_base or f"{self.site_url}/{ASSET_DIR}"
        return f"{base}/{warning_poster_name(kind)}"

    def captions_track(self, node: Embed) -> Element | None:
        """The captions a copied video came with, labelled as recognized where nobody wrote them."""
        captions = self.doc.media_captions.get(node.url)
        if captions is None:
            return None
        label = "English (automatic)" if captions.automatic else "English"
        return tag.track(
            kind="captions",
            src=self.media_src(captions.file, VIDEO_DIR),
            srclang=CAPTIONS_LANGUAGE,
            label=label,
        )

    def media_src(self, file: str, directory: str) -> str:
        """Where an embed's file is served from, beside the images wherever they are."""
        file = quote(file)
        if not self.image_base:
            return f"{directory}/{file}"
        base = self.image_base.removesuffix(IMAGE_DIR).rstrip("/")
        return f"{base}/{directory}/{file}" if base else f"{directory}/{file}"

    @override
    def table(self, node: Table) -> str:
        text = " ".join(
            plain_text(block.content)
            for row in node.rows
            for cell in row
            for block in cell
            if isinstance(block, Paragraph)
        )
        # The anchor first, because the paragraphs in the cells are numbered
        # within the table rather than the section it sits in.
        anchor = self.anchor("table", text) if text else ""
        rows = self.within(anchor, lambda: markup(self.rows(node)))
        caption = tag.caption[self.inlines(node.title)] if node.title else None
        table = tag.table[caption, rows]
        if not anchor:
            return markup(tag.div(class_="table-scroll")[table])
        return markup(tag.div(class_="table-scroll", id=anchor)[self.mark(anchor, "table"), table])

    def rows(self, node: Table) -> list[Tag]:
        """A table's rows, its header's apart from the rest where it is known to have one."""
        rows = [
            tag.tr[
                [
                    tag.td(
                        colspan=str(span.columns) if span.columns > 1 else None,
                        rowspan=str(span.rows) if span.rows > 1 else None,
                    )[self.blocks(cell)]
                    for cell, span in row
                ]
            ]
            for row in node.laid_out()
        ]
        if not node.header_rows:
            return rows
        return [tag.thead[rows[: node.header_rows]], tag.tbody[rows[node.header_rows :]]]

    @override
    def chart_data(self, node: Table) -> str:
        """The table a chart is drawn from, closed.

        Closed, since the chart is what is read,
        and the numbers are there for whoever wants them.
        """
        # Markup already, as everything an emitter writes is: placed as it is, not escaped again.
        table = Markup(self.table(node))
        return markup(tag.details(class_="chart-data")[tag.summary["Data Table"], table])

    # ---- inline -----------------------------------------------------

    @override
    def text(self, node: Text, *more: Text) -> str:
        out: Piece = words(node, *more)
        if node.sup:
            out = tag.sup[out]
        elif node.sub:
            out = tag.sub_[out]
        if node.bold:
            out = tag.strong[out]
        if node.italic:
            out = tag.em[out]
        if node.underline:
            out = tag.u[out]
        if node.strike:
            out = tag.s[out]
        if bool(node.color):
            out = tag.span(style=f"color: {node.color}")[out]
        if bool(node.href):
            link = self.link(node.href)[out]
            ref = self.source_ref(node.href)
            # Held together in one element rather than set side by side: a
            # citation and the link it is of do not wrap apart.
            # (`biome` 2.3.14 also failed with an internal error laying out a
            # `sup` welded to the end of a link long enough to need breaking;
            # 2.5.15 does not.)
            out = tag.span(class_="cited")[link, ref] if ref is not None else link
        return markup(out)

    @override
    def line_break(self, node: LineBreak) -> str:
        return markup(htpy.br)

    @override
    def footnote_ref(self, node: FootnoteRef) -> str:
        # A footnote can itself carry a reference to another one.
        # Inside a box there is nothing to hover, and a note that reaches
        # itself would build a box out of a box without end.
        # A lightbox's copy of a caption has the caption's box a click away.
        if self._in_tip or self._copying:
            return markup(
                tag.sup(class_="footnote-ref")[self.link(f"#fn{node.number}")[node.number]]
            )
        # Matched by the Docs id rather than by the number,
        # which is the identity the parser guarantees on both sides.
        note = next(
            (f for f in self.doc.footnotes if f.footnote_id == node.footnote_id),
            None,
        )
        # A footnote that is a table or a figure has no sentence to show,
        # and an empty box hovering over the text is worse than none.
        tip = self.tip(note.content) if note and self.tip_text(note.content) else ""
        preview = tag.span(class_="footnote-tip", aria_hidden="true")[tip] if tip else None
        use = self._footnote_uses.get(node.number, 0) + 1
        self._footnote_uses[node.number] = use
        suffix = "" if use == 1 else f"-{use}"
        return markup(
            tag.sup(id=f"fnref{node.number}{suffix}", class_="footnote-ref")[
                tag.a(href=f"#fn{node.number}")[node.number], preview
            ]
        )

    @override
    def image(self, node: Image, title: str | None = None) -> str:
        """A picture in the prose, linked to the file as the document holds it,
        for whoever wants to zoom in; a figure's opens its lightbox instead."""
        href = self.doc.image_href(node)
        picture = self.picture(node, title)
        # A bare `img`, as an SVG is, is the picture itself.
        if node.object_id not in self.doc.image_shapes or not has_web_copies(href):
            return picture
        return markup(tag.a(class_="full-size", href=self.image_src(href))[picture])

    def image_src(self, href: str) -> str:
        """Where the file as the document holds it is served.

        Percent-encoded, as a URL writes a name: `href` is the file's own name,
        which can hold a comma or a `#`, and a `srcset` reads a comma as a separator.
        """
        href = quote(href)
        return f"{self.image_base}/{href}" if self.image_base else href

    def picture(self, node: Image, title: str | None = None, *, lightbox: bool = False) -> str:
        """The picture, at the size of the file that was written.

        `width` and `height` are the file's own pixels, not how wide it is
        shown: the stylesheet still lays it out at `width: 100%`, and what the
        two attributes give the browser is the shape, so it can leave the right
        gap before the file arrives.

        Without them an image is zero pixels tall until it loads, and with 29
        of them loading lazily the publication is 1,280 pixels shorter than it will
        be. A reader who opens `#src50` lands where that anchor was before the
        pictures pushed it down.

        An SVG has no pixel size to read, so it is the one this cannot say
        anything about.

        Every picture loads lazily but the hero, which is the first thing on
        the screen: a lazy image is not asked for until the page is laid out
        and it is found to be in view, which for the one picture certain to be
        in view is only a delay. It is asked for first instead.

        A raster is shown through `picture`, from the AVIF and WebP copies at
        `WEB_WIDTHS` that `images.write_web_copies` writes.
        `sizes` is how wide the stylesheet lets the figure get, so a phone is
        sent the narrow copy; in a row of several it overstates, which costs a
        wider copy than needed and never a blurry one.

        In a lightbox, the largest copy alone, lazy even for the hero, and
        without the caption as its `title`, which the lightbox shows under it:
        a hidden lightbox's picture is not asked for until it is opened,
        and a window is about as wide as the largest copy anyway, which a
        `srcset` repeated for every figure would cost the fragment 1 KB a figure to say.
        """
        if lightbox:
            title = None
        href = self.doc.image_href(node)
        src = self.image_src(href)
        shape = self.doc.image_shapes.get(node.object_id)
        width, height = shape if shape else (None, None)
        hero = not lightbox and isinstance(self.doc.hero, Figure) and self.doc.hero.image is node
        if width is None or height is None or not has_web_copies(href):
            return markup(
                htpy.img(
                    src=src,
                    alt=node.alt,
                    title=title,
                    loading=None if hero else "lazy",
                    fetchpriority="high" if hero else None,
                    width=width,
                    height=height,
                )
            )
        widths = web_widths(width)

        def copy(w: int, extension: str) -> str:
            return self.image_src(web_href(href, w, extension))

        shown = min(46.0, width / height * 34)
        sizes = f"min(100vw, {shown:.1f}rem)"
        sources = [
            htpy.source(
                type=f"image/{extension}",
                srcset=", ".join(f"{copy(w, extension)} {w}w" for w in widths),
                sizes=sizes,
            )
            for extension in WEB_FORMATS
        ]
        largest = widths[-1]
        img = htpy.img(
            src=copy(largest, WEB_FORMATS[-1]),
            alt=node.alt,
            title=title,
            loading=None if hero else "lazy",
            fetchpriority="high" if hero else None,
            width=largest,
            height=round(height * largest / width),
        )
        return markup(img if lightbox else htpy.picture[[*sources, img]])


# Enough to read the publication as it will look, and nothing more.
# A page pasted into Squarespace inherits that site's typography,
# so matching it here would be a guess that goes stale.
PAGE_CSS = read("page.css")


def publication_page(
    doc: Document,
    image_base: str = IMAGE_DIR,
    asset_base: str = ASSET_DIR,
    pdf_href: str = "",
    card_base: str = "",
    page_url: str = "",
    source_brackets: bool = False,
    banner: Banner | None = None,
    *,
    site_url: str,
) -> str:
    """The whole publication as a page,
    which is what a build writes as `report.html`, and what the site serves at its directory.

    `banner` is which kind of publication it is, above everything else on it.

    Not the fragment with a wrapper bolted on:
    `report.partial.html` is a `div` to paste into a Squarespace code block,
    which inherits the site's typography and has nowhere to put a warning.

    `card_base` is where the site serves the images, as a URL:
    a link preview fetches the card from wherever the link was posted,
    so `og:image` has to be absolute, and a relative one shows no picture at all.
    `page_url` is this page's own address, as `og:url`: the site's copy, not `etany.org`,
    so that a preview of a draft stays a preview of the draft.
    """
    body = HtmlEmitter(
        image_base=image_base,
        inline_css=False,
        inline_js=False,
        inline_phase=False,
        pdf_href=pdf_href,
        source_brackets=source_brackets,
        page_assets=asset_base,
        site_url=site_url,
    ).emit(doc)
    # The share card is what a link to the publication unfurls as, and the only place it appears:
    # a picture of the title, which a reader who has arrived does not need.
    card: list[Piece] = []
    # What Squarespace previews in a search result, as its page settings show it.
    description = doc.meta.get("SEO Description", "")
    if doc.card is not None:
        href = quote(doc.image_href(doc.card))
        base = card_base or image_base
        src = f"{base}/{href}" if base else href
        card.append(htpy.meta(property="og:image", content=src))
        # So a preview can lay the card out before it has fetched it,
        # which is what a first share of a link gets otherwise: no picture.
        size = doc.image_shapes.get(doc.card.object_id)
        if size is not None:
            card.append(htpy.meta(property="og:image:width", content=str(size[0])))
            card.append(htpy.meta(property="og:image:height", content=str(size[1])))
        if doc.card.alt:
            card.append(htpy.meta(property="og:image:alt", content=doc.card.alt))
        # The card across the whole preview rather than as a small square beside it,
        # which is what X shows without this.
        card.append(htpy.meta(name="twitter:card", content="summary_large_image"))
    head: list[Piece] = [
        htpy.meta(charset="utf-8"),
        htpy.meta(name="viewport", content="width=device-width, initial-scale=1"),
        # Until the publications are published, nothing here should be findable.
        # `robots.txt` only asks a crawler not to fetch a page,
        # which leaves one already indexed where it is;
        # `noindex` is what takes it back out,
        # and it is the only one of the two that a project page can carry at all,
        # since `robots.txt` is read from the root of the host
        # and these pages are served from a path under it.
        # Remove this, and `site/unpublished/robots.txt`, when the publications go out.
        htpy.meta(name="robots", content="noindex, nofollow"),
        # As etany.org titles its own pages, the site's name after the page's,
        # so a tab of the preview reads as the page it previews.
        tag.title[f"{doc.title} \N{EM DASH} {SITE_NAME}"],
        # Without one a browser shows whatever it last cached for the host, or nothing.
        htpy.link(rel="icon", type="image/svg+xml", href=f"{asset_base}/logo.svg"),
        htpy.meta(name="description", content=description),
        # What a link to the publication unfurls as, beside the card's picture.
        htpy.meta(property="og:type", content="article"),
        htpy.meta(property="og:site_name", content=SITE_NAME),
        *([htpy.meta(property="og:url", content=page_url)] if page_url else []),
        htpy.meta(property="og:title", content=doc.title),
        htpy.meta(property="og:description", content=description),
        *card,
        # Linked rather than inlined: every publication page carries the same
        # stylesheets and the same script, and `asset_base` is where the
        # build put the one copy, relative to this page.
        *(
            htpy.link(rel="stylesheet", href=f"{asset_base}/{name}")
            for name in ("page.css", "publication.css")
        ),
        htpy.script(src=f"{asset_base}/publication.js", defer=True),
        # The phase is in the banner when there is one, and a strip of its own when not.
        *(
            [Markup(banner_markup(banner, doc.phase))]
            if banner is not None
            else [Markup(phase_markup(doc.phase))]
            if doc.phase
            else []
        ),
        Markup(site_header_markup(asset_base)),
    ]
    # `<!doctype html>` is not an element and no builder emits one.
    return markup([Markup("<!doctype html>"), "\n", lines(head), "\n", Markup(body), "\n"])
