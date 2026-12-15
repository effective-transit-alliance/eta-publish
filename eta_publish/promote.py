"""Publish a draft: move it into the public list, and rebuild it there.

`eta-publish publish` is the command, and `docs/drafts.md` says where it fits.
`site.publish_draft` moves the draft's entry and what was saved for it,
and this builds it from its document, as `eta-publish all` would,
then says which commits are left to make: one in `drafts/`, then one here.
"""

from pathlib import Path

from rich.console import Console
from typer import BadParameter, Exit

from . import console
from .naming import PUBLISHED_DIR, UNPUBLISHED_DIR
from .nodes import Shown
from .publish import Suggestions, publication_outcome, publish
from .pull import differing, git_env
from .site import (
    DRAFTS,
    PUBLICATIONS,
    SITE,
    Hosts,
    Promoted,
    Publication,
    Published,
    Site,
    load_hosts,
    load_publications,
    publish_draft,
)

HERE = Path()
"""This repository, as the commands run from its top."""


def promote(draft: str, published: Published) -> None:
    """Move `draft` into the public list as `published`, rebuild it, and say what is left to do.

    Said as each is done, so what was done is on screen whatever stops the rest.
    Refused, with nothing moved, as a bad argument.
    Exits non-zero if it did not build.
    """
    try:
        # Read first, so a list with no `[site]` to build for is refused before the move.
        hosts = load_hosts(PUBLICATIONS)
        promoted = publish_draft(draft, published)
    except (OSError, ValueError) as e:
        raise BadParameter(str(e), param_hint="DRAFT") from e
    log = console.for_stream()
    entry = promoted.publication
    console.write(
        console.promoted(
            DRAFTS / PUBLICATIONS,
            PUBLICATIONS,
            entry.name or "",
            entry.tab or "",
            str(entry.published),
            promoted.saved,
            log,
        ),
        log,
    )
    before = differing(HERE, git_env())
    log.line()
    try:
        site = rebuild(entry, hosts)
    except Exit:
        # Its path is another publication's, which the build has said.
        not_built(promoted, log)
        raise
    log.line()
    if not site.built:
        not_built(promoted, log)
        publication_outcome(site)
        return
    [built] = site.built
    here = [
        PUBLICATIONS,
        *(
            directory
            for half in (UNPUBLISHED_DIR, PUBLISHED_DIR)
            if (directory := SITE / half / built.path).is_dir()
        ),
    ]
    commit_step("commit in {} first: ", DRAFTS, drafts_paths(promoted), log)
    commit_step("then commit in {}: ", HERE, here, log)
    also = [
        path
        for path, held in differing(HERE, git_env()).items()
        if before.get(path, "") != held and not any(path.is_relative_to(p) for p in here)
    ]
    if also:
        commit_step("the rebuild changed other files in {}, to commit apart: ", HERE, also, log)
    publication_outcome(site)


def rebuild(publication: Publication, hosts: Hosts) -> Site:
    """Build `publication`, and no other, into the public site, as `all` builds it there.

    Only its own document is fetched, so no other document's changes come in.
    """
    listed = load_publications(PUBLICATIONS)
    return publish(
        [publication],
        SITE,
        Suggestions.REJECTED,
        split=False,
        images=True,
        comments=True,
        listed=listed,
        beside=[other for other in listed if other != publication],
        hosts=hosts,
    )


def drafts_paths(promoted: Promoted) -> list[Path]:
    """What publishing changed in `drafts/`: the list, and the directory moved out of it."""
    moved = [] if promoted.saved is None else [promoted.saved[0].relative_to(DRAFTS)]
    return [PUBLICATIONS, *moved]


def not_built(promoted: Promoted, log: Console) -> None:
    """Say what is left when the draft moved and then did not build."""
    console.write(
        console.warning(
            "moved, but not rebuilt: once what is wrong is fixed, rebuild it with {}",
            Shown(f'uv run eta-publish one "{promoted.publication.name}"'),
            console=log,
        ),
        log,
    )
    commit_step("then commit in {}: ", DRAFTS, drafts_paths(promoted), log)
    console.write(
        console.note(
            "then commit here: {}, and its directories in {} and {}",
            Shown(str(PUBLICATIONS)),
            Shown(f"{SITE / UNPUBLISHED_DIR}/"),
            Shown(f"{SITE / PUBLISHED_DIR}/"),
            console=log,
        ),
        log,
    )


def commit_step(said: str, repo: Path, paths: list[Path], log: Console) -> None:
    """Say that `paths` in `repo` are to be committed, where the `{}` in `said` names it."""
    named = "this repository" if repo == HERE else Shown(f"{repo}/")
    console.write(
        console.note(
            said + ", ".join("{}" for _ in paths),
            named,
            *(Shown(str(path)) for path in paths),
            console=log,
        ),
        log,
    )
