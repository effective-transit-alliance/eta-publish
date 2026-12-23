"""What makes a set of publications a site: the list, the paths, and the index.

The per-document build lives in `build.py`.
Here is what only exists once there is more than one publication.

Each publication lands under its own published path,
taken from the `URL:` line in its front matter,
so the preview URL is the published URL with a different host in front of it.
A publication whose header names no URL is not published at all,
since a slug of its headline would be a plausible path and not the published one.
Nor is one with no `Header` section for a URL to be named in.

Which kind of publication it is comes from the same line:
`/reports/` is a report, and `/statements/` or `/mta-board-public-comment/` is a statement.

That is one publication failing, not the site:
the others are still built and the exit status still reports it.
"""

import json
import re
import shutil
import tomllib
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from enum import StrEnum
from functools import partial
from pathlib import Path, PurePosixPath
from threading import Lock
from urllib.parse import quote

import htpy
from markupsafe import Markup
from rich.console import Console

from . import console
from .archive import Stopped
from .assets import read
from .build import DOC_JSON, UNWARNED, BuildOptions, build_one, has_its_images, load, media_base
from .check_names import Check
from .checks import plural
from .emit.html import LOCAL_TIME_JS, Banner, Piece, lines, markup, phase_markup, tag
from .fetch import document_url, parse_ref
from .minify import min_name
from .naming import (
    ASSET_DIR,
    BRIEFS,
    IMAGE_DIR,
    KIND_DIRS,
    LIVE_SITE,
    REPOSITORY,
    UNPUBLISHED_DIR,
    Kind,
    partial_name,
    path_kind,
    squarespace_name,
)
from .nodes import Document, Shown
from .parse import parse

PUBLICATIONS = Path("publications.toml")
"""Which documents the site is built from, committed beside the code."""

SITE = Path("site")
"""Where the site is built, committed beside the list."""

HERE = Path()
"""This repository, as the commands run from its top."""

DRAFTS = Path("drafts")
"""A clone of the private `eta-drafts`, laid out as this checkout is:
its own `PUBLICATIONS`, built into its own `SITE`."""


class Published(StrEnum):
    """Whether, and how, a publication is out on Squarespace.

    Not a yes or no, because "out" is two different things here.
    A page built by hand in Squarespace references nothing this project hosts,
    and one pasted from `report.partial.html` references every picture, video, and stylesheet
    it was built with, so only the second needs any of them served.
    """

    AUTOMATED = "automated"
    """Live, and the live page is this publication's `report.partial.html`."""

    MANUAL = "manual"
    """Live, as a page built by hand in Squarespace."""

    DRAFT = "draft"
    """Not out yet."""


KINDS: dict[Published, tuple[str, Piece]] = {
    Published.DRAFT: ("Draft", "not published yet"),
    Published.AUTOMATED: (
        "Automatically Published",
        [
            "live on ",
            tag.a(href=LIVE_SITE)["etany.org"],
            " using ",
            tag.a(href=REPOSITORY)[tag.code["eta-publish"]],
        ],
    ),
    Published.MANUAL: ("Manually Published", ["live on ", tag.a(href=LIVE_SITE)["etany.org"]]),
}
"""What a preview page calls each kind of publication,
and what the drafts site's index says each one is, above its list of them,
as the banner says it, less what only one publication has to link:
its live page, and the file it is pasted from.
A preview page's banner says it of the one publication, linking those too, in `kind_says`."""


def kind_says(publication: Publication, doc: Document) -> Piece:
    """What the banner on `publication`'s preview page says its kind is.

    Lowercase and unpunctuated, as a note after the kind rather than a sentence of its own.
    A live one is live on ETA's site, `live` linking its page there,
    at the document's own `URL:`, which is where both live kinds are.
    An `automated` one is also credited to the file it is pasted from:
    the copy `site/published/` serves as `report.partial.min.html`, without the warnings,
    which beside the preview is `report.published.partial.min.html`, linked and named as that:
    the preview's own `report.partial.min.html` beside it is the copy with the warnings.
    """
    if publication.published is Published.DRAFT:
        return "not published yet"
    live: Piece = tag.a(href=f"{LIVE_SITE}{doc.slug}")["live"] if doc.slug else "live"
    on = [live, " on ", tag.a(href=LIVE_SITE)["etany.org"]]
    if publication.published is Published.MANUAL:
        return on
    pasted = min_name(partial_name(f"{publication_kind(doc)}.{UNWARNED}"))
    return [
        *on,
        " using ",
        tag.a(href=REPOSITORY)[tag.code["eta-publish"]],
        "'s ",
        tag.a(href=pasted)[tag.code[pasted]],
    ]


def kind_banner(publication: Publication, doc: Document, built: Piece | None = None) -> Banner:
    """The banner on `publication`'s preview page: its kind, what that is, its Google Doc,
    and the page showing it as etany.org would, minified, as the copy to look at,
    and on the drafts site, what it was `built` from.

    The document as `canonical` spells it, at its tab,
    unless the entry names a bare id or a saved response, which no browser opens.
    """
    label, _ = KINDS[publication.published]
    source = canonical(publication.url) if "docs.google.com" in publication.url else ""
    squarespace = min_name(squarespace_name(publication_kind(doc)))
    return Banner(
        label=label,
        says=kind_says(publication, doc),
        doc=source,
        squarespace=squarespace,
        built=built,
    )


@dataclass(frozen=True)
class Publication:
    """One entry of `publications.toml`."""

    url: str
    """A Docs URL including its `?tab=` id, or a path to saved JSON."""

    name: str | None = None
    """What the document is called in Drive, which is what a build checks it against.

    Not where the publication goes: that is the document's own to say.

    `None` is a document named on the command line, which states no expectation.
    An entry always states one, `""` included:
    a field left empty says the document is called nothing, which no document is."""

    tab: str | None = None
    """What the tab in `url` is called, checked the same way.

    The `?tab=` id is opaque, so nothing about the URL says which draft it points at,
    and publishing last year's draft is the mistake nothing else can catch.

    `None` on the same terms as `name`."""

    published: Published = Published.DRAFT
    """Whether it is out, and how.

    A document named on the command line is a draft:
    nothing says it is out, and assuming it is would host it."""

    kind: Kind | None = None
    """Which table of `publications.toml` the entry is in,
    checked against the document's `URL:` path.

    `None` on the same terms as `name`: only the path says, and nothing checks it."""


@dataclass
class Built:
    """A publication that made it, and where it went."""

    publication: Publication
    doc: Document
    path: str
    """Site-relative directory, e.g. `reports/digging-out-deep-hole-sas-west`."""


@dataclass
class Failed:
    publication: Publication
    error: str


@dataclass
class Site:
    built: list[Built] = field(default_factory=list)
    failed: list[Failed] = field(default_factory=list)
    clashed: list[str] = field(default_factory=list)
    """Each refusal of a publication at a path another of the build had taken, as `clashes` says it.

    Those publications are in `failed` too, since they did not build,
    but a clash is not one publication failing: nothing says which of the two is meant there."""


def social_image(doc: Document, path: str, site_url: str) -> str:
    """Where the site serves the share card, for uploading as Squarespace's social image.

    Nothing where there is no card, or where no picture of it was written.
    """
    if doc.card is None or doc.card.object_id not in doc.image_files:
        return ""
    return f"{media_base(path, site_url)}/{quote(doc.image_href(doc.card))}"


@dataclass(frozen=True)
class Hosts:
    """Where each half of the site is served: the list's own `[site]`.

    In the list rather than on the command line, because what is committed is built against them:
    a build that took them from a flag would write a different site for whoever forgot the flag.
    And with no default, because a default is a host someone forgot to change,
    and the PDF, read away from the site, carries its links wherever it goes.
    """

    published: str
    """Where `site/published/` is served, which the live pages link."""

    unpublished: str
    """Where `site/unpublished/` is served, which the previews are read at."""


def load_hosts(path: Path = PUBLICATIONS) -> Hosts:
    """The list's `[site]` URLs, each checked to be one."""
    table = tomllib.loads(path.read_text()).get("site")
    if table is None:
        raise ValueError(f"{path}: has no `[site]` table saying where the site is served")
    if not isinstance(table, dict):
        raise ValueError(f"{path}: `site` is not a `[site]` table")
    urls: dict[str, str] = {}
    for key in ("published", "unpublished"):
        if key not in table:
            raise ValueError(f"{path}: `[site]` has no `{key}` URL")
        url = str(table[key]).strip().rstrip("/")
        if not url.startswith("https://"):
            raise ValueError(f"{path}: `[site] {key} = {url!r}` is not an `https://` URL")
        urls[key] = url
    return Hosts(**urls)


def load_publications(path: Path = PUBLICATIONS) -> list[Publication]:
    """Read the publication list, which is TOML so it can carry comments.

    Comments matter here: a list of documents is where someone needs to say
    "this one is the 2025 rewrite, not the original".
    """
    return publications_in(path.read_text(), path)


def publications_in(text: str, path: Path) -> list[Publication]:
    """The publications `text` lists, as `load_publications` reads them, with `path` for errors."""
    data = tomllib.loads(text)
    # Nothing is skipped silently: `[[reports]]` for `[[report]]` would otherwise
    # build a site without the publication, and no one would be told why.
    # `tomllib` keys every heading by its first name, so a `[reports]` table
    # and a `[[reports]]` list are both caught here.
    kinds = ", ".join(f"`[[{kind}]]`" for kind in Kind)
    for key, value in data.items():
        if key == "site":
            continue
        if key not in set(Kind):
            raise ValueError(
                f"{path}: `{key}` is not a heading a list has, only `[site]` and {kinds}"
            )
        if not isinstance(value, list):
            raise ValueError(f"{path}: `{key}` must be written `[[{key}]]`, once for each entry")
    # In the order the file lists them, which `tomllib` loses between tables:
    # it gathers each table's entries on their own, so their headers give the order back.
    tables = {kind: iter(data.get(kind, [])) for kind in Kind}
    headers = re.findall(r"^\[\[\s*(\w+)\s*\]\]", text, re.MULTILINE)
    entries = [(Kind(h), next(tables[Kind(h)])) for h in headers if h in set(Kind)]
    publications = []
    for kind, entry in entries:
        url = str(entry.get("url", "")).strip()
        if not url:
            raise ValueError(f"{path}: a [[{kind}]] entry has no `url`")
        # Required rather than defaulted: a draft hosted by mistake is out,
        # and a live publication left as a draft by mistake loses its pictures.
        published = str(entry.get("published", ""))
        if published not in set(Published):
            values = ", ".join(f"`{value}`" for value in Published)
            raise ValueError(f"{path}: {url} has `published = {published!r}`, not one of {values}")
        # A string either way, never `None`: an entry states an expectation
        # whatever it says, and one that says nothing says the document is
        # named nothing, which is a disagreement like any other.
        publications.append(
            Publication(
                url=url,
                name=str(entry.get("name", "")).strip(),
                tab=str(entry.get("tab", "")).strip(),
                published=Published(published),
                kind=kind,
            )
        )
    return publications


def listed_publication(doc: str, path: Path = PUBLICATIONS) -> Publication:
    """The entry `doc` names, or `doc` itself as a document named on the command line.

    A name is what anyone remembers a publication by, and its URL is what nobody does.
    Picked by name, the entry comes with its expectations,
    so `one` checks the document against them just as `all` would.
    Case is ignored, since nobody types a title's capitals reliably.
    Anything that is not a listed name is a URL, an id, or a saved response, as before:
    no Docs URL or id reads as a publication's title.
    """
    if not path.exists():
        return Publication(url=doc)
    wanted = doc.strip().casefold()
    matches = [r for r in load_publications(path) if (r.name or "").casefold() == wanted]
    if len(matches) > 1:
        tabs = ", ".join(f"`{r.tab}`" for r in matches)
        raise ValueError(f"{path}: more than one publication is named `{doc}`, on tabs {tabs}")
    return matches[0] if matches else Publication(url=doc)


def entry_text(kind: Kind, url: str, name: str, tab: str, published: Published) -> str:
    """One `[[report]]` or `[[statement]]` block, as `publications.toml` writes them.

    Built as text rather than dumped from a table
    because the file is mostly comments:
    "this one is the 2025 rewrite, not the original" is the reason it is TOML
    at all, and a round trip through `tomllib` would drop every line of it.

    The values go through `json.dumps`, which is a TOML basic string
    for anything a Drive title can hold: the same quoting, the same escapes.
    A title with a quotation mark in it is a title, not a syntax error.
    """
    return (
        f"\n[[{kind}]]\n"
        f"name = {json.dumps(name)}\n"
        f"tab = {json.dumps(tab)}\n"
        f"url = {json.dumps(url)}\n"
        f"published = {json.dumps(str(published))}\n"
    )


def canonical(url: str) -> str:
    """A Docs URL with nothing in it but the document and the tab.

    A URL copied out of the address bar carries whatever the browser had:
    `?pli=1` says the reader is signed into more than one account, and
    `#heading=h.mkzkbxod1acf` is where their cursor was. Neither says
    anything about the document, and the fetch already ignores both.

    They are dropped here so that `publications.toml` is a list of documents
    rather than a list of the moments they were copied,
    and so that the same document pasted twice is recognized as listed.

    Anything that is not a Docs URL is left alone: a bare document id and
    a path to a saved response are both accepted, and neither has parts to drop.
    """
    if "docs.google.com" not in url:
        return url
    doc_id, tab = parse_ref(url)
    return document_url(doc_id, tab or "")


def refuse_listed(url: str, publications: list[Publication], path: Path) -> None:
    """Refuse a second entry for the document at `url`, already `canonical`.

    Two entries for one document publish it twice to the same path,
    and the second build silently overwrites the first.
    """
    if any(canonical(publication.url) == url for publication in publications):
        raise ValueError(f"{path}: already lists {url}")


def add_publication(url: str, path: Path = PUBLICATIONS) -> Publication:
    """Append the document at `url` to the publication list, named as it names itself.

    `name` and `tab` are the document's own `title` and `tabTitle`,
    which is the only reason this command exists:
    they are required to be right, and a person copying two titles out of
    Drive by hand is the step that gets them wrong.
    Which table it goes in is read off its `URL:` line the same way,
    so a document that does not say where it publishes cannot be added yet.

    An entry whose `url` is already listed is refused rather than duplicated,
    as `refuse_listed` says.

    A document being added is a draft until someone says otherwise.
    """
    url = canonical(url)
    refuse_listed(url, load_publications(path), path)

    document = load(url)
    name = str(document.get("title", ""))
    tab = str(document.get("tabTitle", ""))
    for field_name, value in (("name", name), ("tab", tab)):
        if not value:
            # Writing an empty one down is what `load_publications` refuses.
            raise ValueError(f"{url}: the document says no `{field_name}`")
    kind = publication_kind(parse(document))

    entry = entry_text(kind, url, name, tab, Published.DRAFT)
    path.write_text(path.read_text().rstrip("\n") + "\n" + entry)
    return Publication(url=url, name=name, tab=tab, kind=kind)


@dataclass(frozen=True)
class Promoted:
    """A draft `publish_draft` put in the public list, and what was saved for it."""

    publication: Publication
    """Its entry as the public list now has it."""

    saved: tuple[Path, Path] | None
    """Where what its last build saved is, and where it is copied to: `None` if nothing was."""


def entry_lines(lines: list[str], header: int) -> tuple[int, int]:
    """Where the entry whose `[[...]]` header is `lines[header]` starts and ends.

    Every line up to the next header, but for the comments and blank lines just before it,
    which are about that next one; and the comments right above its own header,
    which are about this one, as "this one is the 2025 rewrite" is.
    By lines rather than through `tomllib`, which would drop every comment in the file.
    """
    after = next(
        (i for i in range(header + 1, len(lines)) if lines[i].lstrip().startswith("[")),
        len(lines),
    )
    end = after
    while end > header + 1 and (not lines[end - 1].strip() or comment(lines[end - 1])):
        end -= 1
    start = header
    while start > 0 and comment(lines[start - 1]):
        start -= 1
    return start, end


def comment(line: str) -> bool:
    return line.lstrip().startswith("#")


def take_entry(text: str, url: str) -> tuple[str, str]:
    """`text` without the entry for `url`, and that entry, both as text, comments and all.

    The blank lines above the entry are taken out with it,
    and the ones below stay, to separate what came before it from what comes after.
    """
    lines = text.splitlines(keepends=True)
    for header, line in enumerate(lines):
        if not line.lstrip().startswith("[["):
            continue
        start, end = entry_lines(lines, header)
        entry = "".join(lines[start:end])
        listed = [value for values in tomllib.loads(entry).values() for value in values]
        if [canonical(str(value.get("url", "")).strip()) for value in listed] != [url]:
            continue
        while start > 0 and not lines[start - 1].strip():
            start -= 1
        rest = "".join(lines[:start] + lines[end:])
        return rest.rstrip("\n") + "\n", entry.rstrip("\n") + "\n"
    raise ValueError(f"no entry for {url}")


def republished(entry: str, published: Published) -> str:
    """`entry` with its `published` line saying `published`, and every other line as it was."""
    lines = entry.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if not comment(line) and line.partition("=")[0].strip() == "published":
            lines[i] = f"published = {json.dumps(str(published))}\n"
    return "".join(lines)


def publish_draft(
    ref: str,
    published: Published,
    drafts: Path = DRAFTS / PUBLICATIONS,
    public: Path = PUBLICATIONS,
    check: Callable[[Promoted], None] | None = None,
) -> Promoted:
    """Copy the draft `ref` names from `drafts` into `public`, as `published` says it is out.

    It stays in `drafts` until `take_out_published` takes it out, for the commit made of this.

    `ref` is its `name`, in any case, or its URL, as `one` takes either.
    The entry is copied whole, in its own table,
    with its comments and any field this does not read, only `published` rewritten.
    Refused if the drafts' list does not have it, has more than one by that name,
    or the public list already has its document, as `add` refuses that.

    What its last build saved goes with it, from beside `drafts` to the same path beside `public`:
    its `doc.json`, which an `--offline` build is built from, and the indexes beside it,
    `images.json`, `archives.json`, and `embeds.json`, which every build reads back.
    Without them the public list's offline build cannot build it at all,
    and the next build there would ask the archive about every source again.
    Refused if something is at that path already, as a publication there would be.

    Both lists are read and checked before anything is written,
    so a refusal leaves everything as it was.
    `check` is given what will be copied before anything is, and refuses it by raising `ValueError`.
    """
    if published is Published.DRAFT:
        raise ValueError(f"{ref}: a draft moved into `{public}` is published, so not `draft`")
    listed = load_publications(drafts)
    wanted = ref.strip().casefold()
    matches = [
        p
        for p in listed
        if (p.name or "").casefold() == wanted or canonical(p.url) == canonical(ref)
    ]
    if not matches:
        raise ValueError(f"{drafts}: lists no draft named or at `{ref}`")
    if len(matches) > 1:
        tabs = ", ".join(f"`{p.tab}`" for p in matches)
        raise ValueError(f"{drafts}: more than one draft is named `{ref}`, on tabs {tabs}")
    [draft] = matches
    url = canonical(draft.url)
    public_listed = load_publications(public)
    refuse_listed(url, public_listed, public)

    _, entry = without_entry(drafts, draft)
    entry = republished(entry, published)
    promoted = Publication(
        url=draft.url, name=draft.name, tab=draft.tab, published=published, kind=draft.kind
    )
    public_text = public.read_text().rstrip("\n") + "\n\n" + entry
    # Checked as `without_entry` checks what it takes out.
    if publications_in(public_text, public) != [*public_listed, promoted]:
        raise ValueError(f"{public}: could not add the entry for {url} to it cleanly")

    built = drafts.parent / SITE / UNPUBLISHED_DIR
    saved = saved_for(draft, saved_responses(built))
    moved = None
    if saved is not None:
        destination = public.parent / SITE / UNPUBLISHED_DIR / saved.relative_to(built)
        if destination.exists():
            raise ValueError(
                f"`{destination}` is there already, so `{saved}` cannot be copied to it"
            )
        moved = (saved, destination)

    result = Promoted(promoted, moved)
    if check is not None:
        check(result)

    public.write_text(public_text)
    if moved is not None:
        shutil.copytree(moved[0], moved[1], symlinks=True)
    return result


def without_entry(path: Path, publication: Publication) -> tuple[str, str]:
    """The list at `path` without the entry for `publication`, and that entry, both as text.

    Checked against what it was meant to do,
    so a list laid out some way `take_entry` did not expect is refused rather than mangled.
    """
    url = canonical(publication.url)
    rest, entry = take_entry(path.read_text(), url)
    if publications_in(rest, path) != [p for p in load_publications(path) if p != publication]:
        raise ValueError(f"{path}: could not take the entry for {url} out of it cleanly")
    return rest, entry


def take_out_published(
    drafts: Path = DRAFTS / PUBLICATIONS, public: Path = PUBLICATIONS
) -> list[Publication]:
    """Take each document `public` lists out of the list `drafts`, and return them.

    Only its entry: the next build of the drafts removes what the last one wrote for it.
    """
    out = {canonical(p.url) for p in load_publications(public)}
    published = [p for p in load_publications(drafts) if canonical(p.url) in out]
    for publication in published:
        rest, _ = without_entry(drafts, publication)
        drafts.write_text(rest)
    return published


def saved_responses(outdir: Path) -> dict[tuple[str, str], Path]:
    """Every response a previous build wrote under `outdir`, by document and tab.

    A publication's directory is named after its own `URL:` line, which is a path
    and not an id, so nothing about `publications.toml` says where a given entry's
    last response was written. Reading the responses is what joins the two,
    which is why each records the `documentId` and `tabId` it came from.

    Scanned once for a whole build rather than per publication:
    a site is a directory of them, and each answer is the same walk.
    """
    found: dict[tuple[str, str], Path] = {}
    for directory, key in saved_directories(outdir).items():
        found.setdefault(key, directory)
    return found


def saved_directories(outdir: Path) -> dict[Path, tuple[str, str]]:
    """Every directory under `outdir` holding a response a build wrote, with its document and tab.

    Every one, where `saved_responses` keeps the first for each document:
    a publication that moved, or failed partway into a new path, has two.
    """
    found: dict[Path, tuple[str, str]] = {}
    for saved in sorted(outdir.glob(f"*/*/{DOC_JSON}")) + sorted(outdir.glob(f"*/{DOC_JSON}")):
        try:
            document = json.loads(saved.read_text())
        except OSError, ValueError:
            # Not a saved response, whatever else it is.
            continue
        key = (str(document.get("documentId", "")), str(document.get("tabId", "")))
        if all(key):
            found[saved.parent] = key
    return found


def response_key(publication: Publication) -> tuple[str, str]:
    """What a saved response of `publication` records: its document and tab."""
    doc_id, tab = parse_ref(publication.url)
    return doc_id, tab or ""


def saved_for(publication: Publication, saved: dict[tuple[str, str], Path]) -> Path | None:
    """Where the last build of `publication` wrote its response, if it is still there."""
    return saved.get(response_key(publication))


def reusable(previous: Path | None, options: BuildOptions) -> Path | None:
    """The response a fetch may reuse, which is not every response there is.

    Drive answering that the document has not been edited is not enough on its own.
    The response is committed and the images it describes are not,
    so a fresh checkout has one describing pictures that are not beside it,
    and a `contentUri` expires within the hour and is never saved.
    Reused there, the build downloads nothing,
    the emitters have no filename to write,
    and the page publishes with every image missing.
    Fetching the document again is what turns up the URIs to download from,
    and it is only the cost of the build that a fresh checkout is doing anyway.

    A `--no-images` build reuses it regardless:
    it is not going to download them either way,
    and the pictures on disk are not what it is asking about.

    A build from what is committed builds from the response rather than reusing it,
    and asks Drive nothing about it: see `source`.
    """
    if previous is None or options.committed:
        return None
    if options.images and not has_its_images(previous):
        return None
    return previous / DOC_JSON


def publication_path(doc: Document) -> str:
    """Where this publication goes on the site, from its own front matter.

    The leading slash is dropped because the site is a directory tree,
    and a publication at the root of a domain
    would otherwise write to the root of the filesystem.

    A path that climbs is refused for the same reason and a stronger one:
    `URL: /../../etc` is a document choosing a directory outside the site,
    and the check that the committed site is what a build writes
    only ever looks inside `site/`, so it would not notice.

    A document that names no URL at all is refused rather than guessed at,
    since a slug of the headline is a plausible path and not the published one.
    That is two refusals rather than one, because it is two mistakes:
    a `Header` section with no `URL:` line in it,
    and no `Header` section at all, which is what a document has
    when its `Header` line is styled as body text rather than as a heading.
    Naming the one that happened is the difference between
    a line to go and add and a line to go and restyle.

    All three refusals are this one publication's, not the site's:
    `build_site` goes on to the next.
    """
    slug = doc.slug.strip("/")
    if not slug and not doc.has_header:
        raise ValueError(
            "no `Header` section, so nothing says where this publishes; "
            "add one, styling its heading as a heading rather than as body text"
        )
    if not slug:
        raise ValueError(
            "no `URL:` line in the `Header` section, so nothing says where this publishes; "
            "add one, as the other publications have"
        )
    if ".." in PurePosixPath(slug).parts or PurePosixPath(slug).is_absolute():
        raise ValueError(f"the `URL:` line is `{doc.slug}`, which climbs out of the site")
    return slug


def publication_kind(doc: Document) -> Kind:
    """Whether this publication is a report or a statement, from the first directory of its path.

    The path rather than a field of its own, because the path already says it,
    and on the live site: a second place to say it is a second thing to keep in step.

    A path under anything else is refused, as a path that names no URL is:
    building it as either kind is a guess about which one it is.
    """
    kind = path_kind(publication_path(doc))
    if kind is None:
        dirs = ", ".join(f"`/{name}/`" for name in KIND_DIRS)
        raise ValueError(
            f"the `URL:` line is `{doc.slug}`, which is under none of {dirs}, "
            "so nothing says whether this is a report or a statement"
        )
    return kind


def check_kind(doc: Document) -> None:
    """Warn about a path that only says what kind of publication this is by exception."""
    if PurePosixPath(publication_path(doc)).parts[0] == BRIEFS:
        doc.warn(
            Check.URL_UNDER_BRIEFS,
            "the {} line puts this under {}, which is not a kind of publication; "
            "it is built as a report",
            Shown("URL:"),
            Shown(f"/{BRIEFS}/"),
            marks=[doc.header_line("URL")],
        )


def label(publication: Publication) -> str:
    """What to call this publication in the log.

    Its entry in `publications.toml`, and the URL for a document built without one,
    which is what `eta-publish one` passes. In one place because the heading
    and the notes written under it have to agree: the same publication named two
    ways reads as two publications.
    """
    return publication.name or publication.url


def named(publication: Publication, listed: Path | None = None) -> str:
    """`publication` as a refusal names it: which document, which tab, and which list,
    if there is more than one list for it to be in.

    The tab and the list in parentheses, so that two of these joined by "and"
    still read as two publications."""
    said = [f"tab `{publication.tab}`"] if bool(publication.tab) else []
    if listed is not None:
        said.append(f"in `{listed}`")
    return f"`{label(publication)}`" + (f" ({', '.join(said)})" if said else "")


@dataclass(frozen=True)
class Placed:
    """A publication at its path, and the list it is in, if there is more than one to name."""

    publication: Publication
    path: str
    listed: Path | None = None


def clash(placed: Placed, other: Placed) -> str | None:
    """What is wrong with these two publications being where they are, if anything.

    At one path, or one inside the other,
    since a publication's directory is all of what is under its path:
    `reports/a` and `reports/a/b` would have the second's files in the first's directory.
    A directory and not a string, though: `reports/ab` is beside `reports/a`, not in it.

    Named in the order given, which is the order they are listed in.
    """
    path = placed.path
    other_path = other.path
    parts = PurePosixPath(path).parts
    other_parts = PurePosixPath(other_path).parts
    shorter = min(len(parts), len(other_parts))
    if parts[:shorter] != other_parts[:shorter]:
        return None
    a = named(placed.publication, placed.listed)
    b = named(other.publication, other.listed)
    if parts == other_parts:
        return f"{a} and {b} are both at `/{path}`"
    outer, inner = sorted((path, other_path), key=lambda p: len(PurePosixPath(p).parts))
    return f"{a} at `/{path}` and {b} at `/{other_path}`: `/{inner}` is inside `/{outer}`"


def clashes(lists: Iterable[tuple[Path | None, list[Built]]]) -> list[str]:
    """Every two publications of `lists` that would be at one path, or one inside the other.

    Each list is what built from it, beside the list itself as a refusal names it,
    or `None` for a build of one list, where saying which list is saying nothing.
    Laid out together, as one site serves them: every list's `UNPUBLISHED_DIR`
    at one root, and its `PUBLISHED_DIR` at another. Checking their paths once covers both,
    since what is published is a copy of what is unpublished, at the same paths.
    A path in one never meets a path in the other: each is served under its own prefix,
    and a path starts at its kind, so none is in the other's.

    Only what built has a path, since the path is the document's `URL:` line,
    known once the document is fetched, which is part of its build.
    Within one build, `Placing` has already refused whichever of two at one path claimed it second
    before it wrote anything, so this finds nothing there;
    it is for lists built apart and laid out together,
    checked after their builds and before anything is laid out from them.
    """
    placed = [
        Placed(built.publication, built.path, listed)
        for listed, from_list in lists
        for built in from_list
    ]
    found = []
    for i, one in enumerate(placed):
        for other in placed[i + 1 :]:
            said = clash(one, other)
            if said is not None:
                found.append(said)
    return found


class PathTaken(ValueError):
    """A publication whose path clashes with one another publication of the build has taken."""


class Placing:
    """Where each publication of one build goes, claimed before it writes anything there.

    The builds run at once, each into its own publication's directory under one output directory,
    so two documents at one path would otherwise both write into one directory,
    each reading the other's files halfway through being rewritten.
    That fails one of them over a file it did not write, which reads as a broken build
    rather than as the clash it is, and leaves the other's directory a mix of both.

    A claim is made once the document is parsed and before anything is written,
    which is as soon as the path is known. The second to claim a path
    that clashes with one already claimed, by `clash`, the rule `clashes` applies, is refused,
    and writes nothing.
    """

    def __init__(self) -> None:
        self._lock = Lock()
        self._claimed: dict[int, Placed] = {}

    def claim(self, index: int, publication: Publication, path: str) -> None:
        """Claim `path` for `publication`, at `index` in the list, or raise `PathTaken`.

        Again for the same `index` is the same publication claiming again,
        which a build does when it fetches the document a second time for its images.
        """
        with self._lock:
            mine = Placed(publication, path)
            for other_index, theirs in self._claimed.items():
                if other_index == index:
                    continue
                # In list order, whichever got here first.
                said = clash(mine, theirs) if index < other_index else clash(theirs, mine)
                if said is not None:
                    raise PathTaken(said)
            self._claimed[index] = mine


def verifier(publication: Publication) -> Callable[[Document], None]:
    """What `build_one` calls once the document is parsed and before it is written.

    A disagreement is found after the fetch and has to stop the build before the emit,
    or a publication that failed its own check leaves a directory of published files behind,
    which the next run compares against and finds nothing wrong with.

    A callback rather than the `Publication` itself,
    because which entry a document was supposed to be
    is a question about `publications.toml` and not about building a document.
    """

    def verify(doc: Document) -> None:
        said = disagreements(publication, doc)
        if said:
            raise ValueError("; ".join(said))

    return verify


def source(publication: Publication, previous: Path | None, options: BuildOptions) -> str:
    """What to build this publication from: the document, or the last response saved for it.

    A publication with no saved response cannot be built offline,
    and neither can one saved with its suggestions resolved the other way.
    Saying so is better than fetching one document
    in a run that was asked not to fetch anything.
    A build from what is committed is the same, but for its images.
    """
    if not options.offline and not options.committed:
        return publication.url
    if previous is None:
        raise ValueError(
            f"nothing saved under the output directory for `{publication.url}`; "
            f"build it once with a fetch before building it "
            f"{'from what is committed' if options.committed else 'offline'}"
        )
    # A fetch would notice this and go and get the other one.
    # Offline cannot, so it says so rather than publishing the document
    # read the way the last build happened to read it.
    saved_as = str(json.loads((previous / DOC_JSON).read_text()).get("suggestions", ""))
    if saved_as != options.suggestions:
        raise ValueError(
            f"what is saved for `{publication.url}` has its suggestions "
            f"{f'`{saved_as}`' if saved_as else 'unrecorded'}, "
            f"and this build wants them `{options.suggestions}`; "
            "reading the document the other way needs a fetch"
        )
    return str(previous)


MAX_AT_ONCE = 8
"""How many publications to build at once.

A build is almost entirely waiting on Google, so these overlap well.
A ceiling rather than one thread a publication, because the calls are rate limited
at the other end and thirty asking at once is a way to be told to wait.
"""


def build_site(
    publications: list[Publication],
    outdir: Path,
    options: BuildOptions,
    read_from: Path | None = None,
    beside: Sequence[Publication] = (),
) -> Site:
    """Build every publication, keeping going when one of them cannot be built.

    A document that cannot be fetched says nothing about the next one,
    and a site missing one publication beats no site at all.

    Several at a time, because nearly all of a build is waiting for a reply.
    No two share a connection to Google at once, which is not tidiness
    but a requirement (see `fetch._connection`): the client under the Google libraries
    is `httplib2`, and one shared across threads takes the interpreter down in the allocator
    rather than raising anything.

    Reported in the order the list gives rather than the order they finish,
    which also means the first one's warnings are printed
    while the rest are still running.

    What the last build left is read from `read_from`, `outdir` by default,
    and a publication built from another directory carries over what it reads.

    `beside` is the publications not built that keep the paths the last build wrote them at,
    which none built here may take.
    """
    # Always, not only offline: a fetch reuses one too, when Drive says
    # the document behind it has not been edited since it was written.
    saved = saved_responses(read_from or outdir)
    site = Site()
    log = console.for_stream()
    placing = Placing()
    for index, other in enumerate(beside, start=len(publications)):
        directory = saved_for(other, saved)
        if directory is not None:
            path = directory.relative_to(read_from or outdir).as_posix()
            placing.claim(index, other, path)

    def build(index: int, publication: Publication) -> tuple[Document, str]:
        previous = saved_for(publication, saved)
        named = label(publication)
        checked = verifier(publication)

        def verify(doc: Document) -> None:
            # After the entry's own check: a document that is not the one listed
            # has no claim to the path it names.
            checked(doc)
            placing.claim(index, publication, publication_path(doc))

        # Named for the whole of the build, so the notes it writes along the
        # way say which publication they are about. Several publications are built at
        # once and each writes as it goes, so an unattributed line is one the
        # reader has to guess the owner of.
        with (
            console.about(named),
            console.stepping(partial(rows.show, named)),
        ):
            try:
                return build_one(
                    source(publication, previous, options),
                    outdir,
                    options,
                    verify=verify,
                    cached=reusable(previous, options),
                    previous=previous,
                    read_from=read_from,
                    publishes=publication.published is Published.AUTOMATED,
                    banner=partial(kind_banner, publication, built=options.built)
                    if options.banners
                    else None,
                    images_from=publication.url if options.committed else None,
                )
            finally:
                rows.drop(named)
                along()

    # The whole build as one bar, and a line under it per publication saying what it
    # is doing: a publication is printed only once it and every one listed before it
    # are done, which on a build that archives can be minutes of nothing.
    with (
        console.progress("building publications", len(publications), quiet=True) as along,
        console.watching() as rows,
    ):
        return _built(publications, build, site, log, options)


def _built(
    publications: list[Publication],
    build: Callable[[int, Publication], tuple[Document, str]],
    site: Site,
    log: Console,
    options: BuildOptions,
) -> Site:
    """Run `build` over every publication at once, writing each out in list order as it is done."""
    pool = ThreadPoolExecutor(max_workers=max(1, min(len(publications), MAX_AT_ONCE)))
    started = [
        (publication, pool.submit(build, index, publication))
        for index, publication in enumerate(publications)
    ]
    try:
        for index, (publication, building) in enumerate(started):
            # A blank line between publications and none above the first:
            # a publication is a heading and everything under it, and a run of them
            # with nothing between is one list of warnings rather than three.
            if index:
                log.line()
            named = label(publication)
            try:
                doc, path = building.result()
            except Exception as e:
                # Broad on purpose: a fetch, parse, disagreement, or disk failure
                # is the same decision here,
                # which is to keep going and say which publication did not make it.
                console.write(console.failed(named, str(e)), log)
                site.failed.append(Failed(publication=publication, error=str(e)))
                if isinstance(e, PathTaken):
                    site.clashed.append(str(e))
                continue
            paste = [
                ("SEO title", doc.title),
                ("SEO description", doc.meta.get("SEO Description", "")),
                # A blog post's excerpt, or a page's line in `What's New`.
                ("Short", doc.meta.get("Short", "")),
                # Where the page that shows it is: only a live page's is published.
                (
                    "Social image",
                    social_image(
                        doc,
                        path,
                        options.published_url
                        if publication.published is Published.AUTOMATED
                        else options.unpublished_url,
                    ),
                ),
            ]
            console.write(console.built(named, path, doc.warnings, log, paste), log)
            site.built.append(Built(publication=publication, doc=doc, path=path))
    except KeyboardInterrupt:
        # Not waited on: `Ctrl+C` reaches only this thread, and the publications
        # are on others, each in the middle of a request that can take a
        # minute. Waiting for them is what made one `Ctrl+C` look like
        # nothing, and a second one a traceback through the joining.
        pool.shutdown(wait=False, cancel_futures=True)
        running = [label(publication) for publication, building in started if building.running()]
        said = "stopped"
        if running:
            said += " while building " + ", ".join(running)
        waiting = console.waiting_on()
        if waiting:
            said += "; waiting on:\n" + "\n".join(f"  {line}" for line in waiting)
        raise Stopped(said) from None
    pool.shutdown()
    return site


def disagreements(publication: Publication, doc: Document) -> list[str]:
    """Where `publications.toml` and the document it points at do not match.

    Only checkable here, after the fetch:
    nothing in `publications.toml` says what the document is called
    or which of its tabs a `?tab=` id picks out.

    Every expectation is compared, and nothing about a value exempts it:
    an unanswered question is not a passed check,
    and a blank is not a shorter entry.
    Only a document named straight on the command line is skipped,
    which is not an entry and holds no expectation to compare.

    Not warnings: the document is fine and this file is wrong about it,
    which is nothing for the writers to fix
    and not something to publish past either.
    """
    checks = (
        ("calls this", publication.name, "the document is named", doc.file_title),
        ("expects the tab", publication.tab, "the tab is named", doc.tab_title),
        ("lists this as a", publication.kind, "its `URL:` line makes it a", publication_kind(doc)),
    )
    return [
        f"publications.toml {said} `{expected}`, but {found_label} `{found}`"
        for said, expected, found_label, found in checks
        if expected is not None and expected != found
    ]


INDEX_CSS = read("index.css")


def index_order(built: Built) -> tuple[bool, bool, float]:
    """The published newest first, as a list of publications reads, then the drafts soonest due.

    A draft is ordered by when its line in the index says it is due, `index_date`,
    as an instant, `Due.instant`, so two due the same day are in the order of their times.
    Anything undated goes last in its group, in the list's order.
    """
    doc = built.doc
    if not doc.phase:
        published = doc.published
        return False, published is None, -(published or date.min).toordinal()
    due = doc.due
    return True, due is None, due.instant.timestamp() if due else 0


def credited(role: str, names: list[str]) -> Piece:
    """`names` after `role`, e.g. `Contributors: A, B`, or `role:` alone when there are none."""
    label = tag.span(class_="role")[f"{role}{'s' if len(names) > 1 else ''}"]
    return [label, f": {', '.join(names)}".rstrip()]


def index_date(doc: Document) -> Piece:
    """When a publication came out, or for a draft, the last date its schedule gives.

    A draft's date says which step it is due for, since a bare date reads as when it came out,
    and the time it is due by, where the header gives one.
    A time in a time zone is an instant, which is in the markup in UTC
    and which `local-time.js` shows in the reader's own time zone,
    as the drafts site's banner shows when its commit was made;
    where the script does not run, it is as the document shows it, in its own zone.
    A day, or a time in no zone, names no instant, so it is shown as the document writes it.
    """
    if not doc.phase:
        return f"Published {doc.dateline}" if doc.dateline else ""
    due = doc.due
    if due is None:
        return ""
    when = due.when
    # `.day` avoids the zero padding a date chip does not show, as `%-I` does for the hour.
    written = f"{when:%B} {when.day}, {when.year}"
    if isinstance(when, datetime):
        written += f" {when:%-I:%M %p}"
    if due.at is None:
        return f"{due.step} due {written}"
    utc = due.at.astimezone(UTC)
    return [
        f"{due.step} due ",
        tag.time(datetime=f"{utc:%Y-%m-%dT%H:%M:%SZ}", data_local="long")[f"{written} {due.at:%Z}"],
    ]


def local_time_script(built: Iterable[Built]) -> list[Piece]:
    """`local-time.js`, for an index where a draft is due at an instant, or nothing.

    Only there, so an index with no such time is the same page it was without one.
    """
    if any(b.doc.phase and b.doc.due and b.doc.due.at for b in built):
        return [tag.script[Markup(f"\n{LOCAL_TIME_JS}")]]
    return []


def index_entry(built: Built) -> Piece:
    """`built` as a line of an index, linking it at its own path."""
    doc = built.doc
    warned = plural(len(doc.warnings), "warning")
    meta = [
        m
        for m in (
            tag.a(href=f"{built.path}/")[doc.slug] if doc.slug else "",
            index_date(doc),
            credited("Project Manager", doc.project_managers),
            credited("Contributor", doc.contributors) if doc.contributors else "",
            warned,
        )
        if bool(m)
    ]
    # The phase above the title, as the publication itself carries it:
    # a draft has to say so wherever it is read, and this list is where
    # someone picks which publication to open.
    phase = [Markup(phase_markup(doc.phase))] if doc.phase else []
    # The share card, as a link to the publication shows it everywhere else.
    # Decorative here: the title beside it is the same words, and a link.
    thumbnail: list[Piece] = []
    if doc.card is not None and doc.card.object_id in doc.image_files:
        src = f"{built.path}/{IMAGE_DIR}/{quote(doc.image_href(doc.card))}"
        thumbnail.append(
            tag.a(href=f"{built.path}/", tabindex="-1", aria_hidden="true")[
                htpy.img(class_="card", src=src, alt="", loading="lazy")
            ]
        )
    return tag.li[
        *thumbnail,
        *phase,
        tag.a(href=f"{built.path}/")[tag.strong[doc.title]],
        # What a blog post's excerpt or `What's New` says, so the card says the same.
        tag.div(class_="short")[doc.meta.get("Short", "")],
        *(tag.div(class_="meta")[m] for m in meta),
    ]


def index_page(site: Site) -> str:
    """The site's front page: every publication, and anything that did not build.

    Failures are on the page, not only in the log, because the page is what people read.
    A publication quietly missing from a list of four is hard to notice;
    a line saying which one failed and why is not.
    """
    entries = [index_entry(built) for built in sorted(site.built, key=index_order)]
    failures = [
        tag.p(class_="failed")[f"{f.publication.name or f.publication.url}: {f.error}"]
        for f in site.failed
    ]
    page: list[Piece] = [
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
        tag.title["ETA publication previews"],
        htpy.link(rel="icon", type="image/svg+xml", href=f"{ASSET_DIR}/logo.svg"),
        tag.style[Markup(f"\n{INDEX_CSS}")],
        tag.h1["ETA publication previews"],
        tag.p["Built from the Google Docs, warnings included. Not the published pages."],
        tag.ul["\n", lines(entries), "\n"],
        *failures,
        *local_time_script(site.built),
    ]
    return markup([Markup("<!doctype html>"), "\n", lines(page), "\n"])
