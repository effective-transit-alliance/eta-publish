"""`eta-publish drafts preview`, with nothing uploaded and no Cloudflare reached.

What can go wrong here is what it uploads, to what name, with which token,
and that it says no before building or uploading when it should.
`upload` is replaced where the command is run, and `subprocess.run` where `upload` is.
"""

import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import override

import pytest
from docs_json import CARD_FILE
from requests import Response, Session
from test_animated_svg import animated_document
from test_committed_build import png
from test_site import FIXTURE, SLUG, seed_image_index
from typer.testing import CliRunner, Result

import eta_publish.build as build_module
import eta_publish.preview as preview
from eta_publish.__main__ import app
from eta_publish.fetch import FetchFailed
from eta_publish.naming import REPOSITORY, UNPUBLISHED_DIR
from eta_publish.provenance import Provenance, local


def git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


COMMITTED = "2026-12-05T23:30:00-05:00"
"""When every commit in `repo` is made."""


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # A commit hook sets these for the repository being committed to,
    # and they would send every `git` here to it rather than to `path`.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    # None of the global or system configuration, hooks included.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    # Committed late in its own zone, already the next day in UTC,
    # and authored the day before, which a rebase or an amend would keep.
    monkeypatch.setenv("GIT_COMMITTER_DATE", COMMITTED)
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2026-12-04T12:00:00-05:00")
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-b", "main")
    git(path, "commit", "--allow-empty", "-m", "x")
    monkeypatch.setattr(preview, "ROOT", path)
    monkeypatch.setattr("eta_publish.provenance.ROOT", path)
    return path


def test_branch_refuses_main(repo: Path) -> None:
    with pytest.raises(preview.Refused, match="main"):
        preview.branch()


def test_branch_refuses_a_detached_head(repo: Path) -> None:
    git(repo, "checkout", "--detach")

    with pytest.raises(preview.Refused):
        preview.branch()


def commit_of(repo: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "--short=7", "HEAD"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def test_local_name_is_the_branch_and_its_commit(repo: Path) -> None:
    """Never the branch's own name, which is CI's preview of it."""
    git(repo, "checkout", "-b", "foo")

    assert preview.local_name(local()) == f"foo-{commit_of(repo)}"


def test_local_name_says_dirty_with_an_edited_tracked_file(repo: Path) -> None:
    git(repo, "checkout", "-b", "foo")
    (repo / "a").write_text("1")
    git(repo, "add", "a")
    git(repo, "commit", "-m", "a")
    (repo / "a").write_text("2")

    assert preview.local_name(local()) == f"foo-{commit_of(repo)}-dirty"


def test_local_name_of_a_long_branch_keeps_its_commit_in_the_address(repo: Path) -> None:
    """Or it would be served at CI's preview of the branch, in place of it."""
    git(repo, "switch", "-c", "test-builds-without-minifying")
    name = preview.local_name(local())
    assert name == f"test-builds-without-{commit_of(repo)}"
    assert preview.alias(name) == name


def test_local_name_does_not_count_an_untracked_file(repo: Path) -> None:
    git(repo, "checkout", "-b", "foo")
    (repo / "notes.pdf").write_text("")

    assert preview.local_name(local()) == f"foo-{commit_of(repo)}"


@pytest.mark.parametrize("contents", [None, "  \n"])
def test_token_refuses_a_missing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contents: str | None
) -> None:
    """Missing, or blank."""
    if contents is not None:
        (tmp_path / "t").write_text(contents)
    monkeypatch.setattr(preview, "TOKEN", tmp_path / "t")

    with pytest.raises(preview.Refused):
        preview.token()


def test_token_is_the_file_trimmed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "t").write_text("abc\n")
    monkeypatch.setattr(preview, "TOKEN", tmp_path / "t")

    assert preview.token() == "abc"


def files_under(directory: Path) -> dict[str, str]:
    return {
        p.relative_to(directory).as_posix(): p.read_text(errors="replace")
        for p in directory.rglob("*")
        if p.is_file()
    }


class Recorder:
    """Stands in for `subprocess.run`."""

    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode
        self.calls: list[tuple[list[str], dict[str, object]]] = []

    def __call__(self, args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        self.calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, self.returncode)


def test_upload_runs_wrangler_with_the_token_only_in_its_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = Recorder()
    monkeypatch.setattr(preview.subprocess, "run", run)

    preview.upload(tmp_path, "foo", "secret")

    [(command, kwargs)] = run.calls
    start = command.index(preview.WRANGLER)
    assert command[start + 1 : start + 4] == ["pages", "deploy", str(tmp_path.resolve())]
    assert ["--project-name", "eta-drafts"] in [command[i : i + 2] for i in range(len(command))]
    assert ["--branch", "foo"] in [command[i : i + 2] for i in range(len(command))]
    assert "secret" not in command
    assert kwargs["cwd"] == preview.ROOT
    environment = kwargs["env"]
    assert isinstance(environment, dict)
    assert environment["CLOUDFLARE_API_TOKEN"] == "secret"
    assert environment["CLOUDFLARE_ACCOUNT_ID"] == preview.ACCOUNT_ID
    assert environment["WRANGLER_SEND_METRICS"] == "false"


def test_upload_raises_when_wrangler_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(preview.subprocess, "run", Recorder(returncode=1))

    with pytest.raises(RuntimeError):
        preview.upload(tmp_path, "foo", "secret")


def test_upload_says_when_mise_is_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("mise")

    monkeypatch.setattr(preview.subprocess, "run", missing)

    with pytest.raises(RuntimeError, match="mise"):
        preview.upload(tmp_path, "foo", "secret")


class Uploads:
    """Stands in for `preview.upload`, recording what it was given."""

    def __init__(self) -> None:
        self.calls: list[tuple[dict[str, str], str, str]] = []

    def __call__(self, directory: Path, branch: str, token: str) -> None:
        self.calls.append((files_under(directory), branch, token))


def write_drafts_list(path: Path, url: str, hosts: tuple[str, str]) -> None:
    """The drafts' list: a `[site]` at `hosts`, published then unpublished, and `url` if any."""
    path.parent.mkdir(parents=True, exist_ok=True)
    published, unpublished = hosts
    path.write_text(
        f'[site]\npublished = "{published}"\nunpublished = "{unpublished}"\n\n'
        + (
            "[[report]]\n"
            + 'name = "Digging Out of a Very Deep Hole"\n'
            + 'tab = "Draft 2"\n'
            + f'url = "{url}"\n'
            + 'published = "draft"\n'
            if url
            else ""
        )
    )


HOSTS = (f"{preview.PRODUCTION_URL}/published", preview.PRODUCTION_URL)
"""The drafts site's `[site]`, published then unpublished."""

WORKING_COPY = Provenance(
    commit="1a2b3c4" + "0" * 33,
    short="1a2b3c4",
    committed=datetime(2026, 12, 6, 14, tzinfo=UTC),
    branch="foo",
    edited=True,
)
"""What `drafts preview` is told it builds: a working copy with uncommitted edits."""


def preview_drafts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    url: str | None = "",
    refused: str | None = None,
    hosts: tuple[str, str] = HOSTS,
    branch: str = "foo",
) -> tuple[Result, Uploads]:
    """`eta-publish drafts preview` in a directory laid out as a checkout with `drafts/`,
    and a `publications.toml` with nothing on it.

    An empty `url` lists nothing, since the command forces the images on
    and a listed publication would try to download them.
    """
    monkeypatch.chdir(tmp_path)
    # This repository's list, with nothing on it, since the drafts are what these tests are about.
    write_drafts_list(tmp_path / "publications.toml", "", HOSTS)
    if url is not None:
        write_drafts_list(tmp_path / "drafts" / "publications.toml", url, hosts)
        if refused is None:
            seed_image_index(tmp_path / "drafts" / "site" / UNPUBLISHED_DIR)
    uploads = Uploads()

    def named(built: Provenance) -> str:
        if refused is not None:
            raise preview.Refused(refused)
        return branch

    monkeypatch.setattr("eta_publish.drafts.local", lambda: WORKING_COPY)
    monkeypatch.setattr(preview, "local_name", named)
    monkeypatch.setattr(preview, "token", lambda: "secret")
    monkeypatch.setattr(preview, "upload", uploads)
    result = CliRunner().invoke(app, ["drafts", "preview", "--no-archive", "--no-comments"])
    return result, uploads


def test_preview_uploads_the_drafts_site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result, uploads = preview_drafts(tmp_path, monkeypatch)

    assert result.exit_code == 0, result.output
    [(files, branch, token)] = uploads.calls
    assert branch == "foo"
    assert token == "secret"
    assert {"index.html", "robots.txt"} <= files.keys()
    assert "ETA drafts" in files["index.html"]
    assert "secret" not in result.output
    assert list((tmp_path / "drafts").glob(".site-deploy-*")) == []


def test_preview_uploads_every_list_laid_out_as_one_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The drafts beside this repository's own, each page labeled with its kind."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    result, uploads = preview_drafts(tmp_path, monkeypatch, url=str(saved))

    assert result.exit_code == 0, result.output
    [(files, _, _)] = uploads.calls
    assert "Draft" in files[f"{SLUG}/index.html"]
    # Unlinked, since the branch and the commit may never have been pushed.
    built = (
        '<span class="kind-built built"><code>foo</code>'
        ' <time datetime="2026-12-06T14:00:00Z" data-local="iso">2026-12-06 14:00 UTC</time>'
        " <code>1a2b3c4-dirty</code></span>"
    )
    assert built in files[f"{SLUG}/report.html"]
    assert built in files["index.html"]
    # The index's banner says what it is, in the corner beside what the line says.
    assert '<strong class="kind-label">Drafts site</strong>' in files["index.html"]
    assert f"{SLUG}/doc.json" not in files
    assert not (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


def test_preview_refused_builds_and_uploads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, uploads = preview_drafts(tmp_path, monkeypatch, refused="nope")

    assert result.exit_code == 1
    assert "nope" in result.output
    assert uploads.calls == []
    assert not (tmp_path / "drafts" / "site").exists()


def test_preview_without_a_drafts_list_uploads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a `drafts/` directory but no list, it says which file is missing."""
    (tmp_path / "drafts").mkdir()
    result, uploads = preview_drafts(tmp_path, monkeypatch, url=None)

    assert result.exit_code == 1
    assert "drafts/publications.toml" in result.output
    assert uploads.calls == []


def test_preview_with_a_failed_draft_uploads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreachable(*args: object, **kwargs: object) -> object:
        raise RuntimeError("Google is not answering")

    monkeypatch.setattr(build_module, "fetch", unreachable, raising=False)

    result, uploads = preview_drafts(
        tmp_path, monkeypatch, url="https://docs.google.com/document/d/abc/edit?tab=t.1"
    )

    assert result.exit_code == 1
    assert uploads.calls == []


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("/x", None),
        ("x/", None),
        ("-x", None),
        ("é", None),
        # Cut right after a hyphen.
        ("a" * 27 + "-b", None),
        # Each as `wrangler` gave it for a branch of `eta-publish`.
        ("source-name-percent-decoding", "source-name-percent-decoding"),
        ("test-builds-without-minifying", "test-builds-without-minifyin"),
    ],
)
def test_alias_is_cloudflares_or_refused(name: str, expected: str | None) -> None:
    """A long name is cut as Cloudflare cuts it, and what it does not document is refused."""
    if expected is None:
        with pytest.raises(preview.Refused):
            preview.alias(name)
    else:
        assert preview.alias(name) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "https://eta-drafts.pages.dev.example.com",
        "https://other.eta-drafts.pages.dev",
        "https://eta-drafts.pages.devx/published",
    ],
)
def test_previewed_refuses_a_host_that_is_not_production(url: str) -> None:
    with pytest.raises(preview.Refused, match="not at"):
        preview.previewed(preview.Hosts(published=url, unpublished=preview.PRODUCTION_URL), "foo")


def test_preview_builds_the_fragments_at_the_branchs_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    result, uploads = preview_drafts(tmp_path, monkeypatch, url=str(saved), branch="Fix/API")

    assert result.exit_code == 0, result.output
    [(files, branch, _)] = uploads.calls
    assert "https://fix-api.eta-drafts.pages.dev" in files[f"{SLUG}/report.html"]
    for name, text in files.items():
        if name.endswith(".html"):
            assert f"{preview.PRODUCTION_URL}" not in text, name
    assert branch == "Fix/API"


def test_preview_with_a_host_that_is_not_production_builds_and_uploads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, uploads = preview_drafts(
        tmp_path,
        monkeypatch,
        hosts=("https://example.com/published", "https://example.com"),
    )

    assert result.exit_code == 1
    assert "https://example.com" in result.output
    assert uploads.calls == []
    assert not (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / "index.html").exists()


def test_preview_leaves_the_committed_drafts_hosts_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result, _ = preview_drafts(tmp_path, monkeypatch, branch="foo")

    assert result.exit_code == 0, result.output
    assert preview.PRODUCTION_URL in (tmp_path / "drafts" / "publications.toml").read_text()


def test_ci_token_refuses_outside_github_actions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")

    with pytest.raises(preview.Refused, match="GitHub Actions"):
        preview.ci_token()
    assert os.environ["CLOUDFLARE_API_TOKEN"] == "secret"


def test_ci_token_refuses_a_missing_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", " ")

    with pytest.raises(preview.Refused, match="CLOUDFLARE_API_TOKEN"):
        preview.ci_token()


def test_ci_token_takes_the_token_out_of_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret\n")

    assert preview.ci_token() == "secret"
    assert "CLOUDFLARE_API_TOKEN" not in os.environ


API = "https://api.github.com/repos/effective-transit-alliance/eta-publish"
PULLS = f"{REPOSITORY}/pull"
MAIN = f"{REPOSITORY}/tree/main"


class GitHub(Session):
    """GitHub's API, answering each URL and query in `answers` with its JSON, and 404 otherwise,
    or 500 to everything if `down`."""

    def __init__(self, answers: list[tuple[str, dict[str, str | int], object]], down: bool) -> None:
        super().__init__()
        self.answers = answers
        self.down = down

    @override
    def get(self, url: str | bytes, **kwargs: object) -> Response:  # type: ignore[override]
        response = Response()
        response.url = str(url)
        response.status_code = 500 if self.down else 404
        for answered, params, body in self.answers:
            if not self.down and (answered, params) == (url, kwargs.get("params")):
                response.status_code = 200
                response._content = json.dumps(body).encode()
        return response


def deploy_drafts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    branch: str,
    answers: list[tuple[str, dict[str, str | int], object]] | None = None,
    down: bool = False,
    url: str = "",
) -> tuple[Result, Uploads, GitHub]:
    """`eta-publish drafts deploy --branch <branch>`, laid out as `preview_drafts` lays it out,
    with GitHub's API giving `answers`, none by default."""
    monkeypatch.chdir(tmp_path)
    write_drafts_list(tmp_path / "publications.toml", "", HOSTS)
    write_drafts_list(tmp_path / "drafts" / "publications.toml", url, HOSTS)
    uploads = Uploads()
    monkeypatch.setattr(preview, "upload", uploads)
    github = GitHub(answers or [], down)
    monkeypatch.setattr("eta_publish.provenance.Session", lambda: github)
    result = CliRunner().invoke(
        app, ["drafts", "deploy", "--branch", branch, "--no-archive", "--no-comments"]
    )
    return result, uploads, github


@pytest.mark.parametrize(("branch", "deployed"), [("main", False), ("some-change", True)])
def test_deploy_with_an_unshared_svg_keeps_the_previous_site_only_on_main(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path, branch: str, deployed: bool
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")
    document = animated_document()
    document.update({"title": FIXTURE["title"], "tabTitle": "Draft 2"})
    card = document["inlineObjects"]["io.card"]["inlineObjectProperties"]["embeddedObject"]
    card["imageProperties"]["contentUri"] = "https://x.invalid/card"
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(document))

    def denied(file_id: str) -> bytes:
        raise FetchFailed("not shared with CI")

    def picture(session: Session, url: str, **kwargs: object) -> Response:
        assert url in ("https://x.invalid/card", CARD_FILE)
        response = Response()
        response.status_code = 200
        response.headers["Content-Type"] = "image/png"
        response._content = png((10, 20, 30))
        return response

    monkeypatch.setattr("eta_publish.images.download_drive_file", denied)
    monkeypatch.setattr(Session, "get", picture)
    result, uploads, _ = deploy_drafts(tmp_path, monkeypatch, branch, down=True, url=str(saved))
    assert "boarding.svg" in result.output, result.output
    assert "not shared with CI" in result.output
    assert ("cannot deploy with missing media" in result.output) is not deployed
    assert result.exit_code == (0 if deployed else 1)
    assert len(uploads.calls) == deployed


def test_deploy_refuses_outside_github_actions_and_uploads_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")
    result, uploads, _ = deploy_drafts(tmp_path, monkeypatch, "main")

    assert result.exit_code == 1
    assert "GitHub Actions" in " ".join(result.output.split())
    assert uploads.calls == []


def full_commit_of(repo: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


def built_from(repo: Path, branch: str, link: str) -> str:
    """What a deploy's pages say it was built from, before any pull request:
    the branch linked at `link`, then when the commit was made,
    in UTC, not its committer's zone, and not the date it was authored, then the commit linked."""
    commit = (
        f'<a href="{REPOSITORY}/commit/{full_commit_of(repo)}"><code>{commit_of(repo)}</code></a>'
    )
    date = '<time datetime="2026-12-06T04:30:00Z" data-local="iso">2026-12-06 04:30 UTC</time>'
    return (
        f'<span class="kind-built built"><a href="{link}"><code>{branch}</code></a> {date} {commit}'
    )


def pull_said(number: int, title: str) -> str:
    """The pull request as a deploy's pages say it: its number, linked,
    described by its title, which is shown beside it as a tooltip."""
    return (
        f'<span class="built-pull"><a href="{PULLS}/{number}" aria-describedby="built-pull-title">'
        f'#{number}</a><span id="built-pull-title" class="built-tip" role="tooltip">{title}</span>'
        "</span></span>"
    )


def test_deploy_of_main_says_the_last_pull_request_merged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    """Along first parents to the nearest merge, past a commit pushed to `main` directly,
    and the pull request that merged it, not one that merely contains it."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")
    monkeypatch.setenv("GITHUB_TOKEN", "read-only")
    head = full_commit_of(repo)
    merge, before, merged = "m" * 40, "b" * 40, "p" * 40
    commits: list[dict[str, object]] = [
        {"sha": head, "parents": [{"sha": merge}]},
        # Listed by date, so the commits a merge brought in come between first parents.
        {"sha": merged, "parents": [{"sha": before}]},
        {"sha": merge, "parents": [{"sha": before}, {"sha": merged}]},
        {"sha": before, "parents": []},
    ]
    pulls = [
        {
            "number": 112,
            "title": "Contains it",
            "html_url": f"{PULLS}/112",
            "merge_commit_sha": "x",
        },
        {
            "number": 113,
            "title": "Put the logo on",
            "html_url": f"{PULLS}/113",
            "merge_commit_sha": merge,
        },
    ]
    answers: list[tuple[str, dict[str, str | int], object]] = [
        (f"{API}/commits", {"sha": head, "per_page": 100}, commits),
        (f"{API}/commits/{merge}/pulls", {}, pulls),
    ]
    result, uploads, github = deploy_drafts(tmp_path, monkeypatch, "main", answers)

    assert result.exit_code == 0, result.output
    [(files, deployed, _)] = uploads.calls
    assert deployed == "main"
    said = f"{built_from(repo, 'main', MAIN)} {pull_said(113, 'Put the logo on')}"
    assert said in files["index.html"]
    assert github.headers["Authorization"] == "Bearer read-only"


def test_deploy_of_a_branch_says_the_pull_request_it_is_open_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")
    pull = {"number": 115, "title": "Say what <it> is", "html_url": f"{PULLS}/115"}
    query: dict[str, str | int] = {"head": "effective-transit-alliance:Fix/API", "state": "open"}
    answers: list[tuple[str, dict[str, str | int], object]] = [(f"{API}/pulls", query, [pull])]
    result, uploads, _ = deploy_drafts(tmp_path, monkeypatch, "Fix/API", answers)

    assert result.exit_code == 0, result.output
    [(files, deployed, token)] = uploads.calls
    assert deployed == "Fix/API"
    assert token == "secret"
    branch = built_from(repo, "Fix/API", f"{REPOSITORY}/tree/Fix/API")
    said = f"{branch} {pull_said(115, 'Say what &lt;it&gt; is')}"
    assert said in files["index.html"]
    assert "secret" not in result.output


def test_deploy_with_github_down_still_deploys_saying_the_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, repo: Path
) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "secret")
    result, uploads, _ = deploy_drafts(tmp_path, monkeypatch, "main", down=True)

    assert result.exit_code == 0, result.output
    [(files, _, _)] = uploads.calls
    assert f"{built_from(repo, 'main', MAIN)}</span>" in files["index.html"]
    assert "GitHub's API failed" in " ".join(result.output.split())
