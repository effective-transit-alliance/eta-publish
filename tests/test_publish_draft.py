"""`eta-publish publish`: a draft moved into the public list, and rebuilt there.

Laid out as a checkout is, with a clone of `eta-drafts` in `drafts/`, each a repository made here,
since the command works on both lists where they are.
The rebuild is the real one, but from what was saved for the draft rather than from its document.
"""

import json
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest
from docs_json import PUBLICATION_URL as URL
from paths import FIXTURE_DIR, HOSTS, SLUG
from typer.testing import CliRunner, Result

import eta_publish.promote as promoting
from eta_publish.__main__ import app
from eta_publish.archive import ARCHIVES_JSON
from eta_publish.build import IMAGES_JSON
from eta_publish.naming import UNPUBLISHED_DIR
from eta_publish.publish import Suggestions
from eta_publish.publish import publish as build
from eta_publish.site import Hosts, Publication, Published, Site, load_publications

NAME = "Digging Out of a Very Deep Hole"
SITE = f'[site]\npublished = "{HOSTS.published}"\nunpublished = "{HOSTS.unpublished}"\n'

PUBLIC = (
    f"# The public list.\n{SITE}\n"
    '[[report]]\nname = "Live"\ntab = "Tab 1"\n'
    'url = "https://docs.google.com/document/d/live/edit?tab=t.0"\npublished = "manual"\n'
)

DRAFTS = (
    f"# The drafts.\n{SITE}\n"
    "# The one about the hole, which is the 2026 rewrite.\n"
    f'[[report]]\nname = "{NAME}"\ntab = "Draft 2"\nurl = "{URL}"\n'
    '# kept with it\npublished = "draft"\nnote = "a field nothing reads"\n'
    "\n"
    '[[statement]]\nname = "Other"\ntab = "Tab 1"\n'
    'url = "https://docs.google.com/document/d/other/edit?tab=t.0"\npublished = "draft"\n'
)


IGNORED = (
    "/drafts/\n/site/**/assets/fonts/\n/site/**/*.min.*\n/site/**/*.squarespace.html\n"
    "/site/**/template.typ\n/site/unpublished/index.html\n/site/unpublished/robots.txt\n"
)
"""What each repository leaves out of what a build writes, and the clone in this one."""


def offline(
    publications: list[Publication],
    outdir: Path,
    suggestions: Suggestions,
    *,
    split: bool,
    images: bool,
    comments: bool,
    listed: list[Publication],
    beside: Sequence[Publication],
    hosts: Hosts,
) -> Site:
    """The build `publish` runs, from the saved response and with nothing asked of the network."""
    assert images
    assert comments
    return build(
        publications,
        outdir,
        suggestions,
        split,
        images=False,
        comments=False,
        offline=True,
        archive=False,
        listed=listed,
        beside=beside,
        hosts=hosts,
    )


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.rstrip()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def commit_all(repo: Path, message: str) -> None:
    git(repo, "add", "--all")
    git(repo, "commit", "--quiet", "--allow-empty", "-m", message)


def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, saved: bool = True) -> Path:
    """Both lists, and what the drafts' last build saved for the report, as a fetch writes it."""
    # A commit hook sets these for the repository being committed to,
    # and they would send every `git` here to it.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    # None of this machine's own configuration, hooks included.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "t")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "t@example.com")
    monkeypatch.setattr(promoting, "publish", offline)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "publications.toml").write_text(PUBLIC)
    (tmp_path / "drafts").mkdir()
    (tmp_path / "drafts" / "publications.toml").write_text(DRAFTS)
    built = tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG
    if saved:
        built.mkdir(parents=True)
        fixture = json.loads((FIXTURE_DIR / "doc.json").read_text())
        saved_as = {"documentId": "abc", "tabId": "t.1", "tabTitle": "Draft 2"}
        doc = {**fixture, **saved_as, "suggestions": "rejected"}
        (built / "doc.json").write_text(json.dumps(doc))
        (built / IMAGES_JSON).write_text((FIXTURE_DIR / IMAGES_JSON).read_text())
        (built / ARCHIVES_JSON).write_text("{}\n")
    for repo in (tmp_path, tmp_path / "drafts"):
        git(repo, "init", "--quiet", "-b", "main")
        (repo / ".gitignore").write_text(IGNORED)
        commit_all(repo, "Start")
    return built


def publish(*args: str) -> Result:
    return CliRunner().invoke(app, ["publish", *args])


def unchanged(tmp_path: Path) -> bool:
    return (tmp_path / "publications.toml").read_text() == PUBLIC and (
        tmp_path / "drafts" / "publications.toml"
    ).read_text() == DRAFTS


def test_publish_moves_the_entry_whole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """In its own table, with its comments and fields, and only `published` changed.

    To `automated` with no `--as`, since new publications should be automated.
    """
    checkout(tmp_path, monkeypatch)
    result = publish(NAME.upper())
    assert result.exit_code == 0, result.output

    public = (tmp_path / "publications.toml").read_text()
    assert public.startswith(PUBLIC)
    assert public.removeprefix(PUBLIC) == (
        "\n# The one about the hole, which is the 2026 rewrite.\n"
        f'[[report]]\nname = "{NAME}"\ntab = "Draft 2"\nurl = "{URL}"\n'
        '# kept with it\npublished = "automated"\nnote = "a field nothing reads"\n'
    )
    assert (tmp_path / "drafts" / "publications.toml").read_text() == (
        f"# The drafts.\n{SITE}\n"
        '[[statement]]\nname = "Other"\ntab = "Tab 1"\n'
        'url = "https://docs.google.com/document/d/other/edit?tab=t.0"\npublished = "draft"\n'
    )
    assert result.stdout == ""


def test_publish_rebuilds_the_draft_in_the_public_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What was saved for it moves, it is built there, and what is left is the two commits.

    What only another publication writes stays, as it does when `all` builds both:
    a warning's poster, which the live page of the one with the video links.
    """
    built = checkout(tmp_path, monkeypatch)
    unpublished = tmp_path / "site" / UNPUBLISHED_DIR
    poster = unpublished / "assets" / "warning-Graphic_Content.svg"
    write(poster, "<svg/>\n")
    commit_all(tmp_path, "The live one")

    result = publish(NAME)
    assert result.exit_code == 0, result.output
    assert not built.exists()
    assert (unpublished / SLUG / "doc.json").is_file()
    page = (unpublished / SLUG / "report.html").read_text()
    assert "Automatically Published" in page
    assert (tmp_path / "site" / "published" / SLUG / "report.partial.html").is_file()
    assert poster.read_text() == "<svg/>\n"
    assert git(tmp_path, "diff", "--name-only") == "publications.toml"

    moved = f"site/{UNPUBLISHED_DIR}/{SLUG}"
    assert f"commit in `drafts/` first: `publications.toml`, `{moved}`\n" in result.stderr
    assert (
        f"commit in this repository: `publications.toml`, `{moved}`, `site/published/{SLUG}`\n"
    ) in result.stderr


def test_publish_as_manual_writes_nothing_to_paste(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout(tmp_path, monkeypatch)
    result = publish(NAME, "--as", "manual")
    assert result.exit_code == 0, result.output
    assert load_publications(tmp_path / "publications.toml")[-1].published is Published.MANUAL
    assert (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()
    assert not (tmp_path / "site" / "published" / SLUG).exists()


def test_publish_at_a_path_its_document_moved_to_leaves_nothing_at_the_old_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The document's `URL:` line can change after the drafts' last build of it."""
    built = checkout(tmp_path, monkeypatch)
    old = built.with_name("old-path")
    built.rename(old)
    result = publish(NAME)
    assert result.exit_code == 0, result.output
    unpublished = tmp_path / "site" / UNPUBLISHED_DIR
    assert (unpublished / SLUG / "report.html").is_file()
    assert not (unpublished / "reports" / "old-path").exists()


def test_publish_never_builds_over_another_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One the drafts last built elsewhere, whose document now names a live publication's path."""
    built = checkout(tmp_path, monkeypatch)
    built.rename(built.with_name("old-path"))
    live = tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "doc.json"
    write(live, json.dumps({"documentId": "live", "tabId": "t.0"}))
    commit_all(tmp_path, "The live one")
    result = publish(NAME)
    assert result.exit_code == 1
    assert f"are both at `/{SLUG}`" in result.stderr
    assert "moved, but its build failed, so nothing is committed" in result.stderr
    assert json.loads(live.read_text())["documentId"] == "live"


def others_work(repo: Path) -> None:
    """One file the user has staged, one changed and not staged, and one never added."""
    for name in ("staged", "changed"):
        write(repo / name, "before\n")
    commit_all(repo, "The user's files")
    for name in ("staged", "changed", "untracked"):
        write(repo / name, "the user's\n")
    git(repo, "add", "staged")


OTHERS_WORK = ["M  staged", " M changed", "?? untracked"]


def others(repo: Path) -> list[str]:
    """What `git status` says of the files `others_work` left, in its order."""
    lines = git(repo, "status", "--porcelain").splitlines()
    return [line for name in OTHERS_WORK for line in lines if line[3:] == name[3:]]


def subjects(repo: Path) -> list[str]:
    return git(repo, "log", "--format=%s").splitlines()


def test_publish_commit_commits_both_repositories_and_nothing_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`drafts/` first, then here, each on the branch checked out, by whoever runs it."""
    built = checkout(tmp_path, monkeypatch)
    drafts = tmp_path / "drafts"
    left = [f"site/{UNPUBLISHED_DIR}/{SLUG}/{p.name}" for p in sorted(built.iterdir())]
    for repo in (tmp_path, drafts):
        others_work(repo)
        git(repo, "switch", "--quiet", "-c", "publishing")

    result = publish(NAME, "--commit")
    assert result.exit_code == 0, result.output

    changed = git(drafts, "show", "--format=", "--name-status", "--no-renames").splitlines()
    assert changed == ["M\tpublications.toml", *(f"D\t{path}" for path in left)]
    assert subjects(drafts)[0] == f"Take out {NAME}, published at `{SLUG}`"

    committed = git(tmp_path, "show", "--format=", "--name-only").splitlines()
    assert committed[0] == "publications.toml"
    for path in committed[1:]:
        assert path.startswith((f"site/published/{SLUG}/", f"site/{UNPUBLISHED_DIR}/{SLUG}/"))
    assert f"site/{UNPUBLISHED_DIR}/{SLUG}/report.html" in committed
    assert f"site/published/{SLUG}/report.partial.html" in committed
    assert subjects(tmp_path)[0] == f"Publish {NAME}, at `{SLUG}`"

    for repo in (tmp_path, drafts):
        assert others(repo) == OTHERS_WORK
        assert git(repo, "branch", "--show-current") == "publishing"
        assert git(repo, "log", "-1", "--format=%an") == "t"
    assert len(git(drafts, "status", "--porcelain").splitlines()) == len(OTHERS_WORK)
    # What every page shares is not the publication's own, so it is said and left.
    assert "to commit apart" in result.stderr
    assert f"`site/{UNPUBLISHED_DIR}/staff.json`" in result.stderr
    assert "commit in `drafts/` first" not in result.stderr
    # `drafts/` is pushed first, so that it is never both a draft and published.
    steps = ["`git -C drafts pull --rebase`", "`git -C drafts push`", "`git push`"]
    assert sorted(steps, key=result.stderr.index) == steps


@pytest.mark.parametrize(
    ("changed", "staged"),
    [
        ("publications.toml", False),
        ("publications.toml", True),
        ("drafts/publications.toml", False),
        (f"drafts/site/{UNPUBLISHED_DIR}/{SLUG}/notes.md", False),
        (f"site/published/{SLUG}/report.md", False),
    ],
)
def test_publish_commit_refuses_what_it_commits_having_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changed: str, staged: bool
) -> None:
    """Before anything moves, since its commits would take them in."""
    built = checkout(tmp_path, monkeypatch)
    path = tmp_path / changed
    text = (path.read_text() if path.exists() else "") + "# the user's\n"
    write(path, text)
    if staged:
        git(tmp_path, "add", changed)
    result = publish(NAME, "--commit")
    assert result.exit_code == 2
    assert f"`{changed}`" in result.output
    assert path.read_text() == text
    assert (built / "doc.json").is_file()
    assert NAME in (tmp_path / "drafts" / "publications.toml").read_text()
    assert subjects(tmp_path) == subjects(tmp_path / "drafts") == ["Start"]


def test_publish_commit_commits_nothing_when_the_build_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout(tmp_path, monkeypatch, saved=False)
    result = publish(NAME, "--commit")
    assert result.exit_code == 1
    assert "moved, but its build failed, so nothing is committed" in result.stderr
    assert load_publications(tmp_path / "publications.toml")[-1].name == NAME
    assert subjects(tmp_path) == subjects(tmp_path / "drafts") == ["Start"]


@pytest.mark.parametrize("refusing", ["drafts", "."])
def test_publish_commit_says_what_is_left_when_a_hook_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refusing: str
) -> None:
    """The second commit is not made without the first, and the first stays without the second."""
    checkout(tmp_path, monkeypatch)
    drafts = tmp_path / "drafts"
    for repo in (tmp_path, drafts):
        others_work(repo)
    hook = tmp_path / refusing / ".git" / "hooks" / "pre-commit"
    write(hook, "#!/bin/sh\necho the hook says no\nexit 1\n")
    hook.chmod(0o755)

    result = publish(NAME, "--commit")
    assert result.exit_code == 1
    assert "the hook says no" in result.stderr
    assert subjects(tmp_path)[0] == "The user's files"
    in_drafts = f"git -C drafts commit -- publications.toml site/{UNPUBLISHED_DIR}/{SLUG}"
    in_here = f"git commit -- publications.toml site/{UNPUBLISHED_DIR}/{SLUG} site/published/{SLUG}"
    then_here = "then commit in this repository: `publications.toml`"
    if refusing == "drafts":
        assert subjects(drafts)[0] == "The user's files"
        left = in_drafts
        assert then_here in result.stderr
    else:
        assert subjects(drafts)[0].startswith("Take out")
        left = in_here
        assert in_drafts not in result.stderr
    assert f"commit only it with `{left}`\n" in result.stderr

    # The command it gives finishes the commit, and takes nothing else staged.
    hook.unlink()
    monkeypatch.setenv("GIT_EDITOR", "echo Finished >")
    git(tmp_path, *left.split()[1:])
    assert subjects(tmp_path / refusing)[0] == "Finished"
    for repo in (tmp_path, drafts):
        assert others(repo) == OTHERS_WORK


def test_publish_by_url_as_copied(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A URL out of the address bar, with what the browser added, names the same draft."""
    checkout(tmp_path, monkeypatch)
    result = publish(f"{URL}&pli=1#heading=h.x")
    assert result.exit_code == 0, result.output
    assert load_publications(tmp_path / "publications.toml")[-1].name == NAME


def test_publish_says_what_is_left_when_the_build_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The entry has moved, so `publish` cannot be run again, and building it is what is left.

    A draft never built has nothing to move, and nothing to build from with no network.
    """
    checkout(tmp_path, monkeypatch, saved=False)
    result = publish(NAME)
    assert result.exit_code == 1
    assert load_publications(tmp_path / "publications.toml")[-1].name == NAME
    assert "nothing saved for it" in result.stderr
    assert "moved, but its build failed, so nothing is committed" in result.stderr
    assert f'rebuild it with `uv run eta-publish one "{NAME}"`' in result.stderr
    assert "then commit in `drafts/`: `publications.toml`\n" in result.stderr


def test_publish_refuses_to_publish_as_a_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A draft moved into the public list is out, so `draft` is not one of the ways it can be."""
    checkout(tmp_path, monkeypatch)
    result = publish(NAME, "--as", "draft")
    assert result.exit_code != 0
    assert "--as" in result.output
    assert unchanged(tmp_path)


def test_publish_refuses_what_is_not_a_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A name the public list has is not a draft, though it names a publication."""
    checkout(tmp_path, monkeypatch)
    result = publish("Live")
    assert result.exit_code != 0
    assert "lists no draft named or at `Live`" in result.output
    assert unchanged(tmp_path)


def test_publish_refuses_a_name_two_drafts_have(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two tabs of one document are two drafts by one name, and only the URL says which."""
    checkout(tmp_path, monkeypatch)
    drafts = tmp_path / "drafts" / "publications.toml"
    two = drafts.read_text() + (
        f'\n[[report]]\nname = "{NAME}"\ntab = "Draft 3"\n'
        'url = "https://docs.google.com/document/d/abc/edit?tab=t.2"\npublished = "draft"\n'
    )
    drafts.write_text(two)
    result = publish(NAME)
    assert result.exit_code != 0
    assert "more than one draft is named" in result.output
    assert drafts.read_text() == two
    assert (tmp_path / "publications.toml").read_text() == PUBLIC


def test_publish_refuses_a_document_the_public_list_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two entries for one document publish it twice to one path, as `add` refuses."""
    checkout(tmp_path, monkeypatch)
    public = tmp_path / "publications.toml"
    listed = PUBLIC + f'\n[[report]]\nname = "A"\ntab = "B"\nurl = "{URL}"\npublished = "manual"\n'
    public.write_text(listed)
    result = publish(NAME)
    assert result.exit_code != 0
    assert "already lists" in result.output
    assert public.read_text() == listed
    assert (tmp_path / "drafts" / "publications.toml").read_text() == DRAFTS


def test_publish_refuses_a_path_the_public_site_has(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Something there already is a publication there, which a draft never replaces."""
    built = checkout(tmp_path, monkeypatch)
    there = tmp_path / "site" / UNPUBLISHED_DIR / SLUG
    there.mkdir(parents=True)
    result = publish(NAME)
    assert result.exit_code != 0
    assert "is there already" in result.output
    assert unchanged(tmp_path)
    assert (built / "doc.json").is_file()
