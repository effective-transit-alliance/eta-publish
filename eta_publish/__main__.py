"""`eta-publish`: Google Docs in, a publishable site out.

    eta-publish all             every publication in `publications.toml`, into `site/unpublished/`,
                                and in `drafts/publications.toml`, into `drafts/site/unpublished/`
    eta-publish all --drafts    only the drafts' publications
    eta-publish all --commit    the daily pull of `publications.toml`, a commit for each change
    eta-publish all --drafts --commit
                                the drafts' daily pull, a commit in `drafts/` for each change
    eta-publish one <doc>       one document, wherever you point it or by its listed name,
                                in either list; a draft's name builds into `drafts/site/`
    eta-publish add <url>       write that document's entry into the drafts' list
    eta-publish publish <name>  move a draft into the list, as published, and rebuild it there
    eta-publish publish <name> --commit
                                the same, then commit in `drafts/`, and then here
    eta-publish logo            write the logo charts carry from the logo as drawn
    eta-publish fonts           download the fonts the publications are set in, if not yet cached
    eta-publish suggest all     say what the warnings would add to each document, or `--apply` it
    eta-publish suggest <doc>   the same for one document, by its listed name or its URL
    eta-publish drafts site     build the drafts site, every publication labeled with its kind
    eta-publish drafts preview  build the drafts site, and upload it as this branch's preview
    eta-publish drafts deploy   the same from CI, for any branch, `main` included
    eta-publish drafts viewers list
                                who may sign in to the drafts site, from Cloudflare Access
    eta-publish drafts viewers add <email>...
                                let those addresses sign in

`all` and `one` write the logo first too, so an edited one is never left behind.

`all` is what the workflow runs and what the committed site is built from.
`one` is for a document before it is on the list, or one publication off it,
and takes a Docs URL, a bare id, a saved Docs response,
or a name from `publications.toml` or `drafts/publications.toml`.

Both build the same way and write the same index,
so the common case and the real case stay on the same code.
Each publication lands under the path its own front matter gives it.
"""

import signal
import sys
from contextlib import suppress
from enum import StrEnum
from pathlib import Path
from typing import Annotated, override

from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from typer import Argument, BadParameter, Exit, Option, Typer
from typer._click import Context, HelpFormatter
from typer.core import TyperCommand

from . import console
from .drafts import drafts
from .fetch import FetchFailed
from .format import ROOT
from .logo import LOGO, write_logo
from .naming import UNPUBLISHED_DIR
from .promote import promote
from .publish import (
    Archive,
    Comments,
    Committed,
    EmbedAssets,
    HostedMedia,
    Images,
    Offline,
    Outdir,
    SourceBrackets,
    Split,
    Suggested,
    Suggestions,
    publication_outcome,
    publish,
)
from .pull import Before, before_pull, commit_pull
from .site import (
    DRAFTS,
    HERE,
    PUBLICATIONS,
    SITE,
    Publication,
    Published,
    add_publication,
    label,
    listed_publication,
    load_hosts,
    load_publications,
    saved_for,
    saved_responses,
)
from .suggest import DocsApi, Overlap, tally
from .suggest import suggest as suggest_one
from .suggest import write as write_outcome
from .viewers import viewers

# Only for `fonts`, so no other command loads `requests` for it.
lazy from .fonts import FontDownloadFailed, FontMismatch, fonts

# With nothing to do, each prints its help rather than that something is missing:
# a command group has no action of its own, and nor does a command missing a required argument.
app = Typer(
    context_settings={"help_option_names": ["-h", "--help"]}, help=__doc__, no_args_is_help=True
)
app.add_typer(drafts, name="drafts")
drafts.add_typer(viewers, name="viewers")


@app.command(name="all")
def build_all(
    publications: Annotated[
        Path,
        Argument(metavar="LIST", help="a `.toml` list of publications"),
    ] = PUBLICATIONS,
    outdir: Outdir = SITE,
    suggestions: Suggested = Suggestions.REJECTED,
    split: Split = False,
    hosted_media: HostedMedia = True,
    embed_assets: EmbedAssets = False,
    source_brackets: SourceBrackets = False,
    images: Images = True,
    archive: Archive = True,
    comments: Comments = True,
    offline: Offline = False,
    from_committed: Committed = False,
    into: Annotated[
        Path | None,
        Option(
            help="build here instead, reading the last build from OUTDIR and leaving it as it is"
        ),
    ] = None,
    only_drafts: Annotated[
        bool,
        Option(
            "--drafts",
            help="build only the drafts, from `drafts/publications.toml` into `drafts/site/`",
        ),
    ] = False,
    commit: Annotated[
        bool,
        Option(
            "--commit",
            help="commit each publication or other file the pull changed: "
            "of `publications.toml` alone here, or with `--drafts` in `drafts/`",
        ),
    ] = False,
    failed_list: Annotated[
        Path | None,
        Option(
            "--failed",
            metavar="FILE",
            help="with `--commit`, once the commits are made, "
            "write the name of each publication that failed to build, one to a line",
        ),
    ] = None,
) -> None:
    """Build every publication in a list, into a site with an index.

    Both defaults name the committed thing,
    so `eta-publish all` with no arguments rebuilds the site as it ships,
    and the drafts' site too, from a clone of `eta-drafts` in `drafts/`.
    Without a `drafts/`, as in CI, only the site; a `drafts/` without its list is an error.

    `--drafts` builds only the drafts.
    `--commit` is the daily pull of a list's documents:
    it builds `publications.toml` alone and commits what it changed here,
    or with `--drafts` the drafts' list and commits in `drafts/`,
    one commit for each publication, for each directory of a document with no entry,
    and for each other file,
    each taking only the files the build changed, whatever else is staged,
    and none for a publication that failed to build, whose files go back as `HEAD` has them.
    Nothing it finds in the repository stops it: what can't be committed is warned of and left.
    `--failed` is for a workflow to tell a publication failing apart from any other failure:
    the file is removed first, and written only once the commits are made,
    so a non-zero exit with names in it is publications failing, and nothing else.

    `--committed` is what the deploy builds: what was committed, with the images it describes.
    """
    if from_committed and offline:
        raise BadParameter(
            "it fetches the documents for their images, which `--offline` would not",
            param_hint="--committed",
        )
    if commit and not committed(publications, outdir):
        raise BadParameter(
            "the commits are of a list built into its own repository's `site/`, "
            "so a different LIST or `-o` has nothing to commit",
            param_hint="--commit",
        )
    if commit and into is not None:
        raise BadParameter(
            "the commits are of the site the list builds into, "
            "so a build elsewhere has nothing to commit",
            param_hint="--commit",
        )
    if failed_list is not None and not commit:
        raise BadParameter(
            "it says which publications the commits leave out", param_hint="--failed"
        )
    if only_drafts:
        if not committed(publications, outdir):
            raise BadParameter(
                "the drafts are built from their own list into their own site, "
                "so a different LIST or `-o` is a build of that, not of the drafts",
                param_hint="--drafts",
            )
        if not DRAFTS.is_dir():
            raise BadParameter(
                f"no `{DRAFTS}/`: clone `eta-drafts` as `{DRAFTS}/` to build the drafts",
                param_hint="--drafts",
            )
        lists = [(DRAFTS / PUBLICATIONS, DRAFTS / SITE)]
    else:
        lists = [(publications, outdir)]
        # A pull commits in one repository, so this one's leaves the drafts to theirs.
        if into is None and not commit and committed(publications, outdir) and DRAFTS.is_dir():
            lists.append((DRAFTS / PUBLICATIONS, DRAFTS / SITE))
    # Every list read before anything is built,
    # so a mistake in the second is not found after minutes spent on the first.
    loaded = []
    for path, _ in lists:
        if path == DRAFTS / PUBLICATIONS and not path.exists():
            raise BadParameter(
                f"`{DRAFTS}/` is there but `{path}` is not: "
                "the drafts are built from it, so a clone of `eta-drafts` without it is broken",
                param_hint="LIST",
            )
        try:
            loaded.append((load_publications(path), load_hosts(path)))
        except (OSError, ValueError) as e:
            # Typer's own wording for a bad argument, because that is what it is.
            raise BadParameter(str(e), param_hint="LIST") from e
    if failed_list is not None:
        failed_list.unlink(missing_ok=True)
    # The repository the pull commits in: the one its list is in, and builds into.
    repo = DRAFTS if only_drafts else HERE
    # What the commits need from it before the build changes it.
    before: Before | None = before_pull(repo) if commit else None
    log = console.for_stream()
    sites = []
    for (path, site_dir), (listed, hosts) in zip(lists, loaded, strict=True):
        if len(lists) > 1:
            # Each list's publications and summary under its name,
            # since both summaries would otherwise read the same.
            log.line()
            console.write(Text(str(path), style="bold"), log)
        sites.append(
            publish(
                listed,
                site_dir,
                suggestions,
                split,
                images,
                comments,
                offline,
                archive,
                listed=listed,
                whole=True,
                into=into,
                hosted_media=hosted_media,
                embed_assets=embed_assets,
                source_brackets=source_brackets,
                hosts=hosts,
                committed=from_committed,
            )
        )
    if before is not None:
        (site,) = sites
        failed = [f.publication for f in site.failed]
        commit_pull(repo, site, before, log)
        if failed_list is not None:
            failed_list.write_text("".join(f"{label(publication)}\n" for publication in failed))
    publication_outcome(*sites, deploying=from_committed)


def committed(publications: Path, outdir: Path) -> bool:
    """Whether this is the committed list built into the committed site.

    Only then are the drafts built as well:
    a different list or a different site is a build of that, and of nothing else.
    By where they are, so `-o site` is the same build as leaving it out.
    """
    return publications.resolve() == PUBLICATIONS.resolve() and outdir.resolve() == SITE.resolve()


@app.command(name="one", no_args_is_help=True)
def build_one_publication(
    doc: Annotated[
        str,
        Argument(
            metavar="DOC",
            help="a Google Doc URL (including its `?tab=` id), an id, saved Docs API JSON,"
            " or a publication's `name` in `publications.toml` or `drafts/publications.toml`",
        ),
    ],
    publications: Annotated[
        Path | None,
        Option(
            "-p",
            "--publications",
            help="the only list a name is looked up in; without it, `publications.toml`,"
            " then `drafts/publications.toml`",
        ),
    ] = None,
    outdir: Annotated[
        Path | None,
        Option(
            "-o",
            "--outdir",
            help="where the site is written; `site/` is the committed one,"
            " and `drafts/site/` for a name found in the drafts' list",
        ),
    ] = None,
    suggestions: Suggested = Suggestions.REJECTED,
    split: Split = False,
    hosted_media: HostedMedia = True,
    embed_assets: EmbedAssets = False,
    source_brackets: SourceBrackets = False,
    images: Images = True,
    archive: Archive = True,
    comments: Comments = True,
) -> None:
    """Build one document, before it is on the list or instead of it.

    Named by its entry, it is checked against that entry as `all` checks it.
    Otherwise the publication has no entry, so there is nothing saying what it should be called
    and nothing to hold it up against: what the document says, it publishes as.

    A name is looked up in `publications.toml`,
    then in `drafts/publications.toml` if `drafts/` is there;
    one found in the drafts' list is built with that list, into `drafts/site/`.
    `-p` names the one list to look in, and `-o` the site, whichever list it is.
    """
    try:
        lists = [publications] if publications else default_lists()
        found = next(
            (path for path in lists if listed_publication(doc, path).name is not None), lists[0]
        )
        publication = listed_publication(doc, found)
        if outdir is None:
            outdir = DRAFTS / SITE if found != lists[0] else SITE
        # The whole list, since what is hosted is every `automated` publication there is,
        # and one publication built is not the others taken off the host.
        listed = load_publications(found) if found.exists() else []
        hosts = load_hosts(found)
    except (OSError, ValueError) as e:
        raise BadParameter(str(e), param_hint="DOC") from e
    site = publish(
        [publication],
        outdir,
        suggestions,
        split,
        images,
        comments,
        archive=archive,
        listed=listed,
        hosted_media=hosted_media,
        embed_assets=embed_assets,
        source_brackets=source_brackets,
        hosts=hosts,
    )
    publication_outcome(site)


@app.command(no_args_is_help=True)
def add(
    url: Annotated[
        str,
        Argument(metavar="URL", help="a Google Doc URL, including the `?tab=` id to publish"),
    ],
    publications: Annotated[
        Path,
        Option(
            "-p",
            "--publications",
            help="the list to append to; `publications.toml` for the public one",
        ),
    ] = DRAFTS / PUBLICATIONS,
) -> None:
    """Append a document to the drafts' list, `drafts/publications.toml`, as a draft.

    `name` and `tab` have to be right, and copying two titles out of Drive by hand
    is the step that gets them wrong, so they are read off the document rather than typed.

    The drafts' list by default, because the two mistakes are not alike:
    a draft added there by mistake stays private,
    while one added to `publications.toml` is public once pushed,
    on the Pages site and in this repository's history even once it is taken off again.
    So with no clone of `eta-drafts` in `drafts/` it is refused, not added to the public list:
    `-p publications.toml` is how to add there, on purpose.
    """
    if publications.resolve() == (DRAFTS / PUBLICATIONS).resolve() and not publications.exists():
        if DRAFTS.is_dir():
            missing = f"`{DRAFTS}/` is there but `{publications}` is not"
        else:
            missing = f"no `{DRAFTS}/`"
        raise BadParameter(
            f"{missing}: clone `eta-drafts` as `{DRAFTS}/`, "
            f"or pass `-p {PUBLICATIONS}` to add it to the public list",
            param_hint="'-p' / '--publications'",
        )
    try:
        added = add_publication(url, publications)
    except (OSError, ValueError, LookupError, RuntimeError) as e:
        # `LookupError` and `RuntimeError` are `TabNotFound` and `FetchFailed`,
        # which only this command can raise: a fetch that fails inside
        # `build_site` is one publication's failure there.
        # `TabNotFound` carries the list of tabs to pick from, which is the
        # answer to a URL pasted without its `?tab=` id.
        raise BadParameter(str(e), param_hint="URL") from e
    # On stderr, like everything else these commands say.
    # What `add` produces is the line it wrote into the list;
    # saying that it wrote it is commentary on having done so,
    # and stdout is left for something a caller would want to read.
    log = console.for_stream()
    console.write(console.added(publications, added.name or "", added.tab or "", log), log)


class PublishedAs(StrEnum):
    """How a draft is out once it is published: every `Published` but `draft`."""

    AUTOMATED = Published.AUTOMATED.value
    MANUAL = Published.MANUAL.value


@app.command(name="publish")
def publish_listed_draft(
    draft: Annotated[
        str,
        Argument(
            metavar="DRAFT",
            help="a draft's `name` in `drafts/publications.toml`, or its Google Doc URL",
        ),
    ],
    published: Annotated[
        PublishedAs,
        Option(
            "--as",
            help="`automated` when the live page is its pasted `report.html`,"
            " `manual` when it is a page built by hand",
        ),
    ] = PublishedAs.AUTOMATED,
    commit: Annotated[
        bool,
        Option(
            "--commit",
            help="commit what it changed, in `drafts/`, and then here; it never pushes",
        ),
    ] = False,
) -> None:
    """Move a draft from `drafts/publications.toml` into `publications.toml`, and rebuild it there.

    Its entry moves whole, `published` set to `--as`,
    `automated` unless it says `manual`, since new publications should be automated,
    and what its last build saved beside it goes from `drafts/site/` to `site/`,
    so the public list builds it offline as it did the drafts.

    Then it is built from its document into `site/`, as `all` builds it, and nothing else is.

    Both repositories are left to commit, `drafts/` first,
    since `scripts/drafts-commit.sh head`, making this one's drafts commit,
    needs `drafts/` committed.
    `--commit` makes both commits, on whichever branches are checked out, with their hooks:
    of the entry and the directory that left `drafts/`,
    then of the entry and the publication's directories here,
    and of nothing else, whatever else is changed or staged.
    It is refused before anything moves if any of those has uncommitted changes.
    If the build fails, nothing is committed.
    """
    promote(draft, Published(published), commit=commit)


EVERY = "all"
"""What `suggest` is given for every listed publication, as `eta-publish all` builds them all."""


def default_lists() -> list[Path]:
    """The lists `suggest` reads without `-p`: the public one, and the drafts' where cloned."""
    return [PUBLICATIONS, *([DRAFTS / PUBLICATIONS] if DRAFTS.is_dir() else [])]


def listed_names() -> list[tuple[str, Path]]:
    """Each listed publication's name, with the list it is in, for help and completion.

    A list that cannot be read is left out rather than failing:
    this is read to say what could be typed, and a run given one says what is wrong with it.
    """
    names: list[tuple[str, Path]] = []
    for path in default_lists():
        with suppress(OSError, ValueError):
            names += [(p.name, path) for p in load_publications(path) if bool(p.name)]
    return names


def complete_doc(incomplete: str) -> list[tuple[str, str]]:
    """What `DOC` can be, for the shell to complete: `all`, then each listed name."""
    offered = [(EVERY, "every listed publication")]
    offered += [(name, str(path)) for name, path in listed_names()]
    wanted = incomplete.casefold()
    return [(name, about) for name, about in offered if name.casefold().startswith(wanted)]


class NamingPublications(TyperCommand):
    """A command whose help ends with the publications it can be given by name.

    Read when the help is shown, so the help says what the lists say now,
    not what they said when this was written.
    """

    @override
    def format_help(self, ctx: Context, formatter: HelpFormatter) -> None:
        super().format_help(ctx, formatter)
        out = console.for_stream(sys.stdout)
        grid = Table.grid(padding=(0, 2))
        grid.add_column(style="bold cyan", no_wrap=True)
        grid.add_column(style="dim")
        grid.add_row(EVERY, "every publication below")
        for name, path in listed_names():
            grid.add_row(name, str(path))
        panel = Panel(
            grid, title="Publications", title_align="left", border_style="dim", expand=False
        )
        console.write(panel, out)


@app.command(no_args_is_help=True, cls=NamingPublications)
def suggest(
    doc: Annotated[
        str,
        Argument(
            metavar="DOC",
            help=f"`{EVERY}` for every listed publication, a publication's `name` in a list,"
            " or a Google Doc URL (including its `?tab=` id)",
            autocompletion=complete_doc,
        ),
    ],
    publications: Annotated[
        list[Path] | None,
        Option(
            "-p",
            "--publications",
            help="a list to read, more than once for more;"
            " `publications.toml` and `drafts/publications.toml` without one",
        ),
    ] = None,
    apply: Annotated[
        bool,
        Option("--apply", help="write it into the documents; without it, only say what it would"),
    ] = False,
    overlap: Annotated[
        Overlap,
        Option(
            "--overlap",
            help="a fix whose suggestion would overlap or touch someone else's open suggestion:"
            " suggested anyway, commented on with the fix written out, or skipped",
        ),
    ] = Overlap.COMMENT,
) -> None:
    """Turn each publication's warnings into suggestions and comments in its document.

    Given `all`, every publication in the lists; given a name or a URL, that one document.
    Never every publication unasked, since that is a run over every document there is.

    A warning whose fix is known becomes a suggested edit where it is about,
    one only a person can fix becomes a comment there,
    and one about no place in the document stays in the build's report.
    A fix that would overlap someone else's open suggestion is a comment too,
    with the fix written out, unless `--overlap` says to suggest it anyway or skip it.
    Signed by the service account `eta-publish-ci`, which needs each document shared with it
    as a Commenter; see `suggest.py` for how a second run knows its own threads again.

    Only says what it would do unless `--apply` is given: this writes into documents
    everyone works in, so writing is asked for each time, not assumed.
    """
    lists = publications or default_lists()
    every = doc == EVERY
    try:
        chosen = suggested_publications(None if every else doc, lists)
    except (OSError, ValueError) as e:
        hint = "'-p' / '--publications'" if every else "DOC"
        raise BadParameter(str(e), param_hint=hint) from e
    try:
        api = DocsApi() if chosen else None
    except FetchFailed as e:
        raise BadParameter(str(e), param_hint="credentials") from e
    log = console.for_stream()
    saved = {
        **saved_responses(DRAFTS / SITE / UNPUBLISHED_DIR),
        **saved_responses(SITE / UNPUBLISHED_DIR),
    }
    outcomes = []
    for publication in chosen:
        assert api is not None
        outcome = suggest_one(
            api, publication, saved_for(publication, saved), apply, overlap=overlap
        )
        write_outcome(outcome, apply, log)
        outcomes.append(outcome)
    console.write(tally(outcomes, apply), log)
    if any(outcome.error for outcome in outcomes):
        raise Exit(code=1)


def suggested_publications(doc: str | None, lists: list[Path]) -> list[Publication]:
    """The publications `suggest` is about: the one `doc` names, or every one in `lists`.

    A name is looked up in each list in turn, as `one` looks it up;
    anything else is a document named on the command line, with nothing to check it against.
    """
    if doc is None:
        return [publication for path in lists for publication in load_publications(path)]
    for path in lists:
        publication = listed_publication(doc, path)
        if publication.name is not None:
            return [publication]
    return [Publication(url=doc)]


@app.command()
def logo() -> None:
    """Write `assets/logo.svg` from `assets/logo.src.svg`, minified by `svgo`.

    Every build does this first anyway; this is for an edit to the logo on its own.
    """
    log = console.for_stream()
    changed = write_logo()
    console.write(Text(f"{'wrote' if changed else 'unchanged:'} {LOGO.relative_to(ROOT)}"), log)


@app.command(name="fonts")
def download_fonts() -> None:
    """Download the fonts the publications are set in into the cache, any not there yet.

    Every build without `--offline` does this first anyway;
    this is for a machine about to build offline, which downloads nothing,
    as `scripts/drafts-commit.sh` does before building the drafts.
    """
    log = console.for_stream()
    try:
        directory = fonts()
    except (FontDownloadFailed, FontMismatch) as e:
        console.write(console.failed("fonts", str(e)), log)
        raise Exit(code=1) from e
    console.write(Text(f"fonts in {directory}"), log)


def main() -> None:
    # One `Ctrl+C` stops the run, says what it was doing, and cleans up after
    # it: see `console.stopped` for why that is a handler and not an `except`.
    signal.signal(signal.SIGINT, lambda _signal, _frame: console.stopped())
    try:
        app()
    except KeyboardInterrupt as interrupted:
        # Raised rather than signalled, by something that knew more about what
        # it was waiting on: the archive, asked from this thread.
        console.stopped(str(interrupted))


if __name__ == "__main__":
    main()
