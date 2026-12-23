"""Publish a draft: put it in the public list, and rebuild it there.

`eta-publish publish` is the command, and `docs/drafts.md` says where it fits.
`site.publish_draft` copies the draft's entry and what was saved for it,
and this builds it from its document, as `eta-publish all` would,
then says what is left to commit, or with `--commit` commits it.
Nothing changes in `drafts/`: the drafts commit for that commit takes the draft out there,
which `scripts/drafts-commit.sh` makes, so merging the commit is all it takes to publish.
"""

import shlex
from functools import partial
from pathlib import Path
from subprocess import CalledProcessError

from rich.console import Console
from rich.text import Text
from typer import BadParameter, Exit

from . import console
from .naming import PUBLISHED_DIR, UNPUBLISHED_DIR
from .nodes import Shown
from .publish import Suggestions, publication_outcome, publish
from .pull import changed_files, commit_only, differing, git, repo_env
from .site import (
    DRAFTS,
    HERE,
    PUBLICATIONS,
    SITE,
    Built,
    Hosts,
    Promoted,
    Publication,
    Published,
    Site,
    load_hosts,
    load_publications,
    publish_draft,
)


def promote(draft: str, published: Published, *, commit: bool) -> None:
    """Put `draft` in the public list as `published`, rebuild it, commit that if `commit`,
    and say what is left to do.

    Said as each is done, so what was done is on screen whatever stops the rest.
    Refused, with nothing changed, as a bad argument.
    Exits non-zero if it did not build, and then commits nothing, or if its commit was not made.
    Another publication's live page missing a picture on this machine, which a build also says,
    exits non-zero too, but does not stop the commit: the pictures are not in it.
    """
    env = repo_env()
    try:
        # Read first, so a list with no `[site]` to build for is refused before anything changes.
        hosts = load_hosts(PUBLICATIONS)
        promoted = publish_draft(
            draft, published, check=partial(refuse_uncommitted, env) if commit else None
        )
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
    before = differing(HERE, env)
    log.line()
    try:
        site = rebuild(entry, hosts)
    except Exit:
        # Its path is another publication's, which the build has said.
        not_built(promoted, log)
        raise
    log.line()
    if not site.built or any(failed.publication == entry for failed in site.failed):
        # The second is one that built, but whose live page links a file that is not there.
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
    also = [
        path
        for path, held in differing(HERE, env).items()
        if before.get(path, "") != held and not any(path.is_relative_to(p) for p in here)
    ]
    made = commit and commit_here(env, promoted, built, here, log)
    if not commit:
        commit_step("commit in {}: ", HERE, here, log)
        console.write(
            console.note("{} would have made the commit", Shown("--commit"), console=log), log
        )
    if made or not commit:
        still_a_draft(log)
    if also:
        commit_step("the rebuild changed other files in {}, to commit apart: ", HERE, also, log)
    if commit and not made:
        raise Exit(code=1)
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


def refuse_uncommitted(env: dict[str, str], promoted: Promoted) -> None:
    """Refuse to commit over changes not committed yet, which the commit would take in with its own.

    Whether staged, not staged, or untracked.
    A draft with nothing saved has no path until it is built, so here only the list is checked:
    the build takes no path another publication has.
    """
    here = [PUBLICATIONS]
    if promoted.saved is not None:
        path = promoted.saved[1].relative_to(SITE / UNPUBLISHED_DIR)
        here += [SITE / half / path for half in (UNPUBLISHED_DIR, PUBLISHED_DIR)]
    status = git(
        HERE,
        env,
        "status",
        "--porcelain",
        "--no-renames",
        "--untracked-files=all",
        "-z",
        "--",
        *map(str, here),
    ).stdout
    # Each entry is two letters of status, a space, and a path from the top of the repository.
    found = [f"`{entry[3:]}`" for entry in status.split("\0") if entry]
    if found:
        raise ValueError(
            f"`--commit` would commit changes that were there already: {', '.join(found)}; "
            "commit or stash them first, or leave `--commit` out"
        )


def commit_here(
    env: dict[str, str], promoted: Promoted, built: Built, here: list[Path], log: Console
) -> bool:
    """Commit the publication, and say what is left if a hook refuses it: whether it was made."""
    name = promoted.publication.name
    message = (
        f"Publish {name}, at `{built.path}`\n\n"
        f"`eta-publish publish` copied its entry from `{DRAFTS / PUBLICATIONS}`,\n"
        f"as `{promoted.publication.published}`, and rebuilt it from its document.\n"
    )
    try:
        made = commit_only(HERE, env, changed_files(HERE, env, here), message)
    except CalledProcessError as e:
        console.write(console.failed("not committed", str(e.stderr).strip()), log)
        command = shlex.join(["git", "commit", "--", *map(str, here)])
        # The command and not only the paths,
        # since a bare `git commit` takes all else that is staged.
        console.write(
            console.note(
                "it is staged: once what is wrong is fixed, commit only it with {}",
                Shown(command),
                console=log,
            ),
            log,
        )
        return False
    console.write(Text(f"committed: {made}"), log)
    console.write(
        console.note(
            "it is not pushed: merging it into {} publishes it", Shown("main"), console=log
        ),
        log,
    )
    return True


def still_a_draft(log: Console) -> None:
    """Say when the draft leaves `drafts/`, since nothing here takes it out."""
    console.write(
        console.note(
            "it is in {} until the commit's drafts commit takes it out, "
            "which CI makes once it is pushed, or {} makes here",
            Shown(f"{DRAFTS}/"),
            Shown("scripts/drafts-commit.sh head"),
            console=log,
        ),
        log,
    )


def not_built(promoted: Promoted, log: Console) -> None:
    """Say what is left when the draft is in the public list and then did not build."""
    console.write(
        console.warning(
            "listed, but its build failed, so nothing is committed: "
            "once what is wrong is fixed, rebuild it with {}",
            Shown(f'uv run eta-publish one "{promoted.publication.name}"'),
            console=log,
        ),
        log,
    )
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
