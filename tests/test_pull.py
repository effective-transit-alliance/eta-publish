"""`eta-publish all --commit` and `eta-publish all --drafts --commit`, the daily pulls' commits,
in repositories made here.

What can go wrong is which files a commit takes, what its message says,
and what is done with a publication that failed to build,
so the build is a stand-in that writes files into the repository's `site/` as a pull would.
Both pulls commit the same way, each in the repository its list is in,
so most of these commit in a clone of `eta-drafts`,
and one runs the pull of `eta-publish` in a repository laid out the same.
"""

import json
import os
import shutil
import subprocess
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console
from typer.testing import CliRunner

from eta_publish.__main__ import app
from eta_publish.build import markdown_name
from eta_publish.naming import path_kind
from eta_publish.nodes import Document
from eta_publish.pull import BOT_NAME, Before, before_pull, commit_pull
from eta_publish.site import Built, Failed, Publication, Site, label

DOC = "https://docs.google.com/document/d/{}/edit?tab=t.0"
UNPUBLISHED = Path("site/unpublished")

LIST = """[site]
unpublished = "https://eta-drafts.pages.dev"
published = "https://eta-drafts.pages.dev/published"

[[report]]
name = "Three Door Buses"
url = "https://docs.google.com/document/d/buses/edit?tab=t.0"
published = "draft"

[[report]]
name = "Level Boarding"
url = "https://docs.google.com/document/d/boarding/edit?tab=t.0"
published = "draft"

[[statement]]
name = "Fare Capping"
url = "https://docs.google.com/document/d/fares/edit?tab=t.0"
published = "draft"
"""

BUSES = Publication(url=DOC.format("buses"), name="Three Door Buses")
BOARDING = Publication(url=DOC.format("boarding"), name="Level Boarding")
FARES = Publication(url=DOC.format("fares"), name="Fare Capping")

PATHS = {
    BUSES: "reports/three-door-buses",
    BOARDING: "reports/level-boarding",
    FARES: "statements/fare-capping",
}
"""Where each publication builds to unless a test moves it."""


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def write(drafts: Path, path: str, doc_id: str, markdown: str) -> None:
    """A publication's saved response and Markdown, as its build writes them."""
    directory = drafts / UNPUBLISHED / path
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "doc.json").write_text(json.dumps({"documentId": doc_id, "tabId": "t.0"}))
    kind = path_kind(path)
    assert kind is not None
    (directory / markdown_name(kind)).write_text(markdown)


def built(publication: Publication, path: str) -> Built:
    return Built(publication=publication, doc=Document(meta={"URL": f"/{path}"}), path=path)


@pytest.fixture
def drafts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A clone of `eta-drafts` with two reports, a statement, and the staff list committed."""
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

    drafts = tmp_path / "drafts"
    drafts.mkdir()
    git(drafts, "init", "-b", "main")
    (drafts / "publications.toml").write_text(LIST)
    (drafts / ".gitignore").write_text("/site/unpublished/index.html\n")
    write(drafts, PATHS[BUSES], "buses", "## Costs\n\nhigh\n\n## Riders\n\nmany\n")
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nlow\n")
    write(drafts, PATHS[FARES], "fares", "## Caps\n\nweekly\n")
    (drafts / "site/unpublished/staff.json").write_text("[]\n")
    git(drafts, "add", ".")
    git(drafts, "commit", "-m", "Start the drafts")
    return drafts


@pytest.fixture
def before(drafts: Path) -> Before:
    """What the pull finds before the build."""
    return before_pull(drafts)


def subjects(drafts: Path, since: str) -> list[str]:
    """The subjects of the commits after `since`, oldest first."""
    return git(drafts, "log", "--reverse", "--format=%s", f"{since}..HEAD").splitlines()


def commit(
    drafts: Path,
    before: Before,
    failed: list[Publication] | None = None,
    paths: dict[Publication, str] | None = None,
    gone: Publication | None = None,
) -> str:
    """Commit as after a build of every publication, at `paths` or where `PATHS` has it,
    but `gone`, whose entry is taken out, and return the log."""
    failed = failed or []
    at = {
        publication: path
        for publication, path in (PATHS | (paths or {})).items()
        if publication != gone
    }
    site = Site(
        built=[
            built(publication, at[publication]) for publication in at if publication not in failed
        ],
        failed=[Failed(publication=publication, error="no") for publication in failed],
    )
    log = StringIO()
    commit_pull(drafts, site, before, Console(file=log))
    return log.getvalue()


def test_one_commit_for_each_publication_and_other_file(drafts: Path, before: Before) -> None:
    head = git(drafts, "rev-parse", "HEAD")
    write(drafts, PATHS[BUSES], "buses", "## Costs\n\nlower\n\n## Riders\n\nmany\n")
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")
    write(drafts, PATHS[FARES], "fares", "## Caps\n\nmonthly\n")
    (drafts / "site/unpublished/staff.json").write_text('["someone"]\n')

    commit(drafts, before)

    assert subjects(drafts, head) == [
        "Level Boarding: changes from its document",
        "Three Door Buses: changes from its document",
        "Fare Capping: changes from its document",
        "staff.json: changes from the documents",
    ]
    assert git(drafts, "status", "--porcelain") == ""
    # Each commit takes its own files and no other's.
    assert git(drafts, "show", "--format=", "--name-only", "HEAD~2").splitlines() == [
        "site/unpublished/reports/three-door-buses/report.md"
    ]


def test_an_unchanged_publication_gets_no_commit(drafts: Path, before: Before) -> None:
    head = git(drafts, "rev-parse", "HEAD")
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")

    commit(drafts, before)

    assert subjects(drafts, head) == ["Level Boarding: changes from its document"]


def test_nothing_changed_is_no_commit(drafts: Path, before: Before) -> None:
    head = git(drafts, "rev-parse", "HEAD")

    commit(drafts, before)

    assert git(drafts, "rev-parse", "HEAD") == head


def test_the_message_names_each_changed_section_and_ends_with_the_trailer(
    drafts: Path, before: Before
) -> None:
    markdown = "## Riders\n\nfewer\n\n## Routes\n\nthree\n"
    write(drafts, PATHS[BUSES], "buses", markdown)

    commit(drafts, before)

    # `Riders` changed, `Routes` was added, and `Costs` was taken out.
    assert git(drafts, "log", "-1", "--format=%B") == (
        "Three Door Buses: changes from its document\n\n"
        "Sections changed: Riders, Routes, Costs\n\n"
        "Pulled-by: pull.yml"
    )


def test_a_statements_sections_are_its_own_markdowns(drafts: Path, before: Before) -> None:
    write(drafts, PATHS[FARES], "fares", "## Caps\n\nmonthly\n")

    commit(drafts, before)

    assert git(drafts, "log", "-1", "--format=%B") == (
        "Fare Capping: changes from its document\n\nSections changed: Caps\n\nPulled-by: pull.yml"
    )


def test_a_moved_publication_is_one_commit_with_no_sections_line(
    drafts: Path, before: Before
) -> None:
    """Named by its entry, whatever its directory: a new one has no Markdown to compare."""
    head = git(drafts, "rev-parse", "HEAD")
    shutil.rmtree(drafts / UNPUBLISHED / PATHS[BUSES])
    write(drafts, "reports/moved", "buses", "## Costs\n\nhigh\n")

    commit(drafts, before, paths={BUSES: "reports/moved"})

    assert subjects(drafts, head) == ["Three Door Buses: changes from its document"]
    assert git(drafts, "log", "-1", "--format=%B") == (
        "Three Door Buses: changes from its document\n\nPulled-by: pull.yml"
    )
    # The old directory's removal is in it too.
    assert git(drafts, "status", "--porcelain") == ""


def test_the_commits_are_the_bots(drafts: Path, before: Before) -> None:
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")

    commit(drafts, before)

    assert git(drafts, "log", "-1", "--format=%an %cn") == f"{BOT_NAME} {BOT_NAME}"


def test_a_failed_publication_goes_back_as_head_has_it(drafts: Path, before: Before) -> None:
    head = git(drafts, "rev-parse", "HEAD")
    write(drafts, PATHS[BUSES], "buses", "## Costs\n\nhalf built\n")
    (drafts / UNPUBLISHED / PATHS[BUSES] / "new.png").write_text("new")
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")
    write(drafts, PATHS[FARES], "fares", "## Caps\n\nhalf built\n")

    commit(drafts, before, failed=[BUSES, FARES])

    assert subjects(drafts, head) == ["Level Boarding: changes from its document"]
    assert git(drafts, "status", "--porcelain", "--untracked-files=all") == ""


def test_a_failed_new_directory_is_removed(drafts: Path, before: Before) -> None:
    head = git(drafts, "rev-parse", "HEAD")
    write(drafts, "reports/elsewhere", "buses", "## Costs\n\nnew\n")

    commit(drafts, before, failed=[BUSES])

    assert git(drafts, "rev-parse", "HEAD") == head
    assert not (drafts / UNPUBLISHED / "reports/elsewhere").exists()


def test_the_pin_is_left_alone(drafts: Path, before: Before) -> None:
    (drafts / "pin").write_text("changed\n")
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")

    commit(drafts, before)

    assert git(drafts, "status", "--porcelain") == "?? pin"


def test_a_directory_whose_document_has_no_entry_is_its_own_commit(
    drafts: Path, before: Before
) -> None:
    head = git(drafts, "rev-parse", "HEAD")
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")
    write(drafts, "reports/unlisted", "unlisted", "## Anything\n")

    log = commit(drafts, before)

    assert subjects(drafts, head) == [
        "Level Boarding: changes from its document",
        "reports/unlisted: added, though its document has no entry",
    ]
    assert git(drafts, "log", "-1", "--format=%B") == (
        "reports/unlisted: added, though its document has no entry\n\n"
        "No entry in `publications.toml` is for its document, `unlisted`, tab `t.0`.\n\n"
        "Pulled-by: pull.yml"
    )
    assert "site/unpublished/reports/unlisted" in log
    assert git(drafts, "status", "--porcelain") == ""


def test_a_changed_directory_whose_entry_is_gone_says_changed(drafts: Path, before: Before) -> None:
    head = git(drafts, "rev-parse", "HEAD")
    write(drafts, PATHS[FARES], "fares", "## Caps\n\nmonthly\n")

    commit(drafts, before, gone=FARES)

    assert subjects(drafts, head) == [
        "statements/fare-capping: changed, though its document has no entry"
    ]


def test_a_directory_whose_entry_is_gone_is_committed_as_removed(
    drafts: Path, before: Before
) -> None:
    """The build removes it, and only its response from before the build said whose it was."""
    head = git(drafts, "rev-parse", "HEAD")
    shutil.rmtree(drafts / UNPUBLISHED / PATHS[FARES])

    log = commit(drafts, before, gone=FARES)

    assert subjects(drafts, head) == [
        "statements/fare-capping: removed, as its document has no entry"
    ]
    # One commit for the directory, not one for each file.
    assert git(drafts, "show", "--format=", "--name-only", "HEAD").splitlines() == [
        "site/unpublished/statements/fare-capping/doc.json",
        "site/unpublished/statements/fare-capping/statement.md",
    ]
    # Removed as expected, so not warned of.
    assert "!" not in log
    assert git(drafts, "status", "--porcelain") == ""


def test_staged_changes_stay_staged_and_out_of_the_commits(drafts: Path) -> None:
    (drafts / "other").write_text("mine\n")
    (drafts / "site/unpublished/staff.json").write_text('["mine"]\n')
    git(drafts, "add", "other", "site/unpublished/staff.json")
    before = before_pull(drafts)
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")

    commit(drafts, before)

    assert git(drafts, "show", "--format=", "--name-only", "HEAD").splitlines() == [
        "site/unpublished/reports/level-boarding/report.md"
    ]
    assert git(drafts, "diff", "--cached", "--name-only").splitlines() == [
        "other",
        "site/unpublished/staff.json",
    ]


def test_a_staged_file_the_pull_changes_is_committed_as_the_pull_wrote_it(drafts: Path) -> None:
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nmine\n")
    git(drafts, "add", ".")
    staged = git(drafts, "rev-parse", ":site/unpublished/reports/level-boarding/report.md")
    before = before_pull(drafts)
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")

    log = commit(drafts, before)

    assert git(drafts, "show", "HEAD:site/unpublished/reports/level-boarding/report.md") == (
        "## Platforms\n\nhigh"
    )
    assert git(drafts, "status", "--porcelain") == ""
    # What was staged is named, to be had back with `git show`.
    assert staged in log


def test_changes_from_before_the_pull_it_leaves_alone_are_not_committed(drafts: Path) -> None:
    (drafts / "site/unpublished/staff.json").write_text('["mine"]\n')
    (drafts / UNPUBLISHED / PATHS[BUSES] / "notes.txt").write_text("mine\n")
    before = before_pull(drafts)
    head = git(drafts, "rev-parse", "HEAD")
    write(drafts, PATHS[BUSES], "buses", "## Costs\n\nlower\n\n## Riders\n\nmany\n")

    commit(drafts, before)

    assert subjects(drafts, head) == ["Three Door Buses: changes from its document"]
    assert git(drafts, "diff", "--name-only") == "site/unpublished/staff.json"
    assert git(drafts, "ls-files", "--others") == (
        "site/unpublished/reports/three-door-buses/notes.txt"
    )


def test_a_failed_publication_keeps_what_was_there_before_the_pull(drafts: Path) -> None:
    (drafts / UNPUBLISHED / PATHS[BUSES] / "notes.txt").write_text("mine\n")
    before = before_pull(drafts)
    write(drafts, PATHS[BUSES], "buses", "## Costs\n\nhalf built\n")

    commit(drafts, before, failed=[BUSES])

    assert git(drafts, "status", "--porcelain", "--untracked-files=all") == (
        "?? site/unpublished/reports/three-door-buses/notes.txt"
    )


def test_a_commit_that_fails_is_warned_of_and_the_rest_are_made(
    drafts: Path, before: Before
) -> None:
    head = git(drafts, "rev-parse", "HEAD")
    hook = drafts / ".git/hooks/commit-msg"
    hook.write_text('#!/bin/sh\ncase "$(head -n 1 "$1")" in "Level Boarding"*) exit 1;; esac\n')
    hook.chmod(0o755)
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")
    write(drafts, PATHS[FARES], "fares", "## Caps\n\nmonthly\n")

    log = commit(drafts, before)

    assert subjects(drafts, head) == ["Fare Capping: changes from its document"]
    assert "not committed" in log
    assert "Level Boarding: changes from its document" in log


def test_a_hooks_git_variables_do_not_reach_the_drafts(
    drafts: Path, before: Before, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run from a hook of the code's repository, every `git` would otherwise act on that one."""
    code = tmp_path / "code"
    code.mkdir()
    git(code, "init", "-b", "main")
    monkeypatch.setenv("GIT_DIR", str(code / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(code / ".git" / "index"))
    write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")

    commit(drafts, before)

    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_INDEX_FILE")
    assert git(drafts, "log", "-1", "--format=%s") == "Level Boarding: changes from its document"


@pytest.mark.parametrize(
    ("args", "hint"),
    [
        (["all", "--commit", "-o", "elsewhere"], "--commit"),
        (["all", "--commit", "--into", "elsewhere"], "--commit"),
        (["all", "--drafts", "--commit", "--into", "elsewhere"], "--commit"),
        (["all", "--drafts", "--failed", "failed.txt"], "--failed"),
    ],
)
def test_commit_and_failed_need_a_pull_into_its_own_site(args: list[str], hint: str) -> None:
    result = CliRunner().invoke(app, args, prog_name="eta-publish")

    assert result.exit_code == 2
    assert hint in result.output


def test_failed_names_each_publication_once_its_directory_is_put_back(
    drafts: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What the workflow reads: a non-zero exit with names in the file is a document failing."""
    monkeypatch.chdir(tmp_path)
    head = git(drafts, "rev-parse", "HEAD")

    def pull(publications: list[Publication], *_: object, **__: object) -> Site:
        write(drafts, PATHS[BUSES], "buses", "## Costs\n\nhalf built\n")
        write(drafts, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")
        named = {publication.name: publication for publication in publications}
        return Site(
            built=[
                built(named[publication.name], path)
                for publication, path in PATHS.items()
                if publication != BUSES
            ],
            failed=[Failed(publication=named[BUSES.name], error="no")],
        )

    monkeypatch.setattr("eta_publish.__main__.publish", pull)
    failed = tmp_path / "failed.txt"
    failed.write_text("left from before\n")

    result = CliRunner().invoke(
        app, ["all", "--drafts", "--commit", "--failed", str(failed)], prog_name="eta-publish"
    )

    assert result.exit_code == 1, result.output
    assert failed.read_text() == "Three Door Buses\n"
    assert subjects(drafts, head) == ["Level Boarding: changes from its document"]


def test_a_directory_with_no_entry_does_not_stop_the_pull(
    drafts: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a document failing exits non-zero, so the workflow pushes what the pull committed."""
    monkeypatch.chdir(tmp_path)
    head = git(drafts, "rev-parse", "HEAD")
    (drafts / "other").write_text("mine\n")
    git(drafts, "add", "other")

    def pull(publications: list[Publication], *_: object, **__: object) -> Site:
        write(drafts, "reports/unlisted", "unlisted", "## Anything\n")
        named = {publication.name: publication for publication in publications}
        return Site(
            built=[built(named[publication.name], path) for publication, path in PATHS.items()]
        )

    monkeypatch.setattr("eta_publish.__main__.publish", pull)
    failed = tmp_path / "failed.txt"

    result = CliRunner().invoke(
        app, ["all", "--drafts", "--commit", "--failed", str(failed)], prog_name="eta-publish"
    )

    assert result.exit_code == 0, result.output
    assert failed.read_text() == ""
    assert subjects(drafts, head) == ["reports/unlisted: added, though its document has no entry"]


def test_the_pull_of_eta_publish_commits_there_and_leaves_the_drafts(
    drafts: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run from `eta-publish`, laid out as `eta-drafts` is, with a clone of `eta-drafts` in it:
    only `publications.toml` is built, and its commits are made in `eta-publish`,
    each publication's files in `site/published/` with the rest of its own,
    and a failed one's put back there too."""
    repo = drafts
    monkeypatch.chdir(repo)
    published = repo / "site/published"
    for publication in (BUSES, BOARDING):
        (published / PATHS[publication]).mkdir(parents=True)
        (published / PATHS[publication] / "report.md").write_text("live\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "Publish two")
    (repo / "drafts").mkdir()
    (repo / "drafts" / "publications.toml").write_text("[site]\n")
    head = git(repo, "rev-parse", "HEAD")
    lists: list[tuple[str, list[str]]] = []

    def pull(publications: list[Publication], outdir: Path, *_: object, **__: object) -> Site:
        lists.append((str(outdir), [label(publication) for publication in publications]))
        write(repo, PATHS[BOARDING], "boarding", "## Platforms\n\nhigh\n")
        (published / PATHS[BOARDING] / "report.md").write_text("## Platforms\n\nhigh\n")
        write(repo, PATHS[BUSES], "buses", "## Costs\n\nhalf built\n")
        (published / PATHS[BUSES] / "report.md").write_text("## Costs\n\nhalf built\n")
        (published / PATHS[BUSES] / "new.png").write_text("new")
        (repo / "site/unpublished/staff.json").write_text('["someone"]\n')
        named = {publication.name: publication for publication in publications}
        return Site(
            built=[
                built(named[publication.name], path)
                for publication, path in PATHS.items()
                if publication != BUSES
            ],
            failed=[Failed(publication=named[BUSES.name], error="no")],
        )

    monkeypatch.setattr("eta_publish.__main__.publish", pull)

    result = CliRunner().invoke(app, ["all", "--commit"], prog_name="eta-publish")

    assert result.exit_code == 1, result.output
    assert lists == [("site", ["Three Door Buses", "Level Boarding", "Fare Capping"])]
    assert subjects(repo, head) == [
        "Level Boarding: changes from its document",
        "staff.json: changes from the documents",
    ]
    assert git(repo, "show", "--format=", "--name-only", "HEAD~1").splitlines() == [
        "site/published/reports/level-boarding/report.md",
        "site/unpublished/reports/level-boarding/report.md",
    ]
    assert git(repo, "log", "-1", "--format=%B").endswith("Pulled-by: pull.yml")
    assert git(repo, "status", "--porcelain", "--untracked-files=all") == (
        "?? drafts/publications.toml"
    )
