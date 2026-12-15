"""Commit what a pull from the drafts' Google Docs changed in `drafts/`,
one commit for each publication and one for each other file (see `docs/drafts.md`).

`eta-publish all --drafts --commit` is the pull: it saves each draft's document,
rebuilds its files from it, and then commits here
the files of each publication that the pull changed,
each with a message naming the publication by its entry in `drafts/publications.toml`,
the files in each directory holding a response from a document with no entry, named by its path,
and each changed file in no publication's directory (the staff list), and leaves the others,
and the pin, as they are.

A publication's directories are where the build wrote it,
and any other holding a response saved from its document, before the build or after it:
where it was before its `URL:` line moved it, or where a failed build of it got to.

The build writes the rest of the site when a publication fails,
so a failed publication's directory may differ from `HEAD`'s
(it keeps the last build's files, or has none),
and what the pull changed there is put back as `HEAD` has it:
a publication that did not build gets no commit, and is tried again at the next pull.
The messages are mechanical, and end with a `Pulled-by:` trailer
so a later session can find them with `git log --grep '^Pulled-by: pull.yml$'` and reword them.

Nothing found in `drafts/` stops the pull.
A file is the pull's to commit only if the build changed it,
so what was already changed or staged in `drafts/` before it stays as it was, and uncommitted;
each commit takes only its own files, whatever else is staged.
What can't be committed is left as the build wrote it, with a warning, and the rest is committed.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from rich.console import Console
from rich.text import Text

from . import console
from .build import markdown_name
from .naming import UNPUBLISHED_DIR
from .nodes import Shown
from .site import (
    PUBLICATIONS,
    SITE,
    Built,
    Publication,
    Site,
    label,
    publication_kind,
    response_key,
    saved_directories,
)

UNPUBLISHED = SITE / UNPUBLISHED_DIR
"""Where, in `drafts/`, the build writes each publication, at its site-relative path,
which is what the published drafts site serves, so a path under it is named as the site has it."""

TRAILER = "Pulled-by: pull.yml"
"""What marks a commit as made by the daily pull."""

BOT_NAME = "github-actions[bot]"
BOT_EMAIL = "41898282+github-actions[bot]@users.noreply.github.com"
"""The bot's, as every commit CI makes is, for this machine-written one wherever it is run."""

type Saved = dict[Path, tuple[str, str]]
"""Each directory, under `UNPUBLISHED`, holding a saved response, with its document and tab."""

type UnlistedChange = Literal["removed", "added", "changed"]
"""What became of a directory of a document with no entry."""

type Differing = dict[Path, str | None]
"""Each file under `site/` that differs from `HEAD`'s, new files included,
with the id of the blob it holds, or `None` where it is gone."""


@dataclass
class Before:
    """What the commits need from `drafts/` before the build changes it."""

    saved: Saved
    """Its saved responses: the build removes the directory a publication moved away from,
    and one whose entry is gone, so only these say whose it was."""
    differing: Differing
    """What already differed from `HEAD`,
    which is not the pull's to commit unless the build changes it."""


@dataclass
class Directories:
    """Whose each directory under `UNPUBLISHED` is."""

    owners: dict[Path, Publication]
    """Each publication's directories, with the publication."""
    unlisted: dict[Path, tuple[str, str]]
    """Each other directory holding a saved response, with its document and tab:
    a publication the build had no entry for."""


@dataclass
class Changed:
    """The files a pull changed under `site/`, by whose directory each is in."""

    publications: dict[Publication, list[Path]]
    """Each publication with a file changed in its directories, with those files."""
    unlisted: dict[Path, list[Path]]
    """Each directory of a document with no entry with a file changed in it, with those files."""
    others: list[Path]
    """Each changed file in no publication's directory."""


def repo_env() -> dict[str, str]:
    """This environment without what a hook sets for `eta-publish`'s repository,
    `$GIT_DIR`, `$GIT_INDEX_FILE`, and the like,
    which would make every `git -C drafts` act on `eta-publish` instead."""
    local = set(
        subprocess.run(
            ["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True, check=True
        ).stdout.split()
    )
    return {name: value for name, value in os.environ.items() if name not in local}


def git_env() -> dict[str, str]:
    """The environment every `git` of the pull runs in: `repo_env`,
    with the bot as author and committer."""
    env = repo_env()
    for role in ("AUTHOR", "COMMITTER"):
        env[f"GIT_{role}_NAME"] = BOT_NAME
        env[f"GIT_{role}_EMAIL"] = BOT_EMAIL
    return env


def git(
    drafts: Path, env: dict[str, str], *args: str, stdin: str | None = None
) -> subprocess.CompletedProcess[str]:
    """`git -C drafts`, checked, its output kept."""
    return subprocess.run(
        ["git", "-C", str(drafts), *args],
        env=env,
        input=stdin,
        capture_output=True,
        text=True,
        check=True,
    )


def listed(output: str) -> list[Path]:
    """The paths in `git`'s `-z` output of names alone."""
    return [Path(name) for name in output.split("\0") if name]


def saved(drafts: Path) -> Saved:
    """Each directory in `drafts/` holding a saved response, as `saved_directories` reads them."""
    outdir = drafts / UNPUBLISHED
    return {
        directory.relative_to(outdir): key for directory, key in saved_directories(outdir).items()
    }


def changed_files(repo: Path, env: dict[str, str], paths: list[Path]) -> list[Path]:
    """Each file at or under `paths` that differs from `HEAD`'s, whatever is staged,
    new and removed ones included, but not what `.gitignore` leaves out."""
    named = [str(path) for path in paths]
    tracked = git(repo, env, "diff", "HEAD", "--name-only", "--no-renames", "-z", "--", *named)
    untracked = git(repo, env, "ls-files", "--others", "--exclude-standard", "-z", "--", *named)
    return sorted({*listed(tracked.stdout), *listed(untracked.stdout)})


def differing(drafts: Path, env: dict[str, str]) -> Differing:
    """Each file under `site/` whose content differs from `HEAD`'s, whatever is staged,
    but not what `.gitignore` leaves out, with what it holds."""
    paths = changed_files(drafts, env, [SITE])
    present = [path for path in paths if (drafts / path).is_file()]
    ids = (
        git(
            drafts, env, "hash-object", "--stdin-paths", stdin="".join(f"{p}\n" for p in present)
        ).stdout.split()
        if present
        else []
    )
    held = dict(zip(present, ids, strict=True))
    return {path: held.get(path) for path in paths}


def before_pull(drafts: Path) -> Before:
    """What the commits need from `drafts/` before the build: its saved responses,
    and what already differs from `HEAD`, which a pull run by hand may find there."""
    return Before(saved=saved(drafts), differing=differing(drafts, git_env()))


def directories(site: Site, *found: Saved) -> Directories:
    """Whose each directory is: each built publication's own path,
    then each directory in `found` holding a response of a publication in the build."""
    publications = [built.publication for built in site.built] + [
        failed.publication for failed in site.failed
    ]
    by_key = {response_key(publication): publication for publication in publications}
    owners = {Path(built.path): built.publication for built in site.built}
    unlisted: dict[Path, tuple[str, str]] = {}
    for each in found:
        for directory, key in each.items():
            publication = by_key.get(key)
            if publication is not None:
                owners.setdefault(directory, publication)
            else:
                unlisted.setdefault(directory, key)
    return Directories(
        owners=owners,
        unlisted={directory: key for directory, key in unlisted.items() if directory not in owners},
    )


def publication_directory(path: Path, known: Directories) -> Path | None:
    """The innermost directory holding `path` known to be a publication's, if any is."""
    if not path.is_relative_to(UNPUBLISHED):
        return None
    return next(
        (
            parent
            for parent in path.relative_to(UNPUBLISHED).parents
            if parent in known.owners or parent in known.unlisted
        ),
        None,
    )


def changed(paths: list[Path], known: Directories) -> Changed:
    """`paths`, the files the pull changed, by whose directory each is in."""
    found = Changed(publications={}, unlisted={}, others=[])
    for path in sorted(paths):
        directory = publication_directory(path, known)
        if directory is None:
            found.others.append(path)
        elif directory in known.unlisted:
            found.unlisted.setdefault(directory, []).append(path)
        else:
            found.publications.setdefault(known.owners[directory], []).append(path)
    return found


def committed_text(drafts: Path, env: dict[str, str], path: Path) -> str | None:
    """The file as `HEAD` has it, or `None` if `HEAD` has none."""
    result = subprocess.run(
        ["git", "-C", str(drafts), "show", f"HEAD:{path}"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout if result.returncode == 0 else None


def in_head(drafts: Path, env: dict[str, str], path: Path) -> bool:
    """Whether `HEAD` has anything at `path`."""
    result = subprocess.run(
        ["git", "-C", str(drafts), "cat-file", "-e", f"HEAD:{path}"],
        env=env,
        capture_output=True,
        check=False,
    )
    return result.returncode == 0


def sections(text: str) -> dict[tuple[str, int], list[str]]:
    """Each `##` heading, numbered among its repeats, with the lines under it."""
    found: dict[tuple[str, int], list[str]] = {}
    seen: dict[str, int] = {}
    lines: list[str] | None = None
    for line in text.splitlines():
        if line.startswith("## "):
            title = line.removeprefix("## ")
            seen[title] = seen.get(title, 0) + 1
            lines = found.setdefault((title, seen[title]), [])
        elif lines is not None:
            lines.append(line)
    return found


def publication_message(drafts: Path, env: dict[str, str], built: Built) -> str:
    """The commit message for a publication that built.

    The subject is `<name>: changes from its document`,
    the `name` of its entry in `drafts/publications.toml`.
    The body, when there is one, names the `##` headings in its Markdown,
    `report.md` or `statement.md`,
    of each section whose text differs from `HEAD`'s at the same path,
    counting one added or removed as changed.
    """
    lines = [f"{label(built.publication)}: changes from its document", ""]
    markdown = UNPUBLISHED / built.path / markdown_name(publication_kind(built.doc))
    old_markdown = committed_text(drafts, env, markdown)
    if old_markdown is not None:
        before = sections(old_markdown)
        new_markdown = drafts / markdown
        after = sections(new_markdown.read_text()) if new_markdown.is_file() else {}
        # In the new order, then any that were taken out.
        keys = [*after, *(key for key in before if key not in after)]
        names = list(dict.fromkeys(key[0] for key in keys if before.get(key) != after.get(key)))
        if names:
            lines += ["Sections changed: " + ", ".join(names), ""]
    lines.append(TRAILER)
    return "\n".join(lines) + "\n"


def unlisted_change(drafts: Path, env: dict[str, str], directory: Path) -> UnlistedChange:
    """What happened to a directory of a document with no entry: gone, new, or neither."""
    path = UNPUBLISHED / directory
    if not (drafts / path).is_dir():
        return "removed"
    return "changed" if in_head(drafts, env, path) else "added"


def unlisted_message(directory: Path, change: UnlistedChange, key: tuple[str, str]) -> str:
    """The commit message for a directory of a document with no entry,
    named by its path in the published drafts site.

    Not `changes from its document`: the build builds only what has an entry,
    so whatever changed it, it wasn't its document.
    Gone, it was `removed`, as the build removes one whose entry is gone;
    otherwise `added` or `changed`, by whether `HEAD` has it.
    """
    because = "as" if change == "removed" else "though"
    doc, tab = key
    tabbed = f", tab `{tab}`" if tab else ""
    return (
        f"{directory}: {change}, {because} its document has no entry\n\n"
        f"No entry in `{PUBLICATIONS}` is for its document, `{doc}`{tabbed}.\n\n"
        f"{TRAILER}\n"
    )


def other_message(path: Path) -> str:
    """The commit message for a file in no publication's directory,
    named by its path in the published drafts site,
    which is its path under `site/unpublished/` (`staff.json`)."""
    named = path.relative_to(UNPUBLISHED if path.is_relative_to(UNPUBLISHED) else SITE)
    return f"{named}: changes from the documents\n\n{TRAILER}\n"


def put_back(drafts: Path, env: dict[str, str], paths: list[Path]) -> None:
    """Put `paths` back as `HEAD` has them, removing each `HEAD` doesn't have,
    and any directory that leaves empty, but leave what is staged as it is."""
    head = listed(
        git(
            drafts, env, "ls-tree", "-r", "-z", "--name-only", "HEAD", "--", *map(str, paths)
        ).stdout
    )
    if head:
        git(drafts, env, "restore", "--source=HEAD", "--worktree", "--quiet", "--", *map(str, head))
    outdir = drafts / UNPUBLISHED
    for path in set(paths) - set(head):
        (drafts / path).unlink(missing_ok=True)
        for parent in (drafts / path).parents:
            if parent == outdir or not parent.is_relative_to(outdir) or any(parent.iterdir()):
                break
            parent.rmdir()


def staged_over(drafts: Path, env: dict[str, str], paths: list[Path]) -> dict[Path, str | None]:
    """Each of `paths` staged as something else than `HEAD` has,
    with the id of the blob staged, or `None` for a removal."""
    raw = git(
        drafts,
        env,
        "diff",
        "--cached",
        "--raw",
        "--no-abbrev",
        "--no-renames",
        "-z",
        "--",
        *map(str, paths),
    ).stdout.split("\0")
    # Each entry is `:<old mode> <new mode> <old id> <new id> <status>`, then its path.
    staged: dict[Path, str | None] = {}
    for meta, name in zip(raw[0:-1:2], raw[1::2], strict=True):
        blob = meta.split()[3]
        staged[Path(name)] = None if set(blob) == {"0"} else blob
    return staged


def commit_only(repo: Path, env: dict[str, str], paths: list[Path], message: str) -> str:
    """Commit the files `paths` as they are in the work tree, and nothing else that is staged,
    and return the commit as `<id> <subject>`.

    `git commit --only`, after `git update-index` makes the new ones known to it,
    so the user's other staged changes stay staged.
    A commit that fails, as by a hook's refusal or a merge in progress,
    raises `CalledProcessError`, and leaves `paths` staged.
    """
    named = [str(path) for path in paths]
    git(repo, env, "update-index", "--add", "--remove", "--", *named)
    git(repo, env, "commit", "--only", "--quiet", "-F", "-", "--", *named, stdin=message)
    return git(repo, env, "log", "-1", "--format=%h %s").stdout.strip()


def commit_paths(
    drafts: Path, env: dict[str, str], paths: list[Path], message: str, log: Console
) -> None:
    """Commit `paths` with `commit_only`, and say so.

    A file of `paths` that was staged is now staged as it is committed, and said so,
    with what was staged, which `git show <id>` still gives.
    A commit that fails, a hook's refusal or a merge in progress,
    leaves `paths` as the build wrote them, staged, and is warned of.
    """
    staged = staged_over(drafts, env, paths)
    subject = message.partition("\n")[0]
    try:
        made = commit_only(drafts, env, paths, message)
    except subprocess.CalledProcessError as e:
        console.write(
            console.warning(
                "not committed, and left as the pull wrote it: {} ({})",
                Shown(subject),
                (e.stderr or str(e)).strip(),
            ),
            log,
        )
        return
    console.write(Text(f"committed {made}"), log)
    for path, blob in staged.items():
        was = "its removal" if blob is None else f"blob {blob}"
        console.write(
            console.warning(
                "{} was staged as {}, which is replaced by what the pull committed",
                Shown(str(path)),
                was,
            ),
            log,
        )


def commit_pull(drafts: Path, site: Site, before: Before, log: Console) -> None:
    """Commit what the pull changed in `drafts/`:
    each publication, then each directory of a document with no entry, then each other file.

    `site` is what the build of the drafts' list, `drafts/publications.toml`, built and failed,
    and `before` what `before_pull` found before it.
    The pull changed a file that differs from `HEAD` now, unless it differed the same way before.
    Each failed publication's changed files go back to what `HEAD` has, new files removed,
    and get no commit.
    A file `.gitignore` leaves out, such as the index, is not seen.
    """
    env = git_env()
    now = differing(drafts, env)
    pulled = [
        path
        for path, held in now.items()
        if path not in before.differing or before.differing[path] != held
    ]
    known = directories(site, before.saved, saved(drafts))
    found = changed(pulled, known)
    failed = {failed.publication for failed in site.failed}
    built = {built.publication: built for built in site.built}

    commits: list[tuple[list[Path], str]] = []
    for publication, paths in found.publications.items():
        if publication in failed:
            put_back(drafts, env, paths)
            console.write(Text(f"not committed, as it failed to build: {label(publication)}"), log)
        else:
            commits.append((paths, publication_message(drafts, env, built[publication])))
    for directory, paths in found.unlisted.items():
        change = unlisted_change(drafts, env, directory)
        # A directory whose entry is gone is removed by the build, as expected;
        # one changed or added is not the pull's doing, so it is pointed out.
        if change != "removed":
            console.write(
                console.warning(
                    "committing {}, though no entry in {} is for its document, {}",
                    Shown(str(UNPUBLISHED / directory)),
                    Shown(str(PUBLICATIONS)),
                    Shown(known.unlisted[directory][0]),
                ),
                log,
            )
        commits.append((paths, unlisted_message(directory, change, known.unlisted[directory])))
    commits += [([path], other_message(path)) for path in found.others]

    if not commits:
        console.write(Text("nothing changed, so nothing to commit"), log)
        return
    for paths, message in commits:
        commit_paths(drafts, env, paths, message, log)
