"""Publish a draft: move it into the public list, and rebuild it there.

`eta-publish publish` is the command, and `docs/drafts.md` says where it fits.
`site.publish_draft` moves the draft's entry and what was saved for it,
and this builds it from its document, as `eta-publish all` would,
then says which commits are left to make, one in `drafts/`, then one here,
or with `--commit` makes them, and says how to push them.
In that order because `scripts/drafts-commit.sh head`, making this repository's drafts commit,
refuses a `drafts/` with changes not committed.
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

HERE = Path()
"""This repository, as the commands run from its top."""


def promote(draft: str, published: Published, *, commit: bool) -> None:
    """Move `draft` into the public list as `published`, rebuild it, commit both repositories
    if `commit`, and say what is left to do.

    Said as each is done, so what was done is on screen whatever stops the rest.
    Refused, with nothing moved, as a bad argument.
    Exits non-zero if it did not build, and then commits nothing, or if a commit was not made.
    Another publication's live page missing a picture on this machine, which a build also says,
    exits non-zero too, but stops no commit: the pictures are in neither.
    """
    env = repo_env()
    try:
        # Read first, so a list with no `[site]` to build for is refused before the move.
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
    made = commit and commit_both(env, promoted, built, here, log)
    if not commit:
        steps_left(promoted, here, log)
        console.write(
            console.note("{} would have made both commits", Shown("--commit"), console=log), log
        )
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
    """Refuse to commit over changes not committed yet, which the commits would take in with theirs.

    Whether staged, not staged, or untracked.
    A draft with nothing saved has no path until it is built, so here only the list is checked:
    the build takes no path another publication has.
    """
    here = [PUBLICATIONS]
    if promoted.saved is not None:
        path = promoted.saved[1].relative_to(SITE / UNPUBLISHED_DIR)
        here += [SITE / half / path for half in (UNPUBLISHED_DIR, PUBLISHED_DIR)]
    for repo, paths in ((DRAFTS, drafts_paths(promoted)), (HERE, here)):
        status = git(
            repo,
            env,
            "status",
            "--porcelain",
            "--no-renames",
            "--untracked-files=all",
            "-z",
            "--",
            *map(str, paths),
        ).stdout
        # Each entry is two letters of status, a space, and a path from the top of the repository.
        found = [f"`{repo / entry[3:]}`" for entry in status.split("\0") if entry]
        if found:
            raise ValueError(
                f"`--commit` would commit changes that were there already: {', '.join(found)}; "
                "commit or stash them first, or leave `--commit` out"
            )


def commit_both(
    env: dict[str, str], promoted: Promoted, built: Built, here: list[Path], log: Console
) -> bool:
    """Commit in `drafts/`, then here, and say what is left: whether both were made.

    The second is not tried without the first.
    """
    name = promoted.publication.name
    published = promoted.publication.published
    moved = "its entry" if promoted.saved is None else "its entry, and what its last build saved,"
    drafts_message = (
        f"Take out {name}, published at `{built.path}`\n\n"
        f"`eta-publish publish` moved {moved}\n"
        f"to `eta-publish`'s `{PUBLICATIONS}`, as `{published}`.\n"
    )
    here_message = (
        f"Publish {name}, at `{built.path}`\n\n"
        f"`eta-publish publish` moved its entry from `{DRAFTS / PUBLICATIONS}`,\n"
        f"as `{published}`, and rebuilt it from its document.\n"
    )
    if not commit_in(DRAFTS, env, drafts_paths(promoted), drafts_message, log):
        commit_staged(DRAFTS, drafts_paths(promoted), log)
        commit_step("then commit in {}: ", HERE, here, log)
        return False
    if not commit_in(HERE, env, here, here_message, log):
        commit_staged(HERE, here, log)
        return False
    push_steps(log)
    return True


def push_steps(log: Console) -> None:
    """Say how to push both commits, and in which order, since `--commit` pushes neither.

    `drafts/` first, or the drafts site would have it as a draft and as published, which is refused.
    Pulled before that, since CI adds commits there after every push here.
    """
    in_drafts = ["git", "-C", str(DRAFTS)]
    console.write(
        console.note(
            "neither commit is pushed; push in {} first: {}, then {}",
            Shown(f"{DRAFTS}/"),
            Shown(shlex.join([*in_drafts, "pull", "--rebase"])),
            Shown(shlex.join([*in_drafts, "push"])),
            console=log,
        ),
        log,
    )
    console.write(
        console.note("then push here, which makes it public: {}", Shown("git push"), console=log),
        log,
    )


def commit_in(
    repo: Path, env: dict[str, str], paths: list[Path], message: str, log: Console
) -> bool:
    """Commit what changed at and under `paths` in `repo`, and say so, or say why it was refused."""
    named = "this repository" if repo == HERE else f"`{repo}/`"
    try:
        made = commit_only(repo, env, changed_files(repo, env, paths), message)
    except CalledProcessError as e:
        console.write(console.failed(f"not committed in {named}", str(e.stderr).strip()), log)
        return False
    console.write(Text(f"committed in {named}: {made}"), log)
    return True


def commit_staged(repo: Path, paths: list[Path], log: Console) -> None:
    """Say how to commit what `commit_in` could not, which it left staged.

    The command and not only the paths, since a bare `git commit` takes all else that is staged.
    """
    at = [] if repo == HERE else ["-C", str(repo)]
    command = shlex.join(["git", *at, "commit", "--", *map(str, paths)])
    console.write(
        console.note(
            "it is staged: once what is wrong is fixed, commit only it with {}",
            Shown(command),
            console=log,
        ),
        log,
    )


def steps_left(promoted: Promoted, here: list[Path], log: Console) -> None:
    """Say that both commits are left, and in which order."""
    commit_step("commit in {} first: ", DRAFTS, drafts_paths(promoted), log)
    commit_step("then commit in {}: ", HERE, here, log)


def drafts_paths(promoted: Promoted) -> list[Path]:
    """What publishing changed in `drafts/`: the list, and the directory moved out of it."""
    moved = [] if promoted.saved is None else [promoted.saved[0].relative_to(DRAFTS)]
    return [PUBLICATIONS, *moved]


def not_built(promoted: Promoted, log: Console) -> None:
    """Say what is left when the draft moved and then did not build."""
    console.write(
        console.warning(
            "moved, but its build failed, so nothing is committed: "
            "once what is wrong is fixed, rebuild it with {}",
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
