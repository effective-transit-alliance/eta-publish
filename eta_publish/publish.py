"""Building a list of publications into a site, for every command that builds one.

`all` and `one` in `__main__`, and the `drafts` commands in `drafts`,
all build through `publish`, and offer the options it takes spelled the same way.
"""

import glob
import os
import shutil
import tempfile
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from typer import Exit, Option

from . import console, format, minify
from .build import (
    ANONYMOUS_WARNED,
    UNWARNED,
    BuildOptions,
    anonymous_warning,
    asset_base,
    check_code_block_size,
)
from .build_cache import prune_build_cache
from .check_names import Check
from .emit.html import Piece
from .logo import write_logo
from .naming import ASSET_DIR, PARTIAL, UNPUBLISHED_DIR, partial_name, squarespace_name
from .published import write_published
from .site import (
    Failed,
    Hosts,
    Publication,
    Site,
    build_site,
    index_page,
    label,
    publication_kind,
    response_key,
    saved_directories,
    saved_for,
    saved_responses,
)
from .squarespace_check import check_copy
from .staff import STAFF_JSON, look_up, read_staff, write_staff


class Suggestions(StrEnum):
    """How to resolve the document's open suggestions.

    An enum, so `--suggestions` cannot be handed a mode the API does not have.
    """

    REJECTED = "rejected"
    ACCEPTED = "accepted"


Outdir = Annotated[
    Path,
    Option("-o", "--outdir", help="where the site is written; `site/` is the committed one"),
]
Suggested = Annotated[
    Suggestions,
    Option("--suggestions", help="how to resolve open suggestions; rejected is what the doc says"),
]
Split = Annotated[
    bool,
    Option(help="write the HTML as numbered pieces cut at h2, for oversized publications"),
]
Images = Annotated[
    bool,
    Option(help="download the images; the output references them either way"),
]
Archive = Annotated[
    bool,
    Option(help="look up or ask for a capture of every source not already archived"),
]
Offline = Annotated[
    bool,
    Option(help="rebuild from the responses saved by the last build; no network"),
]
Committed = Annotated[
    bool,
    Option(
        "--committed",
        help="build the text from the responses saved by the last build, "
        "fetching the documents only for their images, "
        "and fail a publication whose pictures differ from its `images.json`",
    ),
]
EmbedAssets = Annotated[
    bool,
    Option(
        help="carry the stylesheet and script in `report.partial.html`"
        " rather than linking the site's, for a fragment to paste before the site is pushed"
    ),
]
HostedMedia = Annotated[
    bool,
    Option(help="link `report.partial.html`'s images and videos where the site serves them"),
]
SourceBrackets = Annotated[
    bool,
    Option(
        help="show each cited link's bracketed number in the text;"
        " off, it is in the box hovering opens and in the Sources list"
    ),
]
Comments = Annotated[
    bool,
    Option(help="ask how many comment threads are open; the slowest thing a build does"),
]
"""The options the commands that build share, spelled once,
so commands that build the same way offer the same switches."""


def publish(
    publications: list[Publication],
    outdir: Path,
    suggestions: Suggestions,
    split: bool,
    images: bool,
    comments: bool,
    offline: bool = False,
    archive: bool = True,
    listed: list[Publication] | None = None,
    whole: bool = False,
    into: Path | None = None,
    hosted_media: bool = True,
    embed_assets: bool = False,
    source_brackets: bool = False,
    *,
    hosts: Hosts,
    built: Piece | None = None,
    beside: Sequence[Publication] = (),
    committed: bool = False,
) -> Site:
    """Build these publications and write the index over them.

    One document and a whole list end here alike.
    A publish of one publication is a publish of a list with one entry,
    down to the index page, which is the page that says what failed.

    Built into a directory of its own beside `outdir`, reading what the last
    build left in `outdir`, and only then put in its place: nothing reads a file
    halfway through being rewritten, and nothing the build no longer writes,
    like an image taken out of a document, outlives it. `whole` is a build of
    the entire list, which replaces the entire site; otherwise only the publications
    built are replaced. `into` builds there and leaves `outdir` as it is.

    `beside` is the publications not built that keep their places in `outdir`:
    the build is refused, as for two it builds, if one it builds is at the path of one of those.

    Every preview page says which kind of publication it is,
    and, given `built`, what it was built from, as only the drafts site says.

    Then `published/` is written from what was installed, for the `automated`
    publications in `listed`, the whole list whichever of it was built.

    Ends with the line saying how it went, and leaves the exit status to
    `publication_outcome`, so a list with a publication that failed
    does not stop the next being built.
    Two publications at one path do: the build is refused then and there, with `Exit`,
    since nothing says which of the two belongs at that path.
    """
    write_logo()
    options = BuildOptions(
        suggestions=str(suggestions),
        split=split,
        images=images,
        archive=archive,
        comments=comments,
        offline=offline,
        committed=committed,
        hosted_media=hosted_media,
        embed_assets=embed_assets,
        source_brackets=source_brackets,
        banners=True,
        built=built,
        unpublished_url=hosts.unpublished,
        published_url=hosts.published,
    )
    if into is not None:
        site = write_site(publications, into, options, read_from=outdir, beside=beside)
        host(site, into, listed or [], images, options.published_url)
    else:
        outdir.mkdir(parents=True, exist_ok=True)
        abandoned(outdir.parent, f".{outdir.name}-building-")
        staging = Path(
            tempfile.mkdtemp(dir=outdir.parent, prefix=f".{outdir.name}-building-{os.getpid()}-")
        )
        with console.cleaned_up(lambda: shutil.rmtree(staging, ignore_errors=True)):
            site = write_site(publications, staging, options, read_from=outdir, beside=beside)
            install(site, staging, outdir, whole)
        host(site, outdir, listed or [], images, options.published_url)
    # Once this build has said what it used, by using it, so all it removes is what nothing did.
    prune_build_cache()
    summarize(site)
    return site


def host(site: Site, root: Path, listed: list[Publication], images: bool, site_url: str) -> None:
    """Write `root`'s `published/`, counting a live page left missing a file as a failure.

    A failure rather than a warning: the publication built,
    but a page already out is linking a picture nobody is serving.
    """
    log = console.for_stream()
    for publication, problem in write_published(root, listed, complete=images, site_url=site_url):
        log.line()
        console.write(console.failed(label(publication), problem), log)
        site.failed.append(Failed(publication=publication, error=problem))


def abandoned(parent: Path, prefix: str) -> None:
    """Remove what a build stopped partway left in `parent`, named `prefix<pid>-`.

    A stopped build removes its own directory, but its other threads can
    still be writing into it as it does, and so put some of it back before
    the process is gone. One whose process is no longer running is left over
    from that, and nothing else will ever remove it; one whose process is
    running is another build's, and is left alone.
    """
    for leftover in parent.glob(f"{glob.escape(prefix)}*"):
        pid = leftover.name.removeprefix(prefix).partition("-")[0]
        if not pid.isdigit() or _running(int(pid)):
            continue
        shutil.rmtree(leftover, ignore_errors=True)


def _running(pid: int) -> bool:
    """Whether a process `pid` exists, which is all a signal 0 asks."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def write_site(
    publications: list[Publication],
    root: Path,
    options: BuildOptions,
    read_from: Path,
    beside: Sequence[Publication] = (),
) -> Site:
    """Build the publications under `root`, reading what the last build left under `read_from`.

    Both are output directories, holding `UNPUBLISHED_DIR` and not the publications themselves.

    The staff page is read once here, for every publication, unless offline,
    and what it lists is saved for the next build: see `staff.STAFF_JSON`.
    So is the page `report.squarespace.html` copies, to warn where the copy is out of date:
    see `squarespace_check`.
    A build from what is committed does not read the staff page:
    the names it lists decide what the pages link, and the pages are committed.
    """
    outdir = root / UNPUBLISHED_DIR
    staff = read_staff(read_from / UNPUBLISHED_DIR)
    # Each waits on a page of its own.
    with ThreadPoolExecutor(max_workers=1) as pool:
        checking = None if options.offline else pool.submit(check_copy)
        if not options.offline and not options.committed:
            staff = look_up(staff)
        if checking is not None:
            checking.result()
    options = replace(options, staff=staff)
    site = build_site(
        publications, outdir, options, read_from=read_from / UNPUBLISHED_DIR, beside=beside
    )

    # Before anything is laid out or put in place: of two publications at one path,
    # whichever claimed the path second was refused before it wrote anything, and has said so,
    # but the first is still no more the one meant there than the second.
    # So the whole build, not the two publications.
    if site.clashed:
        report_failures(failures(site))
        raise Exit(code=1)

    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "index.html").write_text(index_page(site))
    write_staff(outdir, staff)

    # Belt to the `noindex` the pages carry, and the weaker half of the pair:
    # a crawler reads `robots.txt` from the root of the host,
    # so under a project page like `<user>.github.io/eta-publish/` this file asks
    # nothing of anyone. It is here for whoever serves these pages from a root later,
    # and so that the intent is visible in the site rather than only in the
    # emitter. Remove it, and the `noindex`, when the publications go out.
    (outdir / "robots.txt").write_text("User-agent: *\nDisallow: /\n")

    # Once, over everything just written, rather than per file as it was
    # written: `biome` costs far more to start than to run.
    format.tree(outdir)

    # After the formatting, which `minify` starts from and `biome` would undo.
    # Checked meanwhile, since neither reads what the other writes.
    with ThreadPoolExecutor(max_workers=1) as pool:
        linting = pool.submit(format.lint, outdir)
        _minify(site, outdir, options)
        linting.result()

    for built in site.built:
        index_links(outdir / built.path, publication_kind(built.doc))

    # The one to paste, and so the one whose size matters.
    for built in site.built:
        publication = outdir / built.path / partial_name(publication_kind(built.doc))
        pasted = publication.with_name(minify.min_name(publication.name))
        if pasted.exists():
            check_code_block_size(built.doc, pasted)
        elif publication.exists():
            check_code_block_size(built.doc, publication)
    return site


def _minify(site: Site, outdir: Path, options: BuildOptions) -> None:
    """Write the `.min` copy of every page and shared asset of `site`, in `outdir`.

    Many at once, since each is a program of its own to run.
    """
    pages: list[tuple[Path, str, tuple[str, ...]]] = [(outdir / "index.html", "", ())]
    for built in site.built:
        kind = publication_kind(built.doc)
        directory = outdir / built.path
        pages.append((directory / f"{kind}.html", asset_base(built.path), minify.PAGE_ASSETS))
        # `report.partial.html` or `statement.partial.html`, its `--split` pieces,
        # and the published copy of each.
        # Not a fragment carrying its stylesheet and script, which links no `.min` ones.
        if not options.embed_assets:
            for page in sorted(directory.glob(f"{kind}*.{PARTIAL}.html")):
                published = page.name.split(".")[1] == UNWARNED
                url = options.published_url if published else options.unpublished_url
                pages.append((page, f"{url}/{ASSET_DIR}", minify.FRAGMENT_ASSETS))
        # `report.squarespace.html`, on the preview host only, linking what its fragment does.
        squarespace = directory / squarespace_name(kind)
        if squarespace.exists():
            linked = () if options.embed_assets else minify.FRAGMENT_ASSETS
            pages.append((squarespace, f"{options.unpublished_url}/{ASSET_DIR}", linked))
    # Found before the threads that run it, each of which would otherwise look for it.
    minify.minhtml()
    with ThreadPoolExecutor(max_workers=os.cpu_count()) as pool:
        assets = pool.submit(minify.assets, outdir / ASSET_DIR) if site.built else None
        minified = [pool.submit(minify.page, *page) for page in pages]
        for done in minified:
            done.result()
        if assets is not None:
            assets.result()


def index_links(directory: Path, kind: str) -> None:
    """Link `index.html` in a publication's `directory` to its page, `report.html`,
    and `index.min.html` to `report.min.html`, if it has one.

    So the directory is a page at its own URL, `/reports/<slug>/`, as the site serves it,
    while the page is named for what it is beside `report.md` and `report.pdf`.
    A link rather than a copy, so the two cannot differ;
    relative, so it holds wherever the tree is moved.
    Both uploads follow it, GitHub Pages' artifact with `tar --dereference`
    and `wrangler pages deploy`, so each serves `index.html` as the page.

    After the formatting and the minifying, which would otherwise each read the page twice.
    """
    for name in ("index.html", minify.min_name("index.html")):
        target = name.replace("index", kind, 1)
        link = directory / name
        link.unlink(missing_ok=True)
        if (directory / target).is_file():
            link.symlink_to(target)


def install(site: Site, built: Path, outdir: Path, whole: bool) -> None:
    """Put what was built in `built` where it is published, `outdir`.

    A whole site replaces the whole site, keeping only what the last build
    wrote for a publication that failed this time: a site missing a publication beats no
    site at all, and an older copy of it beats a missing one.
    Otherwise each publication built replaces its own directory and nothing else,
    with any other its document was at before its `URL:` line moved it,
    along with the index, the shared assets every page links, and `STAFF_JSON`.
    The assets it did not write stay: a warning's poster is written only by a publication
    with a video warned of that way, and one not built here may still link it.

    Both are output directories, holding `UNPUBLISHED_DIR`.
    """
    if whole:
        for failed in site.failed:
            previous = saved_for(failed.publication, saved_responses(outdir / UNPUBLISHED_DIR))
            if previous is None:
                continue
            kept = built / previous.relative_to(outdir)
            if not kept.exists():
                # `index.html` stays a link to `report.html`, rather than a second copy of it.
                shutil.copytree(previous, kept, symlinks=True)
        old = outdir.with_name(f"{built.name}-old")
        outdir.rename(old)
        built.rename(outdir)
        shutil.rmtree(old)
        return
    built = built / UNPUBLISHED_DIR
    outdir = outdir / UNPUBLISHED_DIR
    outdir.mkdir(exist_ok=True)
    saved = saved_directories(outdir)
    for entry in site.built:
        for directory, key in saved.items():
            if key == response_key(entry.publication):
                shutil.rmtree(directory, ignore_errors=True)
        shutil.rmtree(outdir / entry.path, ignore_errors=True)
        (outdir / entry.path).parent.mkdir(parents=True, exist_ok=True)
        (built / entry.path).rename(outdir / entry.path)
    # Each publication writes these as it builds, so with none built there are none.
    # Moved into place rather than written over, since `published/` holds links to the last build's.
    for asset in [path for path in (built / ASSET_DIR).rglob("*") if path.is_file()]:
        installed = outdir / asset.relative_to(built)
        installed.parent.mkdir(parents=True, exist_ok=True)
        asset.replace(installed)
    for name in ("index.html", minify.min_name("index.html"), "robots.txt", STAFF_JSON):
        (built / name).replace(outdir / name)


def summarize(site: Site) -> None:
    """One line saying how the build went.

    Where each publication went is on that publication's own heading, said as it was
    built rather than listed again once they all were.
    Each failure is only counted here:
    `publication_outcome` says them again, with their reasons, last of all.
    """
    log = console.for_stream()
    if site.built or site.failed:
        # Off the last publication's warnings, since it is about all of them.
        log.line()
    console.write(
        console.summary(
            len(site.built),
            len(site.failed),
            sum(len(built.doc.warnings) for built in site.built),
        ),
        log,
    )


MISSING_MEDIA = {
    Check.VECTOR_DOWNLOAD_FAILED,
    Check.VECTOR_COPY_MISSING,
    Check.IMAGE_URIS_MISSING,
    Check.IMAGE_WITHOUT_URI,
    Check.EMBED_LOOKUP_FAILED,
    Check.EMBED_DOWNLOAD_FAILED,
}
"""Failures that leave a hole in a deployment.

A raster served from the document or a video recovered from a verified copy
still has its media, so neither fallback belongs here.
"""


def failures(site: Site) -> list[tuple[str, str]]:
    """Each publication of `site` that failed, by its label, and why."""
    return [(label(failed.publication), failed.error) for failed in site.failed]


def report_failures(failed: Sequence[tuple[str, str]]) -> None:
    """Say every failure again, below everything else the run said."""
    log = console.for_stream()
    log.line()
    console.write(console.failures(failed), log)


def publication_outcome(*sites: Site, deploying: bool = False) -> None:
    """What is said once every site is built, and the exit status they add up to.

    The failures last, each with its reason, so the end of the log is where they are.
    """
    if ANONYMOUS_WARNED.is_set():
        # After every publication, so it is on screen when a build that failed nothing ends.
        log = console.for_stream()
        log.line()
        console.write(anonymous_warning(), log)
    failed = [failure for site in sites for failure in failures(site)]
    if deploying:
        for site in sites:
            for built in site.built:
                missing = [str(w) for w in built.doc.warnings if w.check in MISSING_MEDIA]
                if missing:
                    reason = "\n".join(["cannot deploy with missing media:", *missing])
                    failed.append((label(built.publication), reason))
    # Non-zero when anything failed, even though the rest of the site was written,
    # so an unattended run cannot fail quietly.
    if failed:
        report_failures(failed)
        raise Exit(code=1)
