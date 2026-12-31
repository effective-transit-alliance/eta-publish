"""Deterministic names for things that become published URLs.

Heading anchors and image filenames both end up in URLs
that outlive any one regeneration.
If either moves because something unrelated changed elsewhere,
links from outside rot and the committed Markdown fills with diff noise.

So both derive from the content they name, never from position.
"""

import hashlib
import os
import re
import tempfile
import unicodedata
from collections import defaultdict
from collections.abc import Collection, Iterable
from enum import StrEnum
from pathlib import Path, PurePosixPath
from shutil import copy2
from urllib.parse import quote, unquote, urlsplit

from pymdownx.slugs import slugify as _slugify

UNPUBLISHED_DIR = "unpublished"
"""The directory under the output directory that a build writes every publication into.

Every publication, drafts included, with its index:
the previews, which is not the same thing as what is out.
`publications.toml`'s `[site] unpublished` serves this directory,
so every path below is relative to it.
"""


class Kind(StrEnum):
    """Which of ETA's two kinds of publication a document is.

    A report is the longer piece, researched;
    a statement is the shorter one, usually answering something, and out much quicker.
    The value is what its outputs are named, `report.html` or `statement.html` and the rest,
    and what its entries in `publications.toml` are called, `[[report]]` or `[[statement]]`.
    """

    REPORT = "report"
    STATEMENT = "statement"


PARTIAL = "partial"
"""What names the fragment of a page rather than a page, as `report.partial.html`:
the `div` pasted into a Squarespace code block, with no `<head>` of its own,
beside `report.html`, `report.md`, and `report.pdf`, which are each the whole publication."""


def partial_name(stem: str, part: int | None = None) -> str:
    """The fragment written for the outputs named `stem`, or one of its `--split` pieces.

    `report.partial.html`, `report.part01.partial.html`, and `report.published.partial.html`:
    what the content is first, the publication's copy and which piece of it,
    then what form it is in, so `.min` comes last, as `report.partial.min.html`.
    """
    piece = "" if part is None else f".part{part:02d}"
    return f"{stem}{piece}.{PARTIAL}.html"


SQUARESPACE = "squarespace"
"""What names the page that shows a publication as etany.org does, as `report.squarespace.html`:
the fragment in the page Squarespace serves it in, beside `report.html`, which is a page of our own.
In the place `partial` takes in a fragment's name, since it says what form the publication is in,
and so before `.min`, as every name has it last."""


def squarespace_name(stem: str) -> str:
    """The Squarespace page written for the outputs named `stem`: `report.squarespace.html`."""
    return f"{stem}.{SQUARESPACE}.html"


PUBLIC_COMMENTS = "public-comments"
"""The directory of the public comments ETA gives, which are statements.

Not in `/statements/`, which is a blog on Squarespace, and nothing but its posts can be under it:
these are pages, as the reports are."""

BOARD_COMMENTS = f"{PUBLIC_COMMENTS}/mta-board"
"""The directory of the public comments at each MTA Board meeting."""

KIND_DIRS = {
    "reports": Kind.REPORT,
    "statements": Kind.STATEMENT,
    PUBLIC_COMMENTS: Kind.STATEMENT,
}
"""The first directory of a `URL:` path, and the kind of publication it says a document is."""

BRIEFS = "briefs"
"""A first directory that is not a kind of its own: what is there is a report.

Noise Pollution went out at `/briefs/too-damn-loud`, and a brief is a short report,
which is not a difference in what is built.
Accepted, with a warning, so its published path still works;
not in `KIND_DIRS`, so nothing new goes there without the warning saying so."""


def path_kind(path: str) -> Kind | None:
    """The kind of publication at the site path `path`, from its first directory,
    if that says one."""
    parts = PurePosixPath(path.strip("/")).parts
    if not parts:
        return None
    return Kind.REPORT if parts[0] == BRIEFS else KIND_DIRS.get(parts[0])


PUBLISHED_DIR = "published"
"""The directory beside `UNPUBLISHED_DIR` holding only what the live pages link.

At the same paths as in `UNPUBLISHED_DIR`, so either one serves the URLs a `[site]` host names.
"""

ASSET_DIR = "assets"
"""The directory the shared stylesheets and script go in, at the site root.

Every publication page links one copy rather than carrying its own.
"""

LIVE_SITE = "https://www.etany.org"
"""Where ETA's own site serves the live publications, each at its document's `URL:`.

What the published PDF links a video to: the figure on the live page,
which shows its warning and captions, rather than the bare file, which shows neither.
"""

REPOSITORY = "https://github.com/effective-transit-alliance/eta-publish"
"""This project's code, as `pyproject.toml`'s `Repository` names it,
which a preview page's banner credits with an `automated` publication's live page."""

ABOUT_US = f"{LIVE_SITE}/about-us"
"""ETA's staff page, where a contributor on staff is credited with a bio."""


def about_us_url(name: str, staff: Collection[str]) -> str | None:
    """Where `ABOUT_US` introduces `name`, or `None` if `staff`, the names it lists, lacks it.

    Matched by the name exactly as the byline shows it, the way the page heads its entry.

    The page gives no entry an `id`, so this links a text fragment:
    the browser scrolls to the first place the name appears,
    and each name first appears as its own heading.
    The fragment's text is percent-encoded, as the text-fragment syntax requires,
    and `-` too, which `quote` leaves alone and the syntax reads as a delimiter;
    `quote` with nothing safe already encodes `&` and `,`, the other two.
    """
    if name not in staff:
        return None
    return f"{ABOUT_US}#:~:text={quote(name, safe='').replace('-', '%2D')}"


IMAGE_DIR = "images"
"""The directory a build writes images into, relative to the publication.

Serving them from somewhere else is an emitter's `image_base`,
which is a decision about hosting rather than about a build.
"""

VIDEO_DIR = "videos"
"""The directory a build writes the videos it serves itself into, beside `IMAGE_DIR`.

Separate because a video is a different order of size,
and a glance at the directory should say where the space went.
"""

PRINT_DIR = "print"
"""The directory the PDF's copies of the images go in, beside `IMAGE_DIR`.

Two copies rather than one because they answer different questions.
`images/` is the picture as the document holds it, which is what the page
serves and what the PDF links out to. `print/` is that picture re-encoded to
fit in a PDF a host will accept, which costs resolution and costs detail,
and is not a thing to serve as the image.

Kept rather than built in a temporary directory,
so the `report.typ` published beside the PDF compiles as it stands:
it names these files, and serving source that cannot compile
is the thing the workflow keeps `template.typ` around to avoid.
"""


def print_href(href: str) -> str:
    """What `href` is called in `PRINT_DIR`.

    A raster becomes a JPEG and says so, because Typst reads the format off
    the extension: a JPEG called `.png` is a compile error, not a picture.

    A vector is copied under its own name. There is nothing to re-encode,
    it is already the smallest it can be, and rasterizing a diagram to save
    bytes would cost the one format that stays sharp at any size.

    Safe against collision because the extension is not part of what makes a
    name unique: `image_filenames` allocates over names with the extension
    stripped, and the real one is appended once the download settles it,
    so two images cannot differ only in extension.
    """
    stem, _, extension = href.rpartition(".")
    return href if extension.lower() == "svg" else f"{stem}.jpg"


WEB_DIR = "web"
"""Where under `IMAGE_DIR` the copies a page shows are written.

`images/` keeps each picture as the document holds it, which is what a reader
who taps one opens. A photo pasted as a PNG is 5 MB there, and a figure,
which nothing shows wider than its aspect ratio times 34rem, is at most
about 1,500 pixels for the usual landscape photo at twice the density of a
desktop screen, so what a page shows is a copy at no more than `WEB_WIDTHS`,
as AVIF and WebP: on these publications a tenth of the bytes, or less.
"""

WEB_WIDTHS = (800, 1600)
"""The widths a picture is offered at, for a phone and for everything else.

1600 covers the widest the column is shown at twice the density, so a copy
any wider would be pixels nobody is shown. Zooming in is what the original,
a tap away, is for.
"""

WEB_FORMATS = ("avif", "webp")
"""The formats the copies are written in, best first.

AVIF is the smaller; WebP is the fallback for the browsers that do not read it,
and the `src` for anything that does not read a `picture` at all.
"""


def web_widths(width: int) -> list[int]:
    """The widths a picture `width` pixels wide is offered at, never wider than it is."""
    return [w for w in WEB_WIDTHS if w < width] + [min(width, WEB_WIDTHS[-1])]


def web_href(href: str, width: int, extension: str) -> str:
    """What the copy of `href` at `width` in `extension` is called, under `IMAGE_DIR`.

    From the name and the width only, and both are in the committed
    `images.json`, so a build without the images writes the same page.
    """
    stem = href.rpartition(".")[0]
    return f"{WEB_DIR}/{stem}-{width}w.{extension}"


PNG_SIDE = 2048
"""How many pixels along its longer side an SVG's PNG is drawn.

Large enough for a slide or a printed page, since a PNG cannot be scaled up
the way the SVG it stands in for can, and small enough to send to someone.
"""


def png_href(href: str) -> str:
    """What the PNG of the SVG `href` is called, under `IMAGE_DIR`.

    For whoever cannot use an SVG: the SVG is what a figure shows and links,
    and the PNG is offered only beside it, in the lightbox.
    Named as the SVG is, so it saves under the same name.
    """
    stem = href.rpartition(".")[0]
    return f"{WEB_DIR}/{stem}.png"


def motion_href(href: str, extension: str) -> str:
    """What the GIF or the MP4 of the animated SVG `href` is called, under `IMAGE_DIR`.

    Offered beside the SVG in the lightbox, as the PNG of a still one is,
    and named as the SVG is for the same reason.
    """
    stem = href.rpartition(".")[0]
    return f"{WEB_DIR}/{stem}.{extension}"


def has_png(href: str) -> bool:
    """Whether `href` is an SVG, which is offered as a PNG too."""
    return href.rpartition(".")[2].lower() == "svg"


def has_web_copies(href: str) -> bool:
    """Whether `href` is shown through copies: a raster, and not a GIF, which may move."""
    return href.rpartition(".")[2].lower() in ("jpg", "jpeg", "png", "webp")


# GitHub's rule for a heading anchor, from `pymdown-extensions` rather than
# rewritten here: a second copy agrees until a heading has an accent in it,
# and then whichever copy is wrong is wrong in published URLs.
#
# `github-slugger`, the dedicated PyPI port, cannot be imported on a current Python:
# it carries the JavaScript regex as lone surrogates, a `UnicodeEncodeError` on import.
_github_slug = _slugify(case="lower")


def slugify(text: str) -> str:
    """`text` as a heading anchor, by the rule Markdown uses for one.

    The same publication goes out as HTML and as Markdown,
    and a link to a section must mean the same in both,
    so the rule is not ours to choose:
    lowercase, punctuation dropped, `-` and `_` kept, one hyphen per space,
    non-ASCII letters left alone. That is what GitHub renders an anchor as.

    Not the rule a filename gets:
    a heading is a sentence, and a filename is a name somebody chose,
    which `_ascii_name` keeps.
    """
    slug = _github_slug(text, "-")
    # `pymdown-extensions` states no types, so its answer is checked here.
    if not isinstance(slug, str):
        raise TypeError(f"the slug of {text!r} is {type(slug).__name__}, not a string")
    return slug or "section"


# A run of percent-escapes, as RFC 3986 spells one.
# A regex because it is that grammar exactly, and a run is decoded whole,
# since one character of UTF-8 takes several escapes.
_ESCAPES = re.compile(r"((?:%[0-9A-Fa-f]{2})+)")
# A source line's extension names the format rather than the picture,
# and the one that publishes is whatever the download fetches,
# so it is dropped and the real one appended.
_ASSET_EXTENSIONS = frozenset(
    {"jpg", "jpeg", "png", "gif", "webp", "svg", "pdf", "tif", "tiff", "heic"}
)


def _kept(character: str) -> bool:
    """Whether a character a name wrote percent-encoded keeps its real form.

    Its author encoded it to write it into a URL, so it is part of the name:
    `%2C` is a comma, and the file has one.
    Not one a file name cannot hold, on Windows included, where a clone of the site goes too,
    nor whitespace, since the file name is also the figure's HTML id, which holds none,
    nor a control character such as NUL.
    Only ASCII, which is all the rest of a name keeps:
    anything else is folded as an unencoded character is.
    """
    return character.isascii() and character.isprintable() and character not in ' /\\:*?"<>|'


def _ascii_name(name: str, *, encoded: bool = False) -> str:
    """A filename as close to `name` as a URL can carry it.

    Every character that cannot appear becomes one underscore, and nothing else moves:
    runs are not collapsed, case is not folded, and a dot stays where it was.
    `SAS West - Tunnel Profile - pg 18.screenshot`
    publishes under a name its author would recognize,
    which is the whole reason for reading the source line.

    An `encoded` name is still percent-encoded, as one copied out of a URL is,
    and a character it encoded is decoded and kept where `_kept` says it can be.
    A URL to the file encodes it again.
    """
    # Each character, and whether it is kept as it is.
    characters: list[tuple[str, bool]] = []
    pieces = _ESCAPES.split(name) if encoded else [name]
    # `split` alternates: what was written as it is, then a run of escapes.
    for i, piece in enumerate(pieces):
        escaped = i % 2 == 1
        for character in unquote(piece) if escaped else piece:
            if escaped and _kept(character):
                characters.append((character, True))
                continue
            for folded in unicodedata.normalize("NFKD", character):
                if folded.isascii():
                    characters.append((folded, False))
    while characters and characters[0][0].isspace():
        characters.pop(0)
    while characters and characters[-1][0].isspace():
        characters.pop()
    text = "".join(c for c, _ in characters)
    stem, dot, extension = text.rpartition(".")
    if dot and extension.lower() in _ASSET_EXTENSIONS:
        characters = characters[: len(stem)]
    # What a filename may keep: a dot is as much a part of a name as a letter,
    # and `-` and `_` are what people join names with.
    return "".join(c if kept or c.isalnum() or c in "_.-" else "_" for c, kept in characters)


class AnchorAllocator:
    """Assigns heading anchors that depend only on the heading's own text.

    Two-pass on purpose.
    Handing the bare slug to whichever heading claims it first and suffixing the rest
    is still positional:
    if two headings slugify alike and their order changes between drafts,
    both anchors move.
    So the constructor takes every heading text up front,
    works out which base slugs more than one distinct heading would claim,
    and suffixes *all* claimants of those.

    `overrides` maps heading text to an explicit anchor,
    for headings whose published URL already exists and must not change.

    `reserved` holds ids the emitters generate themselves, such as `footnotes`,
    which a heading titled "Footnotes" would otherwise collide with.
    """

    def __init__(
        self,
        heading_texts: Iterable[str] = (),
        overrides: dict[str, str] | None = None,
        reserved: Iterable[str] = (),
    ) -> None:
        self.overrides = overrides or {}
        self.reserved = frozenset(reserved)
        claimants: dict[str, set[str]] = defaultdict(set)
        for text in heading_texts:
            if text not in self.overrides:
                claimants[slugify(text)].add(text)
        self._ambiguous = {base for base, texts in claimants.items() if len(texts) > 1}

    def allocate(self, text: str) -> str:
        if text in self.overrides:
            return self.overrides[text]
        base = slugify(text)
        if base in self._ambiguous or base in self.reserved:
            return f"{base}-{_short_hash(text)}"
        return base


def content_anchor(prefix: str, text: str) -> str:
    """An id for a block that has no name of its own, from what it says.

    Hashing what the block says rather than counting where it sits
    is the difference between two failures.
    Numbering means inserting a paragraph
    silently repoints every link after it in that section at the wrong text.
    Hashing means editing a paragraph breaks links to that paragraph,
    loudly, and to nothing else.
    """
    return f"{prefix}-{_short_hash(text)}"


UNNAMED_PREFIX = "img-"
"""What an image is called when the document did not say what it is.

A name of its own comes from a `Source:` line; without one there is nothing
to use but a hash of the object id, and the prefix is what says so.

Not a test for one: a `Source:` line may itself name `img-something.jpg`,
which is a named image whose name happens to start this way.
`names_nothing` is the question worth asking.
"""


def names_nothing(name: str) -> bool:
    """Whether `name` leaves nothing to name a file with.

    The empty string, and anything that survives `_ascii_name` as only
    separators. `Image Source` and `SVG: TODO` are `Source:` lines
    that name no file, and an image under one is as unnamed as an image under none.
    """
    return not _ascii_name(name, encoded=True).strip("_.-")


def url_filename(url: str) -> str:
    """The file a URL names, or nothing if its path ends in no image file.

    The last segment of the path, and then its last encoded segment again,
    because an image CDN often carries the original's whole URL as that segment:
    Substack's `fetch/.../https%3A%2F%2F...%2Ff4648f0c_650x862.png`.
    Only a segment ending in an image extension is a name:
    `photo_download.gne` is the page Flickr serves a download from,
    and a path of hashes with no extension names nothing anyone wrote.

    Still percent-encoded, as a typed `Source:` name is,
    so `image_filename` keeps what the URL encoded: `%2C` is a comma in the file's name.
    """
    segments = [s for s in urlsplit(url).path.split("/") if s]
    if not segments:
        return ""
    name = segments[-1].replace("%2f", "%2F").rsplit("%2F", 1)[-1]
    _, dot, extension = unquote(name).rpartition(".")
    return name if dot and extension.lower() in _ASSET_EXTENSIONS else ""


def media_stem(name: str) -> str:
    """A file stem for a video named `name`, or nothing if it names nothing."""
    return "" if names_nothing(name) else _ascii_name(name)


def image_filename(object_id: str, extension: str = "", crop_key: str = "", name: str = "") -> str:
    """Name an image after the file the document says it came from.

    A `Source:` line is the document saying which file this is,
    which makes it usable as a name where a caption is not.
    Editing a source line does move a published URL,
    which is the cost of readable names.

    An image with no source line is named for its Docs object id, hashed,
    which is stable across edits, so inserting an image cannot rename its neighbours.

    A named image that is cropped carries the hash too:
    recropping produces a different published image,
    and it would otherwise keep the old name and the old cached file.
    That is also what tells two crops of one source file apart.

    `name` is as the document has it, percent-encoded if it was copied out of a URL:
    see `_ascii_name` for what its encoded characters become.

    The extension is filled in once the download settles the real content type.
    """
    base = _ascii_name(name, encoded=True)
    if names_nothing(name):
        return f"{UNNAMED_PREFIX}{_short_hash(object_id + crop_key)}{extension}"
    if crop_key:
        base = f"{base}-{_short_hash(object_id + crop_key)}"
    return f"{base}{extension}"


def image_filenames(claims: Iterable[tuple[str, str, str, str]]) -> dict[str, str]:
    """A filename for each image, given every claim in the document.

    A claim is an object id, a crop key, the name the document gave the image,
    empty for the images it named nothing,
    and the hash of its pixels, empty where they are not known.
    Allocated knowing all of them for the reason `AnchorAllocator` is:
    two images whose source lines name the same file
    would otherwise be told apart by which came first,
    and reordering the publication would move a published URL.

    Claims for one name, one crop, and one pixels hash are one picture placed more than once,
    which is one file under one name.
    A claim with no name or no pixels hash is never taken for another's.
    When different pictures claim one name,
    each carries the hash of its lowest object id too,
    the same way a crop is told from its original.
    """
    pictures: dict[tuple[str, str, str] | str, list[str]] = defaultdict(list)
    crops: dict[str, str] = {}
    names_of: dict[str, str] = {}
    for object_id, crop_key, name, pixels in claims:
        crops[object_id] = crop_key
        names_of[object_id] = name
        same = (name, crop_key, pixels) if pixels and not names_nothing(name) else object_id
        pictures[same].append(object_id)

    claimants: dict[str, set[str]] = defaultdict(set)
    for ids in pictures.values():
        first = min(ids)
        claimants[image_filename(first, crop_key=crops[first], name=names_of[first])].add(first)

    names: dict[str, str] = {}
    for ids in pictures.values():
        first = min(ids)
        plain = image_filename(first, crop_key=crops[first], name=names_of[first])
        # Different pictures claim to be the same file,
        # so only the hash can tell them apart.
        name = (
            image_filename(first, crop_key=crops[first] or first, name=names_of[first])
            if len(claimants[plain]) > 1
            else plain
        )
        for object_id in ids:
            names[object_id] = name
    return names


def _short_hash(value: str, length: int = 8) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def replace_bytes(path: Path, data: bytes) -> None:
    """Write `data` as `path` by putting a new file in its place, never by rewriting it.

    A build links the last build's images and videos into its own directory
    rather than copying them, and what it makes from the pictures
    from `build_cache_dir`.
    Rewritten in place, a linked file would change
    the last build's copy too, which is the committed site when a test builds
    beside it, or what every build after reuses. Replaced, each keeps its own.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "wb") as written:
            written.write(data)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def link_or_copy(source: Path, dest: Path) -> None:
    """`source` at `dest` as a second name for the same file, or a copy across filesystems."""
    dest.unlink(missing_ok=True)
    try:
        os.link(source, dest)
    except OSError:
        copy2(source, dest)


CAPTIONS_LANGUAGE = "en"
"""The language the publications are written in, and so the captions a copied video comes with."""


def video_frame_name(file: str) -> str:
    """The first frame of the served video `file`, under `IMAGE_DIR`:
    what a video with no `Warning:` shows until it plays, on the page,
    and in its place in the PDF and the Markdown."""
    return f"{Path(file).stem}.frame.jpg"


def avatar_name(url: str) -> str:
    """What the YouTube channel's picture at `url` is called, under `IMAGE_DIR`:
    one file however many of its videos a page has."""
    return f"channel-{_short_hash(url)}.jpg"


def warning_poster_name(kind: str) -> str:
    """What a video warned of as `kind` shows until it is played, under `ASSET_DIR`:
    see `logo.warning_poster`."""
    return f"warning-{media_stem(kind) or 'video'}.svg"


def media_address(file: str) -> str:
    """The id of `file`'s lightbox, and so the `#` a link opens it at:
    `/media/File:` and the file's name, extension and all, the way Wikipedia names one.

    An id rather than an address only the script understands,
    so a link to it works with nothing but the stylesheet:
    `:target` shows the lightbox whose id the `#` names.
    """
    return f"/media/File:{Path(file).name}"


def media_fragment(address: str) -> str:
    """A `media_address` as the `#` of a link, escaped as a URL's fragment is."""
    return "#" + quote(address, safe="/:")


def column_letters(index: int) -> str:
    """The letters of a spreadsheet's column at `index`, from 0: `A`, ..., `Z`, `AA`, and on."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters
