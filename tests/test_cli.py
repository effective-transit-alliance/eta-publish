"""The command line itself, apart from what any one command does."""

from pathlib import Path
from typing import NamedTuple

import pytest
from typer.testing import CliRunner

from eta_publish.__main__ import app
from eta_publish.site import Publication, Site


@pytest.mark.parametrize(
    ("args", "usage"),
    [
        ([], "Usage: eta-publish [OPTIONS] COMMAND"),
        (["drafts"], "Usage: eta-publish drafts [OPTIONS] COMMAND"),
        (["one"], "Usage: eta-publish one [OPTIONS] {DOC}"),
        (["add"], "Usage: eta-publish add [OPTIONS] {URL}"),
        (["drafts", "site"], "Usage: eta-publish drafts site [OPTIONS] {DIR}"),
    ],
)
def test_with_nothing_to_do_it_prints_its_help(args: list[str], usage: str) -> None:
    """A command group has no action of its own, and nor does a command missing a required
    argument, so each says what it takes rather than only that something is missing."""
    result = CliRunner().invoke(app, args, prog_name="eta-publish")

    assert usage in result.output
    assert "Missing" not in result.output
    # Help, as `-h` prints it, which is more than the usage line an error shows.
    assert "-h, --help" in result.output


SITE_TABLE = (
    '[site]\npublished = "https://example.invalid/p"\nunpublished = "https://example.invalid/u"\n'
)


def entry(name: str, url: str) -> str:
    return f'\n[[report]]\nname = "{name}"\ntab = "Tab"\nurl = "{url}"\npublished = "draft"\n'


class OneBuild(NamedTuple):
    publications: list[Publication]
    outdir: Path
    listed: list[Publication]


def run_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], *, drafts: bool = True
) -> OneBuild:
    """`one` run in a checkout laid out as a real one is, with `publish` replaced by a recorder."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "publications.toml").write_text(SITE_TABLE + entry("Public", "https://x.invalid/a"))
    if drafts:
        (tmp_path / "drafts").mkdir()
        (tmp_path / "drafts" / "publications.toml").write_text(
            SITE_TABLE + entry("Three Door Buses", "https://x.invalid/b")
        )
    calls: list[OneBuild] = []

    def record(publications: list[Publication], outdir: Path, *_: object, **kw: object) -> Site:
        listed = kw["listed"]
        assert isinstance(listed, list)
        calls.append(OneBuild(publications, outdir, listed))
        return Site(built=[], failed=[])

    monkeypatch.setattr("eta_publish.__main__.publish", record)
    result = CliRunner().invoke(app, ["one", *args], prog_name="eta-publish")
    assert result.exit_code == 0, result.output
    return calls[0]


def test_one_builds_a_draft_found_by_name_into_the_drafts_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = run_one(tmp_path, monkeypatch, ["three door buses"])

    assert [p.url for p in build.publications] == ["https://x.invalid/b"]
    assert build.publications[0].name == "Three Door Buses"
    assert build.outdir == Path("drafts/site")
    assert [p.name for p in build.listed] == ["Three Door Buses"]


def test_one_builds_a_public_name_into_the_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = run_one(tmp_path, monkeypatch, ["Public"])

    assert build.outdir == Path("site")
    assert [p.name for p in build.listed] == ["Public"]


def test_one_builds_a_draft_into_the_outdir_it_is_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = run_one(tmp_path, monkeypatch, ["Three Door Buses", "-o", "out"])

    assert build.publications[0].name == "Three Door Buses"
    assert build.outdir == Path("out")


def test_one_given_a_list_looks_in_that_list_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = run_one(tmp_path, monkeypatch, ["Three Door Buses", "-p", "publications.toml"])

    assert build.publications == [Publication(url="Three Door Buses")]
    assert build.outdir == Path("site")


def test_one_without_drafts_takes_an_unlisted_name_as_the_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = run_one(tmp_path, monkeypatch, ["Three Door Buses"], drafts=False)

    assert build.publications == [Publication(url="Three Door Buses")]
    assert build.outdir == Path("site")
