"""What a build of the drafts site was built from, which every page of it says.

A preview is looked at to see what a change to this code does,
so it says which change: the `eta-publish` commit, the branch,
and the pull request the branch is open in.
`main` has no pull request of its own, so it says the last one merged into it.

Said only on the drafts site, which is built for each deploy and never committed:
in the drafts commits' `site/`, each commit would change every page.
See `docs/drafts.md`.
"""

import os
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote

lazy from requests import RequestException, Session

from .console import for_stream, warning, write
from .emit.html import Piece, joined, tag
from .format import ROOT
from .json_values import json_int, json_list, json_object, json_str
from .naming import REPOSITORY

SHORT_COMMIT = 7
"""How many hex digits of a commit are shown, as `git`'s own abbreviation,
which a local preview's address carries too."""

GITHUB = "https://github.com/"

API = f"https://api.github.com/repos/{REPOSITORY.removeprefix(GITHUB)}"
"""This repository in GitHub's REST API, which anyone can read, since it is public."""

OWNER = REPOSITORY.removeprefix(GITHUB).partition("/")[0]
"""Whose branches this repository's are, as the API names a pull request's head."""

TOKEN = "GITHUB_TOKEN"
"""Where a deploy finds a token to ask the API with, if it has one.

Without one, GitHub allows 60 requests an hour from an address,
which a runner shares with everyone else's runs on it."""

TIMEOUT = 30
"""Seconds to wait on the API, which answers these in well under one."""

PULL_TITLE = "built-pull-title"
"""The `id` of the pull request's title, which its link is described by:
one to a page, since a page says what it was built from once."""

COMMITS_PAGE = 100
"""How many commits back from the one built the last merge is looked for: the API's largest page.
On `main`, every commit along first parents is a merge, so the first is."""


@dataclass(frozen=True)
class PullRequest:
    """A pull request in this repository."""

    number: int
    title: str
    url: str
    """Its page on GitHub."""


@dataclass(frozen=True)
class Provenance:
    """What one build of the drafts site was built from."""

    commit: str
    """The `eta-publish` commit, in full."""

    short: str
    """The commit as `git` abbreviates it, to `SHORT_COMMIT` digits unless that is ambiguous."""

    committed: datetime
    """When the commit was made, its committer date, in UTC:
    not its author date, which a rebase or an amend keeps,
    though the commit built is the one made then."""

    branch: str
    """The branch it was built for, or nothing when a working copy is on none."""

    edited: bool = False
    """Whether a working copy built it with uncommitted edits to tracked files,
    so the pages are of more than the commit."""

    on_github: bool = False
    """Whether the commit is known to be on GitHub, to link it there:
    a deploy's is, since it was pushed; a working copy's may never have been."""

    pull: PullRequest | None = None
    """The pull request the branch is open in, or on `main`, the last one merged into it."""

    @property
    def shown(self) -> str:
        """The commit as the pages show it, and a local preview's address names it:
        abbreviated, then `-dirty` when a working copy built it with uncommitted edits."""
        return f"{self.short}-dirty" if self.edited else self.short


def _git(*args: str) -> str:
    """What `git` prints in this repository, trimmed."""
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def _committed() -> datetime:
    """When the commit checked out was made: see `Provenance.committed`."""
    return datetime.fromtimestamp(int(_git("log", "-1", "--format=%ct", "HEAD")), UTC)


def local() -> Provenance:
    """What a working copy's build is built from: its commit and branch,
    and whether a tracked file has uncommitted edits.

    Untracked files are not counted: a checkout always has some, and the build reads none.
    No pull request, which is looked up only for a deploy:
    a local build needs no network beyond the documents',
    and its commit is often not pushed yet.
    """
    branch = subprocess.run(
        ["git", "symbolic-ref", "--quiet", "--short", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return Provenance(
        commit=_git("rev-parse", "HEAD"),
        short=_git("rev-parse", f"--short={SHORT_COMMIT}", "HEAD"),
        committed=_committed(),
        branch=branch.stdout.strip() if branch.returncode == 0 else "",
        edited=bool(_git("status", "--porcelain", "--untracked-files=no")),
    )


def deployed(branch: str, main: str) -> Provenance:
    """What a deploy for `branch` is built from: the commit checked out, which is pushed,
    and the pull request `branch` is open in, or, for `main`, the last one merged into it.

    A pull request the API cannot say is left out, with a warning,
    rather than failing the deploy: the pages are the same without it.
    """
    commit = _git("rev-parse", "HEAD")
    session = Session()
    token = os.environ.get(TOKEN, "")
    if token:
        session.headers["Authorization"] = f"Bearer {token}"
    session.headers["Accept"] = "application/vnd.github+json"
    session.headers["X-GitHub-Api-Version"] = "2022-11-28"
    try:
        pull = last_merged(session, commit) if branch == main else open_in(session, branch)
    except (RequestException, ValueError) as e:
        said = warning("no pull request on the pages, since GitHub's API failed: {}", str(e))
        write(said, for_stream())
        pull = None
    return Provenance(
        commit=commit,
        short=_git("rev-parse", f"--short={SHORT_COMMIT}", "HEAD"),
        committed=_committed(),
        branch=branch,
        on_github=True,
        pull=pull,
    )


def _get(http: Session, path: str, params: dict[str, str | int]) -> list[object]:
    """The JSON array the API answers `path` with."""
    response = http.get(f"{API}/{path}", params=params, timeout=TIMEOUT)
    response.raise_for_status()
    return json_list(response.json())


def _pull(value: object) -> PullRequest:
    fields = json_object(value)
    return PullRequest(
        number=json_int(fields.get("number")),
        title=json_str(fields.get("title")),
        url=json_str(fields.get("html_url")),
    )


def open_in(http: Session, branch: str) -> PullRequest | None:
    """The pull request open from `branch`; of several, the newest, as the API lists them."""
    found = _get(http, "pulls", {"head": f"{OWNER}:{branch}", "state": "open"})
    return _pull(found[0]) if found else None


def last_merged(http: Session, commit: str) -> PullRequest | None:
    """The pull request merged last into the branch at `commit`, as of `commit`.

    The nearest merge along first parents, which is how a branch's own history runs,
    and the pull request it merged, whose `merge_commit_sha` it is:
    the API also lists, for a merge, pull requests that merely contain it.
    None when there is no merge among the `COMMITS_PAGE` commits before it.
    """
    listed = _get(http, "commits", {"sha": commit, "per_page": COMMITS_PAGE})
    parents: dict[str, list[str]] = {}
    for item in listed:
        fields = json_object(item)
        parents[json_str(fields.get("sha"))] = [
            json_str(json_object(p).get("sha")) for p in json_list(fields.get("parents"))
        ]
    at = commit
    while at in parents and len(parents[at]) < 2:
        at = parents[at][0] if parents[at] else ""
    if at not in parents:
        return None
    for item in _get(http, f"commits/{at}/pulls", {}):
        if json_object(item).get("merge_commit_sha") == at:
            return _pull(item)
    return None


def says(built: Provenance) -> Piece:
    """What a page of the drafts site says it was built from, in one short line:

        main 2026-12-05 11:31 PM 693eeaf #113
        preview-build-info 2026-12-06 14:30 1a2b3c4 #115
        preview-build-info 2026-12-06 04:30 UTC 1a2b3c4-dirty

    The branch, then when the `eta-publish` commit was made, then the commit,
    then the pull request the branch is open in,
    or on `main`, the last one merged into it, each linked on GitHub.
    A working copy's branch and commit are not linked, since they may never have been pushed.
    Its pieces are spaced apart by `built.css`, with a space between each for a screen reader.

    The date and time are the commit's in UTC, since the pages are built before anyone reads them,
    wherever they are; `local-time.js` shows them in the reader's own time zone instead,
    the time as 12 or 24 hours as the reader's locale has it.

    The pull request is only its number, which leaves the line short enough
    for the banner's corner; its title is a tooltip, `built-tip`,
    shown by `built.css` on hover and keyboard focus, and by `built.js` on a long press,
    and the link's description, so a screen reader says it.
    """
    branch: Piece = tag.code[built.branch]
    commit: Piece = tag.code[built.shown]
    if built.on_github:
        branch = tag.a(href=f"{REPOSITORY}/tree/{quote(built.branch)}")[branch]
        commit = tag.a(href=f"{REPOSITORY}/commit/{built.commit}")[commit]
    parts: list[Piece] = [branch] if built.branch else []
    committed = built.committed.astimezone(UTC)
    parts.append(
        tag.time(datetime=f"{committed:%Y-%m-%dT%H:%M:%SZ}", data_local="iso")[
            f"{committed:%Y-%m-%d %H:%M} UTC"
        ]
    )
    parts.append(commit)
    if built.pull is not None:
        parts.append(
            tag.span(class_="built-pull")[
                tag.a(href=built.pull.url, aria_describedby=PULL_TITLE)[f"#{built.pull.number}"],
                tag.span(id=PULL_TITLE, class_="built-tip", role="tooltip")[built.pull.title],
            ]
        )
    return joined(" ", parts)
