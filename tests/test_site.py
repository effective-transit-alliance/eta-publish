"""Building more than one publication into one site.

The single-document path is covered everywhere else.
What matters here is what only appears with several:
where each publication lands,
that one failure does not take the others with it,
and that the index says so.
"""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from threading import Barrier

import docs_json
import pytest
from docs_json import dated
from paths import FIXTURE_DIR, HOST, HOSTS, named_images
from PIL import Image as Pillow
from test_conventions import build, field, image, para
from typer import Exit
from typer.testing import Result

from eta_publish import console
from eta_publish.build import (
    FOUND_KIND,
    IMAGES_JSON,
    BuildOptions,
    _is_found,
    has_its_figures,
    read_image_index,
    require_image_index,
    write_image_index,
)
from eta_publish.build_cache import build_cache_dir
from eta_publish.check_names import Check
from eta_publish.docs_json import JsonObject
from eta_publish.emit.html import banner_markup, publication_page
from eta_publish.naming import (
    ASSET_DIR,
    IMAGE_DIR,
    PRINT_DIR,
    UNPUBLISHED_DIR,
    WEB_DIR,
    avatar_name,
)
from eta_publish.nodes import Document, Image
from eta_publish.parse import parse
from eta_publish.site import (
    Built,
    Failed,
    Hosts,
    Kind,
    PathTaken,
    Placing,
    Publication,
    Published,
    Site,
    add_publication,
    build_site,
    canonical,
    check_kind,
    clashes,
    index_page,
    kind_banner,
    listed_publication,
    load_hosts,
    load_publications,
    publication_kind,
    publication_path,
    reusable,
    saved_responses,
    social_image,
)

FIXTURE = json.loads((FIXTURE_DIR / "doc.json").read_text())


SLUG = "reports/digging-out-deep-hole-sas-west"


def seed_image_index(out: Path) -> None:
    """Give a build that skips the download the record it now requires.

    A real run has one because a real run downloaded once and left it there.
    A test that builds into an empty directory has to say so itself.
    """
    dest = out / SLUG
    dest.mkdir(parents=True, exist_ok=True)
    (dest / IMAGES_JSON).write_text((FIXTURE_DIR / IMAGES_JSON).read_text())


@pytest.fixture
def doc() -> Document:
    return parse(FIXTURE)


def test_a_brief_is_built_as_a_report_with_a_warning(doc: Document) -> None:
    doc.meta["URL"] = "/briefs/too-damn-loud"
    check_kind(doc)
    assert "built as a report" in str(doc.warnings[-1])
    doc.warnings.clear()
    doc.meta["URL"] = "/reports/x"
    check_kind(doc)
    assert not doc.warnings


def test_a_path_under_no_kind_is_refused(doc: Document) -> None:
    """Built as either kind, it is a guess about which one it is."""
    doc.meta["URL"] = "/news/x"
    with pytest.raises(ValueError, match="report or a statement"):
        publication_kind(doc)


def test_a_publication_with_no_url_is_refused(doc: Document) -> None:
    """A slug of the headline is a plausible path and not the published one,
    so guessing one publishes the publication at the wrong URL, quietly."""
    doc.meta.pop("URL", None)
    doc.title = "Digging Out of a Very Deep Hole"
    with pytest.raises(ValueError, match="no `URL:` line"):
        publication_path(doc)


def test_a_document_with_no_header_is_told_that_and_not_about_its_url(doc: Document) -> None:
    """A `Header` line styled as body text is not a `Header` section,
    so every line under it, the `URL:` one included, is read as prose.
    Reporting the missing URL sends whoever reads it looking for a line
    that is sitting right there in the document."""
    doc.meta.clear()
    doc.has_header = False
    with pytest.raises(ValueError, match="no `Header` section"):
        publication_path(doc)


def test_publications_are_read_from_the_list(tmp_path: Path) -> None:
    path = tmp_path / "publications.toml"
    path.write_text(
        '[[report]]\nname = "SAS West"\ntab = "Draft 2"\nurl = "https://example.invalid/a"\n'
        'published = "draft"\n'
        '\n[[statement]]\nname = "Deinterlining"\ntab = "Tab 1"\nurl = "https://example.invalid/b"\n'
        'published = "draft"\n'
        '\n[[report]]\nname = "Automated"\ntab = "T"\nurl = "https://example.invalid/c"\n'
        'published = "automated"\n'
    )
    assert load_publications(path) == [
        Publication(
            url="https://example.invalid/a", name="SAS West", tab="Draft 2", kind=Kind.REPORT
        ),
        Publication(
            url="https://example.invalid/b", name="Deinterlining", tab="Tab 1", kind=Kind.STATEMENT
        ),
        Publication(
            url="https://example.invalid/c",
            name="Automated",
            tab="T",
            kind=Kind.REPORT,
            published=Published.AUTOMATED,
        ),
    ]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (
            '[[brief]]\nname = "A"\ntab = "B"\nurl = "u"\npublished = "draft"\n',
            "{path}: `brief` is not a heading",
        ),
        ('[extra]\nname = "A"\n', "`extra` is not a heading"),
        ('stray = "A"\n', "`stray` is not a heading"),
        (
            '[report]\nname = "A"\ntab = "B"\nurl = "u"\npublished = "draft"\n',
            "`report` must be written `\\[\\[report\\]\\]`",
        ),
        ('[[report]]\nname = "Nameless"\n', "no `url`"),
    ],
)
def test_a_malformed_list_is_an_error_not_skipped(tmp_path: Path, text: str, message: str) -> None:
    """`[[reports]]` for `[[report]]` would otherwise build nothing, and say nothing."""
    path = tmp_path / "publications.toml"
    path.write_text(text)
    with pytest.raises(ValueError, match=message.format(path=path)):
        load_publications(path)


def test_the_site_table_is_not_an_unknown_heading(tmp_path: Path) -> None:
    path = tmp_path / "publications.toml"
    path.write_text('[site]\npublished = "https://a.example"\n')
    assert load_publications(path) == []


@pytest.mark.parametrize("blank", ["name", "tab"])
def test_an_entry_that_names_nothing_disagrees_like_any_other(tmp_path: Path, blank: str) -> None:
    """A blank field needs no rule of its own: no document is named nothing,
    so the comparison that catches a wrong name catches a missing one."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    fields = {"name": "Digging Out of a Very Deep Hole", "tab": "Draft 2"}
    fields[blank] = ""
    site = build_site(
        [Publication(url=str(saved), name=fields["name"], tab=fields["tab"])],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert not site.built
    # An empty marked span, which is what a name that is not there looks like.
    assert "``" in site.failed[0].error


def test_an_entry_in_the_wrong_table_disagrees(tmp_path: Path) -> None:
    """The fixture is under `/reports/`, so listing it as a statement is wrong about it."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    site = build_site(
        [
            Publication(
                url=str(saved),
                name="Digging Out of a Very Deep Hole",
                tab="Draft 2",
                kind=Kind.STATEMENT,
            )
        ],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert not site.built
    assert "lists this as a `statement`, but its `URL:` line makes it a `report`" in (
        site.failed[0].error
    )


def test_one_finds_a_publication_by_its_name_in_any_case(tmp_path: Path) -> None:
    path = tmp_path / "publications.toml"
    path.write_text(
        '[[report]]\nname = "IBX Automation"\ntab = "Live"\nurl = "https://example.invalid/b"\n'
        'published = "draft"\n'
    )
    assert listed_publication("ibx automation", path) == Publication(
        url="https://example.invalid/b", name="IBX Automation", tab="Live", kind=Kind.REPORT
    )


def test_one_takes_anything_unlisted_as_the_document_itself(tmp_path: Path) -> None:
    path = tmp_path / "publications.toml"
    path.write_text(
        '[[report]]\nname = "IBX"\ntab = "Live"\nurl = "https://example.invalid/b"\n'
        'published = "draft"\n'
    )
    assert listed_publication("https://example.invalid/c", path) == Publication(
        url="https://example.invalid/c"
    )
    assert listed_publication("x", tmp_path / "missing.toml") == Publication(url="x")


def test_one_refuses_a_name_two_entries_share(tmp_path: Path) -> None:
    path = tmp_path / "publications.toml"
    path.write_text(
        '[[report]]\nname = "IBX"\ntab = "A"\nurl = "https://example.invalid/a"\n'
        'published = "draft"\n'
        '\n[[report]]\nname = "IBX"\ntab = "B"\nurl = "https://example.invalid/b"\n'
        'published = "draft"\n'
    )
    with pytest.raises(ValueError, match="more than one"):
        listed_publication("IBX", path)


@pytest.mark.parametrize("published", ["", 'published = ""\n', 'published = "live"\n'])
def test_an_entry_that_does_not_say_how_it_is_published_is_an_error(
    tmp_path: Path, published: str
) -> None:
    """Either default would be wrong about some publication:
    a draft taken as live is hosted, and a live one taken as a draft loses its pictures."""
    path = tmp_path / "publications.toml"
    path.write_text(f'[[report]]\nname = "A"\ntab = "B"\nurl = "u"\n{published}')
    with pytest.raises(ValueError, match="not one of `automated`, `manual`, `draft`"):
        load_publications(path)


def test_add_names_an_entry_from_the_document(tmp_path: Path) -> None:
    """The whole point of the command: the two names come off the document,
    not off a person reading them out of Drive."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "title": "IBX Automation", "tabTitle": "Live version"}))
    path = tmp_path / "publications.toml"
    path.write_text(
        '# a comment worth keeping\n\n[[report]]\nname = "A"\ntab = "B"\nurl = "u"\n'
        'published = "draft"\n'
    )

    added = add_publication(str(saved), path)
    assert added == Publication(
        url=str(saved), name="IBX Automation", tab="Live version", kind=Kind.REPORT
    )
    assert "# a comment worth keeping" in path.read_text()
    assert load_publications(path)[-1] == added
    assert added.published is Published.DRAFT


def test_add_refuses_a_document_that_names_no_tab(tmp_path: Path) -> None:
    """It cannot write down an answer the document does not give,
    and writing an empty one down is what `load_publications` refuses."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "title": "Titled", "tabTitle": ""}))
    path = tmp_path / "publications.toml"
    path.write_text('[[report]]\nname = "A"\ntab = "B"\nurl = "u"\npublished = "draft"\n')
    with pytest.raises(ValueError, match="no `tab`"):
        add_publication(str(saved), path)
    assert len(load_publications(path)) == 1


def test_add_says_which_tabs_there_are_when_the_url_names_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A URL pasted without its `?tab=` id is the mistake this command exists
    to survive, and the answer is the list of tabs `TabNotFound` carries,
    not the traceback it used to be printed as."""
    from typer.testing import CliRunner

    from eta_publish import site
    from eta_publish.__main__ import app
    from eta_publish.fetch import TabNotFound

    def no_tab(ref: str, suggestions: str = "rejected") -> object:
        raise TabNotFound("this document has 2 tabs; pass the URL including\n  t.a  Live version")

    monkeypatch.setattr(site, "load", no_tab)
    path = tmp_path / "publications.toml"
    path.write_text('[[report]]\nname = "A"\ntab = "B"\nurl = "u"\npublished = "draft"\n')

    result = CliRunner().invoke(app, ["add", "https://example.invalid/d/x", "-p", str(path)])
    assert result.exit_code != 0
    assert "t.a  Live version" in result.output
    assert len(load_publications(path)) == 1


PUBLIC_LIST = '[[report]]\nname = "A"\ntab = "B"\nurl = "u"\npublished = "manual"\n'
"""A public `publications.toml` that a draft added elsewhere leaves as it is."""


def add(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *args: str,
    drafts_dir: bool = True,
    drafts_listed: bool = True,
) -> Result:
    """`eta-publish add` of a saved document, in a checkout with or without `drafts/` in it."""
    from typer.testing import CliRunner

    from eta_publish.__main__ import app

    monkeypatch.chdir(tmp_path)
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "title": "IBX Automation", "tabTitle": "Live version"}))
    (tmp_path / "publications.toml").write_text(PUBLIC_LIST)
    if drafts_dir:
        (tmp_path / "drafts").mkdir()
    if drafts_listed:
        (tmp_path / "drafts" / "publications.toml").write_text(
            f'[site]\npublished = "{HOSTS.published}"\nunpublished = "{HOSTS.unpublished}"\n'
        )
    return CliRunner().invoke(app, ["add", str(saved), *args])


def test_add_adds_a_draft_to_the_drafts_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A draft added by mistake stays private, and one added to `publications.toml` does not."""
    result = add(tmp_path, monkeypatch)

    assert result.exit_code == 0, result.output
    [added] = load_publications(tmp_path / "drafts" / "publications.toml")
    assert added.name == "IBX Automation"
    assert added.published is Published.DRAFT
    assert (tmp_path / "publications.toml").read_text() == PUBLIC_LIST
    assert "drafts/publications.toml: added" in result.stderr


@pytest.mark.parametrize("drafts_dir", [False, True])
def test_add_without_the_drafts_list_adds_nowhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drafts_dir: bool
) -> None:
    """Never the public list instead, which is the mistake the default is there to avoid,
    and the refusal says both ways to go on: clone the drafts, or name the public list."""
    result = add(tmp_path, monkeypatch, drafts_dir=drafts_dir, drafts_listed=False)

    assert result.exit_code != 0
    assert "clone `eta-drafts` as `drafts/`" in result.output
    assert "`-p publications.toml`" in result.output
    assert (tmp_path / "publications.toml").read_text() == PUBLIC_LIST
    assert not (tmp_path / "drafts" / "publications.toml").exists()


def test_add_to_the_public_list_is_asked_for_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`-p publications.toml` adds there as `add` always did, `drafts/` or not."""
    result = add(
        tmp_path, monkeypatch, "-p", "publications.toml", drafts_dir=False, drafts_listed=False
    )

    assert result.exit_code == 0, result.output
    added = load_publications(tmp_path / "publications.toml")[-1]
    assert added.name == "IBX Automation"
    assert added.published is Published.DRAFT


def test_a_title_with_a_quotation_mark_stays_one_string(tmp_path: Path) -> None:
    saved = tmp_path / "doc.json"
    saved.write_text(
        json.dumps({**FIXTURE, "title": 'The "Deep Hole" Publication', "tabTitle": "D2"})
    )
    path = tmp_path / "publications.toml"
    path.write_text('[[report]]\nname = "A"\ntab = "B"\nurl = "u"\npublished = "draft"\n')
    add_publication(str(saved), path)
    assert load_publications(path)[-1].name == 'The "Deep Hole" Publication'


def test_one_failure_does_not_stop_the_others(tmp_path: Path) -> None:
    # Named as the entry below names it, and with a tab title to confirm:
    # this test is about a fetch failure, not about a wrong entry.
    good = tmp_path / "good.json"
    good.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    # Unreadable rather than absent:
    # a path that does not exist is taken for a document reference
    # and would reach for the network, and the test suite never does that.
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    publications = [
        Publication(url=str(broken), name="gone", tab="Draft 2"),
        Publication(url=str(good), name="Digging Out of a Very Deep Hole", tab="Draft 2"),
    ]
    seed_image_index(tmp_path / "site")
    site = build_site(
        publications,
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert [f.publication.name for f in site.failed] == ["gone"]
    assert [b.publication.name for b in site.built] == ["Digging Out of a Very Deep Hole"]
    assert (tmp_path / "site" / site.built[0].path / "report.html").exists()


def test_a_whole_site_replaces_the_site_but_keeps_a_publication_that_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What no publication wrote this time is gone, unless its publication could not be built.

    A site missing a publication beats no site, and the last copy of it beats a missing one.
    """
    import eta_publish.build as build
    from eta_publish.publish import Suggestions, publish

    def unreachable(*args: object, **kwargs: object) -> object:
        raise RuntimeError("Google is not answering")

    monkeypatch.setattr(build, "fetch", unreachable)
    root = tmp_path / "site"
    out = root / UNPUBLISHED_DIR
    seed_image_index(out)
    kept = out / "reports" / "kept"
    kept.mkdir(parents=True)
    (kept / "doc.json").write_text(json.dumps({"documentId": "abc", "tabId": "t.1"}))
    (kept / "report.html").write_text("the last build of a publication that failed")
    (out / "reports" / "dropped").mkdir()
    (out / "reports" / "dropped" / "report.html").write_text("no publication writes this any more")
    good = tmp_path / "good.json"
    good.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    publications = [
        Publication(url="https://docs.google.com/document/d/abc/edit?tab=t.1"),
        Publication(url=str(good), name="Digging Out of a Very Deep Hole", tab="Draft 2"),
    ]

    site = publish(
        publications,
        root,
        Suggestions.REJECTED,
        False,
        False,
        False,
        archive=False,
        whole=True,
        hosts=HOSTS,
    )

    assert [failed.publication for failed in site.failed] == publications[:1]
    assert (kept / "report.html").read_text() == "the last build of a publication that failed"
    assert not (out / "reports" / "dropped").exists()
    assert (out / SLUG / "report.html").is_file()
    assert [p.name for p in tmp_path.iterdir() if "building" in p.name] == []


def test_one_publication_replaces_only_its_own_directory(tmp_path: Path) -> None:
    from eta_publish.publish import Suggestions, publish

    root = tmp_path / "site"
    out = root / UNPUBLISHED_DIR
    seed_image_index(out)
    (out / SLUG / "stale.html").write_text("written by an older build of this publication")
    (out / "reports" / "other").mkdir()
    (out / "reports" / "other" / "report.html").write_text("another publication's")
    good = tmp_path / "good.json"
    good.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))

    publish(
        [Publication(url=str(good))],
        root,
        Suggestions.REJECTED,
        False,
        False,
        False,
        archive=False,
        hosts=HOSTS,
    )

    assert not (out / SLUG / "stale.html").exists()
    assert (out / SLUG / "report.html").is_file()
    assert (out / "reports" / "other" / "report.html").read_text() == "another publication's"


def test_one_publication_that_fails_keeps_the_shared_assets(tmp_path: Path) -> None:
    """A build of one publication that fails says so and leaves the last build's assets,
    which the pages already published link, rather than crashing on assets it never wrote.
    """
    assets = tmp_path / "site" / UNPUBLISHED_DIR / ASSET_DIR
    assets.mkdir(parents=True)
    (assets / "page.css").write_text("what the last build wrote")

    site, _ = docs_json.build(
        tmp_path, {"title": "A draft", "body": {"content": [para("No header here.")]}}
    )

    assert not site.built
    assert [f.error for f in site.failed] == [
        "no `Header` section, so nothing says where this publishes; "
        "add one, styling its heading as a heading rather than as body text"
    ]
    assert (assets / "page.css").read_text() == "what the last build wrote"


def placed(doc: Document, *paths: str) -> list[Built]:
    """A publication built at each of `paths`, named for its place in the list."""
    return [
        Built(publication=Publication(url=f"doc{i}", name=f"Doc {i}", tab="Draft"), doc=doc, path=p)
        for i, p in enumerate(paths)
    ]


@pytest.mark.parametrize(
    ("paths", "said"),
    [
        (
            ("reports/a", "reports/b", "reports/a"),
            "`Doc 0` (tab `Draft`) and `Doc 2` (tab `Draft`) are both at `/reports/a`",
        ),
        (("reports/a", "reports/a/b"), "`/reports/a/b` is inside `/reports/a`"),
        (("reports/a/b", "reports/a"), "`/reports/a/b` is inside `/reports/a`"),
    ],
)
def test_two_publications_at_one_path_clash(
    doc: Document, paths: tuple[str, ...], said: str
) -> None:
    found = clashes([(None, placed(doc, *paths))])
    assert len(found) == 1
    assert said in found[0]


def test_a_path_that_only_starts_with_another_does_not_clash(doc: Document) -> None:
    """A directory, not a string: `reports/ab` is beside `reports/a`, not in it."""
    assert clashes([(None, placed(doc, "reports/a", "reports/ab", "statements/a"))]) == []


def test_a_path_claimed_second_is_refused_and_named_in_list_order() -> None:
    """Whichever claims first, the refusal names the two as the list does."""
    first = Publication(url="doc0", name="First")
    second = Publication(url="doc1", name="Second")
    placing = Placing()
    placing.claim(1, second, "reports/a")
    # The same publication again, as a build that fetches the document twice for its images does.
    placing.claim(1, second, "reports/a")
    with pytest.raises(PathTaken) as refused:
        placing.claim(0, first, "reports/a/b")
    assert str(refused.value) == (
        "`First` at `/reports/a/b` and `Second` at `/reports/a`: "
        "`/reports/a/b` is inside `/reports/a`"
    )
    placing.claim(0, first, "reports/ab")


def test_two_documents_at_one_path_are_refused_before_anything_is_put_in_place(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Whichever claims the path second writes nothing, and nothing is installed.

    Both are held once parsed until the other is too, which is the order that
    had both write into one directory at once: one of them would then fail,
    reading a file the other was halfway through rewriting, rather than clash.
    """
    from eta_publish import build as build_module
    from eta_publish.publish import Suggestions, publish

    parsed = Barrier(2, timeout=10)

    def parse_and_wait(document: JsonObject) -> Document:
        doc = parse(document)
        parsed.wait()
        return doc

    # The first thing a build writes into its directory, given a last build to carry over.
    wrote = []
    carry_over = build_module.carry_over

    def carry_over_and_count(previous: Path, dest: Path, doc: Document) -> None:
        wrote.append(dest)
        carry_over(previous, dest, doc)

    monkeypatch.setattr(build_module, "parse", parse_and_wait)
    monkeypatch.setattr(build_module, "carry_over", carry_over_and_count)

    root = tmp_path / "site"
    out = root / UNPUBLISHED_DIR
    seed_image_index(out)
    (out / SLUG / "report.html").write_text("the last build")
    publications = []
    for i, name in enumerate(["First", "Second"]):
        saved = tmp_path / f"{name}.json"
        saved.write_text(
            json.dumps({**FIXTURE, "documentId": f"doc{i}", "title": name, "tabTitle": "Draft 2"})
        )
        publications.append(Publication(url=str(saved), name=name, tab="Draft 2"))

    with pytest.raises(Exit):
        publish(
            publications,
            root,
            Suggestions.REJECTED,
            False,
            False,
            False,
            archive=False,
            whole=True,
            hosts=HOSTS,
        )

    said = " ".join(capsys.readouterr().err.split())
    assert f"`First` (tab `Draft 2`) and `Second` (tab `Draft 2`) are both at `/{SLUG}`" in said
    assert len(wrote) == 1
    assert (out / SLUG / "report.html").read_text() == "the last build"
    assert [p.name for p in tmp_path.iterdir() if "building" in p.name] == []


def write_list(path: Path, url: str, *, site: bool = True, listed: bool = True) -> None:
    """A list of one publication, with the `[site]` every list must have."""
    path.parent.mkdir(parents=True, exist_ok=True)
    hosts = f'[site]\npublished = "{HOSTS.published}"\nunpublished = "{HOSTS.unpublished}"\n\n'
    path.write_text(
        (hosts if site else "")
        + (
            "[[report]]\n"
            + 'name = "Digging Out of a Very Deep Hole"\n'
            + 'tab = "Draft 2"\n'
            + f'url = "{url}"\n'
            + 'published = "draft"\n'
            if listed
            else ""
        )
    )


def build_everything(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *args: str,
    drafts: bool = True,
    drafts_dir: bool = True,
    drafts_site: bool = True,
    drafts_listed: bool = True,
    docs_url: bool = False,
) -> Result:
    """`eta-publish all` in a directory laid out as a checkout with `drafts/` cloned in it."""
    from typer.testing import CliRunner

    from eta_publish.__main__ import app

    monkeypatch.chdir(tmp_path)
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    # A Google Doc, for a build that has to go to the network to make anything of it.
    main = "https://docs.google.com/document/d/abc/edit?tab=t.1" if docs_url else str(saved)
    write_list(tmp_path / "publications.toml", main)
    write_list(tmp_path / "other.toml", main)
    if drafts_dir:
        (tmp_path / "drafts").mkdir()
    if drafts and drafts_dir:
        write_list(
            tmp_path / "drafts" / "publications.toml",
            str(saved),
            site=drafts_site,
            listed=drafts_listed,
        )
    for site in ("site", "drafts/site", "out", "elsewhere"):
        if site.startswith("drafts/") and not drafts_dir:
            continue
        seed_image_index(tmp_path / site / UNPUBLISHED_DIR)
    return CliRunner().invoke(app, ["all", "--no-images", "--no-archive", "--no-comments", *args])


def test_all_builds_the_drafts_beside_the_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = build_everything(tmp_path, monkeypatch)

    assert result.exit_code == 0, result.output
    assert (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()
    assert (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()


def test_all_without_a_drafts_directory_builds_only_the_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CI has no `drafts/` at all, and builds the site and nothing else, silently."""
    result = build_everything(tmp_path, monkeypatch, drafts_dir=False)

    assert result.exit_code == 0, result.output
    assert "drafts" not in result.output
    assert (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()
    assert not (tmp_path / "drafts").exists()


def test_all_with_a_drafts_directory_but_no_list_is_an_error_and_builds_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A clone of `eta-drafts` without its list is broken, not something to build around."""
    result = build_everything(tmp_path, monkeypatch, drafts=False)

    assert result.exit_code != 0
    assert "drafts/publications.toml" in result.output
    assert not (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


@pytest.mark.parametrize(
    "args",
    [
        ["-o", "out"],
        ["other.toml"],
        # Absolute, because `biome` is run from the repository, not from where the build is.
        ["--into", "elsewhere"],
    ],
)
def test_all_builds_the_drafts_only_for_the_committed_list_and_site(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    args = [str(tmp_path / a) if a == "elsewhere" else a for a in args]
    result = build_everything(tmp_path, monkeypatch, *args)

    assert result.exit_code == 0, result.output
    assert not (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


def test_all_builds_the_drafts_when_the_committed_list_and_site_are_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """By where they are, so naming the defaults is the same build as leaving them out."""
    result = build_everything(tmp_path, monkeypatch, "publications.toml", "-o", "site")

    assert result.exit_code == 0, result.output
    assert (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()


def test_all_with_drafts_builds_only_the_drafts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = build_everything(tmp_path, monkeypatch, "--drafts")

    assert result.exit_code == 0, result.output
    assert (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()
    assert not (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


@pytest.mark.parametrize("args", [["other.toml"], ["-o", "out"]])
def test_all_with_drafts_and_a_list_or_site_is_an_error_and_builds_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    """The drafts have their own list and site, so naming another is a contradiction."""
    result = build_everything(tmp_path, monkeypatch, "--drafts", *args)

    assert result.exit_code != 0
    assert "--drafts" in result.output
    assert not (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


def test_all_with_drafts_but_no_drafts_directory_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = build_everything(tmp_path, monkeypatch, "--drafts", drafts_dir=False)

    assert result.exit_code != 0
    assert "no `drafts/`" in " ".join(result.output.split())
    assert not (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


def test_all_with_drafts_but_no_drafts_list_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = build_everything(tmp_path, monkeypatch, "--drafts", drafts=False)

    assert result.exit_code != 0
    assert "drafts/publications.toml" in result.output


def test_a_publication_failing_in_the_site_does_not_keep_the_drafts_from_being_built(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import eta_publish.build as build

    def unreachable(*args: object, **kwargs: object) -> object:
        raise RuntimeError("Google is not answering")

    monkeypatch.setattr(build, "fetch", unreachable)
    result = build_everything(tmp_path, monkeypatch, docs_url=True)

    assert result.exit_code == 1
    assert (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()


def test_all_with_an_empty_drafts_list_builds_the_site_and_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The drafts list keeps its `[site]`, and nothing listed in it builds nothing."""
    result = build_everything(tmp_path, monkeypatch, drafts_listed=False)

    assert result.exit_code == 0, result.output
    assert (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").is_file()
    assert not (tmp_path / "drafts" / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


def test_a_mistake_in_the_drafts_list_is_found_before_the_site_is_built(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = build_everything(tmp_path, monkeypatch, drafts_site=False)

    assert result.exit_code != 0
    assert "[site]" in result.output
    assert not (tmp_path / "site" / UNPUBLISHED_DIR / SLUG / "report.html").exists()


@pytest.mark.parametrize(
    ("hosted", "src"),
    [
        (
            True,
            f'src="{HOST}/reports/digging-out-deep-hole-sas-west/images/',
        ),
        (False, 'src="images/'),
    ],
)
def test_the_fragment_links_its_images_where_the_site_serves_them(
    tmp_path: Path, hosted: bool, src: str
) -> None:
    """Squarespace names every upload by a hash, so the fragment links the site's copies."""
    out = tmp_path / "site"
    seed_image_index(out)
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(FIXTURE))
    options = BuildOptions(
        images=False,
        archive=False,
        hosted_media=hosted,
        unpublished_url=HOSTS.unpublished,
        published_url=HOSTS.published,
    )
    site = build_site([Publication(url=str(saved))], out, options)
    fragment = (out / site.built[0].path / "report.partial.html").read_text()
    assert src in fragment
    # The page is served beside its images either way.
    assert 'src="images/' in (out / site.built[0].path / "report.html").read_text()


def test_a_draft_with_only_its_header_filled_in_builds(tmp_path: Path) -> None:
    """As a new draft is, from the template, before anything is written: no headline, no text."""
    content = docs_json.header({"Social Title Card": None})[:-1]
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**docs_json.drafted([]), "body": {"content": content}}))
    out = tmp_path / "site"
    options = BuildOptions(
        images=False,
        archive=False,
        unpublished_url=HOSTS.unpublished,
        published_url=HOSTS.published,
    )
    site = build_site([Publication(url=str(saved))], out, options)
    assert site.failed == []
    written = out / site.built[0].path
    for name in ("report.html", "report.partial.html", "report.md"):
        assert (written / name).is_file()


def test_a_wrong_entry_leaves_no_files_behind(tmp_path: Path) -> None:
    """A publication that failed its own check must not leave a published directory:
    the next run compares against it and finds nothing wrong."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "tabTitle": "Draft 2"}))
    out = tmp_path / "site"
    site = build_site(
        [Publication(url=str(saved), name="Some Other Document", tab="Draft 2")],
        out,
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert not site.built
    assert "the document is named" in site.failed[0].error
    assert not list(out.rglob("report.html"))


def test_offline_builds_from_the_saved_response(tmp_path: Path) -> None:
    """The same bytes as the build that fetched it, without fetching anything:
    a `fetch` reached for here would be a network call in a run asked for none."""
    import eta_publish.build as build_module

    out = tmp_path / "site"
    written = out / "reports" / "digging-out-deep-hole-sas-west"
    written.mkdir(parents=True)
    # A directory that is not a saved response is passed over: unreadable, or saying nothing.
    for name, text in (("broken", "{not json"), ("anonymous", "{}")):
        (out / "reports" / name).mkdir(parents=True)
        (out / "reports" / name / "doc.json").write_text(text)
    (written / "doc.json").write_text(
        json.dumps(
            {
                **FIXTURE,
                "documentId": "abc",
                "tabId": "t.1",
                "tabTitle": "Draft 2",
                "suggestions": "rejected",
            }
        )
    )
    publication = Publication(
        url="https://docs.google.com/document/d/abc/edit?tab=t.1",
        name="Digging Out of a Very Deep Hole",
        tab="Draft 2",
    )

    def boom(*args: object, **kwargs: object) -> None:
        raise AssertionError("offline reached for the network")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(build_module, "fetch", boom, raising=False)
    seed_image_index(out)
    site = build_site(
        [publication],
        out,
        BuildOptions(
            images=False,
            offline=True,
            comments=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    monkeypatch.undo()
    assert [b.path for b in site.built] == ["reports/digging-out-deep-hole-sas-west"]
    assert list(saved_responses(out).values()) == [written]


def test_offline_refuses_a_response_read_the_other_way(tmp_path: Path) -> None:
    """A fetch would go and get the other one. Offline cannot, so it says so
    rather than publishing the document the last build happened to read."""
    out = tmp_path / "site"
    written = out / "reports" / "digging-out-deep-hole-sas-west"
    written.mkdir(parents=True)
    (written / "doc.json").write_text(
        json.dumps({**FIXTURE, "documentId": "abc", "tabId": "t.1", "suggestions": "rejected"})
    )
    site = build_site(
        [Publication(url="https://docs.google.com/document/d/abc/edit?tab=t.1", name="A", tab="B")],
        out,
        BuildOptions(
            offline=True,
            suggestions="accepted",
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert not site.built
    assert "needs a fetch" in site.failed[0].error


def test_offline_says_which_publication_it_has_nothing_saved_for(tmp_path: Path) -> None:
    """Fetching one document in a run asked to fetch nothing is worse than saying so."""
    site = build_site(
        [Publication(url="https://docs.google.com/document/d/abc/edit?tab=t.1", name="A", tab="B")],
        tmp_path / "site",
        BuildOptions(
            offline=True,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert not site.built
    assert "nothing saved" in site.failed[0].error


def test_publications_are_built_at_once_and_reported_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doc: Document
) -> None:
    """A list of publications reads as the list it is, whatever order Google answers in,
    and the whole point is that one publication's wait is not another's."""
    import time

    import eta_publish.site as site_module

    SLOW = 0.3
    order = ["slow", "quick"]

    def build(ref: str, *args: object, **kwargs: object) -> tuple[Document, str]:
        if ref.endswith("slow"):
            time.sleep(SLOW)
        return doc, f"reports/{ref.rsplit('/', 1)[-1]}"

    monkeypatch.setattr(site_module, "build_one", build)
    publications = [Publication(url=f"https://example.invalid/{name}") for name in order]

    started = time.perf_counter()
    site = build_site(
        publications,
        tmp_path / "site",
        options=BuildOptions(unpublished_url=HOSTS.unpublished, published_url=HOSTS.published),
    )
    elapsed = time.perf_counter() - started

    assert [b.path for b in site.built] == ["reports/slow", "reports/quick"]
    # The quick one did not wait its turn behind the slow one.
    # Two sleeps is what sequential costs, one is the floor, and the bound is
    # nearer the floor than the ceiling without being a stopwatch:
    # a loaded runner may be slow, but it cannot make two waits into one.
    assert elapsed < 2 * SLOW


def test_a_note_says_which_publication_it_is_about(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    doc: Document,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Several publications are built at once and each writes as it goes,
    so a note about one of them that does not name it names none of them."""
    import eta_publish.site as site_module

    def build(ref: str, *args: object, **kwargs: object) -> tuple[Document, str]:
        name = ref.rsplit("/", 1)[-1]
        console.write(console.note(f"looked up {name}"))
        return doc, f"reports/{name}"

    monkeypatch.setattr(site_module, "build_one", build)
    publications = [
        Publication(url=f"https://example.invalid/{name}", name=name.title())
        for name in ("one", "two")
    ]

    build_site(
        publications,
        tmp_path / "site",
        options=BuildOptions(unpublished_url=HOSTS.unpublished, published_url=HOSTS.published),
    )

    written = capsys.readouterr().err
    assert "`One`: looked up one" in written
    assert "`Two`: looked up two" in written


def test_the_index_lists_what_built_and_what_did_not(doc: Document) -> None:
    site = Site(
        built=[
            Built(
                publication=Publication(url="u", name="SAS West"), doc=doc, path="reports/sas-west"
            )
        ],
        failed=[Failed(publication=Publication(url="u2", name="Next"), error="not found")],
    )
    page = index_page(site)
    assert 'href="reports/sas-west/"' in page
    assert doc.title in page
    assert "Next: not found" in page


NEW_YORK_TIME = "TIME_FORMAT_HOUR_MINUTE_TIMEZONE"
"""How a date chip shows a time in its time zone, as the real ones in New York do."""


def headed(name: str, *fields: JsonObject) -> Built:
    """A publication called `name` whose `Header` is `fields`, built as the index lists it."""
    content = [para("Header", "HEADING_2"), *fields, para(name, "TITLE")]
    doc = parse({"title": name, "body": {"content": content}})
    return Built(publication=Publication(url=name, name=name), doc=doc, path=name)


def test_the_index_lists_the_newest_first_then_the_drafts_soonest_due() -> None:
    """Anything undated goes last in its group, and a draft by when its line says it is due.

    Two due the same day by their times, with a day due at noon UTC on it, as Docs keeps one.
    """
    site = Site(
        built=[
            headed("Undated", field("Phase: Scoping")),
            headed(
                "Old",
                field("Phase: Published"),
                dated("Publish Due Date", "2026-08-19T12:00:00Z"),
            ),
            headed("Unknown", field("Phase: Composition"), field("Final Due Date: ???")),
            # 11:59 PM in New York, the last of the three due on December 7.
            headed(
                "Evening",
                field("Phase: Final Minor Editing"),
                dated("Final Due Date", "2026-12-08T04:59:00Z", NEW_YORK_TIME, "America/New_York"),
            ),
            # Due for its final later than the others, though its draft is sooner.
            headed(
                "Late",
                field("Phase: Final"),
                dated("Draft Due Date", "2026-12-01T12:00:00Z"),
                dated("Final Due Date", "2026-12-09T12:00:00Z"),
            ),
            headed(
                "Noon",
                field("Phase: Draft"),
                dated("Draft Due Date", "2026-12-07T17:00:00Z", NEW_YORK_TIME, "America/New_York"),
            ),
            # Its final's date is unknown, so it is due when its draft is.
            headed(
                "Day",
                field("Phase: Composition"),
                dated("Draft Due Date", "2026-12-07T12:00:00Z"),
                field("Final Due Date: ???"),
            ),
            headed("Out", field("Phase: Published")),
            headed(
                "New",
                field("Phase: Published"),
                dated("Publish Due Date", "2026-10-16T12:00:00Z"),
            ),
        ]
    )
    page = index_page(site)
    order = ["New", "Old", "Out", "Day", "Noon", "Evening", "Late", "Undated", "Unknown"]
    assert sorted(order, key=lambda name: page.index(f"<strong>{name}</strong>")) == order


def test_the_index_dates_a_draft_by_the_last_step_it_is_due_for() -> None:
    """A published one by when it came out, a draft by where its schedule is headed.

    Each date as Docs keeps the real chips: a day as noon UTC on it,
    and a time in New York as the instant, so 11:59 PM there is the next day in UTC.
    """
    site = Site(
        built=[
            headed(
                "Out",
                field("Phase: Published"),
                dated("Publish Due Date", "2026-08-19T12:00:00Z"),
            ),
            headed(
                "Finishing",
                field("Phase: Final Minor Editing"),
                dated("Draft Due Date", "2026-12-04T17:00:00Z", NEW_YORK_TIME, "America/New_York"),
                dated("Final Due Date", "2026-12-08T04:59:00Z", NEW_YORK_TIME, "America/New_York"),
            ),
            # The last step's date is unknown, so the one before it says where it is headed.
            headed(
                "Unsure",
                field("Phase: Composition"),
                dated("Draft Due Date", "2026-12-04T12:00:00Z"),
                field("Final Due Date: ???"),
            ),
            # A time in no zone is no instant, so it is not the reader's to convert.
            headed(
                "Pressing",
                field("Phase: Press"),
                dated("Press Due Date", "2026-12-10T09:00:00Z", "TIME_FORMAT_HOUR_MINUTE"),
            ),
            headed("Undated", field("Phase: Scoping"), field("Final Due Date: ???")),
        ]
    )
    page = index_page(site)
    for line in (
        "Published August 19, 2026",
        "Final due "
        '<time datetime="2026-12-08T04:59:00Z" data-local="long">'
        "December 7, 2026 11:59 PM EST</time>",
        "Draft due December 4, 2026",
        "Press due December 10, 2026 9:00 AM",
    ):
        assert f'<div class="meta">{line}</div>' in page
    # Only those three drafts, so the undated one says nothing about when.
    assert page.count(" due ") == 3
    # What shows the instant in the reader's own time zone.
    assert 'querySelectorAll("time[data-local]")' in page


def test_a_card_summarizes_the_publication_by_its_short(doc: Document) -> None:
    """What a blog post's excerpt or `What's New` says, not the search result's preview."""
    doc.meta["Short"] = "The short."
    doc.meta["SEO Description"] = "The SEO description."
    site = Site(
        built=[Built(publication=Publication(url="u", name="SAS West"), doc=doc, path="r/s")]
    )
    page = index_page(site)
    assert "The short." in page
    assert "The SEO description." not in page
    assert 'class="card"' not in page
    doc.card = Image(object_id="io.card", filename="card")
    doc.image_files["io.card"] = "card.jpg"
    assert 'src="r/s/images/card.jpg"' in index_page(site)


def test_a_missing_list_is_reported_as_a_bad_argument(tmp_path: Path) -> None:
    """Not a traceback:
    naming a file that is not there is a typo, and the message should read like one."""
    from typer.testing import CliRunner

    from eta_publish.__main__ import app

    absent = tmp_path / "absent.toml"
    result = CliRunner().invoke(app, ["all", str(absent)])
    assert result.exit_code != 0
    assert str(absent) in result.output


def test_a_publication_directory_is_a_document(tmp_path: Path) -> None:
    """A build writes `doc.json` beside its outputs,
    so what one run wrote is what the next can be handed,
    with no network and no knowing the filename inside it."""
    from typer.testing import CliRunner

    from eta_publish.__main__ import app

    seed_image_index(tmp_path / "site" / UNPUBLISHED_DIR)
    result = CliRunner().invoke(
        app,
        # `--no-archive`, because the docstring's "no network" is the point of
        # the test and looking a source up is a request like any other.
        ["one", str(FIXTURE_DIR), "-o", str(tmp_path / "site"), "--no-images", "--no-archive"],
    )
    assert result.exit_code == 0, result.output
    built = tmp_path / "site" / UNPUBLISHED_DIR / "reports" / "digging-out-deep-hole-sas-west"
    assert (built / "report.md").is_file()
    assert (built / "doc.json").is_file()


def test_a_statement_is_written_as_one(tmp_path: Path) -> None:
    """Its outputs say what it is, as its path does."""
    saved = tmp_path / "doc.json"
    text = (FIXTURE_DIR / "doc.json").read_text()
    assert "/reports/digging-out-deep-hole-sas-west" in text
    saved.write_text(text.replace("/reports/digging-out-deep-hole-sas-west", "/statements/x"))
    (tmp_path / "site" / "statements" / "x").mkdir(parents=True)
    (tmp_path / "site" / "statements" / "x" / IMAGES_JSON).write_text(
        (FIXTURE_DIR / IMAGES_JSON).read_text()
    )
    site = build_site(
        [Publication(url=str(saved))],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert not site.failed, site.failed
    built = tmp_path / "site" / "statements" / "x"
    assert {p.name for p in built.glob("*.md")} == {"statement.md"}
    assert not list(built.glob("report.*"))
    assert "contributed to this statement," in (built / "statement.typ").read_text()


def test_a_build_elsewhere_carries_over_only_what_the_publication_still_uses(
    tmp_path: Path,
) -> None:
    """What the last build recorded comes along, and a picture nothing names any more does not.

    The point of building into a directory of its own is that a file the build
    no longer writes is not left behind to be published with the rest.
    """
    from eta_publish.build import carry_over

    last = tmp_path / "last"
    (last / "images").mkdir(parents=True)
    (last / IMAGES_JSON).write_text((FIXTURE_DIR / IMAGES_JSON).read_text())
    (last / "doc.json").write_text(json.dumps(FIXTURE))
    (last / "images" / "sas-west-036.png").write_bytes(b"named")
    (last / "images" / "img-0fb4cdcf.jpg").write_bytes(b"named once, not now")
    (last / "report.html").write_text("written by every build")

    carry_over(last, tmp_path / "next", parse(FIXTURE))

    carried = {p.relative_to(tmp_path / "next").as_posix() for p in (tmp_path / "next").rglob("*")}
    assert carried == {"doc.json", IMAGES_JSON, "images", "images/sas-west-036.png"}


def test_a_video_s_picture_and_its_channel_s_are_carried_over(tmp_path: Path) -> None:
    """A live page links both, and an offline build cannot download either again."""
    from eta_publish.build import carry_over

    avatar = "https://yt3.googleusercontent.com/abc=s160"
    last = tmp_path / "last"
    (last / IMAGE_DIR).mkdir(parents=True)
    card = {"author": "MTA Live", "avatar": avatar, "file": "embed-1.jpg"}
    (last / "embeds.json").write_text(
        json.dumps({f"https://www.youtube.com/watch?v={key}": card for key in ("abc", "def")})
    )
    names = {"embed-1.jpg", avatar_name(avatar)}
    for name in {*names, avatar_name("https://yt3.googleusercontent.com/old")}:
        (last / IMAGE_DIR / name).write_bytes(b"a picture")

    carry_over(last, tmp_path / "next", parse(FIXTURE))

    assert {p.name for p in (tmp_path / "next" / IMAGE_DIR).iterdir()} == names


def test_a_carried_over_image_is_linked_and_replacing_it_leaves_the_last_build_alone(
    tmp_path: Path,
) -> None:
    """Linked, so a build does not copy 50 MB it changes none of; replaced, never rewritten."""
    from eta_publish.build import carry_over
    from eta_publish.naming import replace_bytes

    last = tmp_path / "last"
    (last / "images").mkdir(parents=True)
    (last / IMAGES_JSON).write_text((FIXTURE_DIR / IMAGES_JSON).read_text())
    (last / "images" / "sas-west-036.png").write_bytes(b"the last build's")

    carry_over(last, tmp_path / "next", parse(FIXTURE))
    carried = tmp_path / "next" / "images" / "sas-west-036.png"
    assert carried.stat().st_ino == (last / "images" / "sas-west-036.png").stat().st_ino

    replace_bytes(carried, b"this build's")
    assert carried.read_bytes() == b"this build's"
    assert (last / "images" / "sas-west-036.png").read_bytes() == b"the last build's"


def test_a_build_elsewhere_carries_over_nothing_it_made_from_the_pictures(
    tmp_path: Path,
) -> None:
    """Those are linked from the cache, made from what this build has,
    so nothing the last build made is published by this one unless this one would make it."""
    from eta_publish.build import carry_over

    last = tmp_path / "last"
    for name in (
        f"{IMAGE_DIR}/found.json",
        f"{IMAGE_DIR}/{WEB_DIR}/sources.json",
        f"{IMAGE_DIR}/{WEB_DIR}/sas-west-036-800w.avif",
        f"{PRINT_DIR}/sources.json",
        f"{PRINT_DIR}/sas-west-036.jpg",
        f"{PRINT_DIR}/pdfs.json",
        "report.pdf",
    ):
        (last / name).parent.mkdir(parents=True, exist_ok=True)
        (last / name).write_text("the last build's")

    carry_over(last, tmp_path / "next", parse(FIXTURE))

    assert [p for p in (tmp_path / "next").rglob("*") if p.is_file()] == []


def test_a_directory_without_a_saved_response_says_so(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from eta_publish.__main__ import app

    (tmp_path / "empty").mkdir()
    result = CliRunner().invoke(app, ["one", str(tmp_path / "empty"), "-o", str(tmp_path / "site")])
    assert result.exit_code != 0
    assert "doc.json" in result.output


def test_a_name_that_is_not_the_documents_is_warned_about(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`publications.toml` names each publication, and only the fetch knows if it is right."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(FIXTURE))
    build_site(
        [Publication(url=str(saved), name="SAS West")],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    warning = capsys.readouterr().err
    assert "publications.toml calls this `SAS West`" in warning
    assert f"`{FIXTURE['title']}`" in warning


def test_a_tab_that_is_not_the_documents_is_warned_about(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A `?tab=` id says nothing a reader can check, so the title is what is checked."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(FIXTURE | {"tabTitle": "Draft 2"}))
    build_site(
        [Publication(url=str(saved), tab="Draft 1")],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    warning = capsys.readouterr().err
    assert "publications.toml expects the tab `Draft 1`" in warning
    assert "`Draft 2`" in warning


def test_a_response_that_names_no_tab_cannot_confirm_one(tmp_path: Path) -> None:
    """A `?tab=` id names a draft and says nothing about which,
    so a response with no `tabTitle` leaves the entry's one question unanswered,
    and an unanswered question is not a passed check."""
    saved = tmp_path / "doc.json"
    assert "tabTitle" not in FIXTURE
    saved.write_text(json.dumps(FIXTURE))
    site = build_site(
        [Publication(url=str(saved), name="Digging Out of a Very Deep Hole", tab="Draft 1")],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert not site.built
    assert "the tab is named ``" in site.failed[0].error


@pytest.mark.parametrize("named", [False, True])
def test_an_entry_that_names_what_the_document_is_called_is_not_warned_about(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], named: bool
) -> None:
    """Both fields are optional: an entry says as much as whoever wrote it wanted,
    and the document's own name is nothing to correct."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(FIXTURE))
    build_site(
        [Publication(url=str(saved), name=str(FIXTURE["title"]) if named else None)],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    assert "publications.toml" not in capsys.readouterr().err


def test_a_url_that_climbs_out_of_the_site_is_refused(doc: Document) -> None:
    """The build writes wherever this says, and the committed-site check
    only ever looks inside `site/`, so a climb would leave no trace there."""
    doc.title = "Digging Out of a Very Deep Hole"
    doc.meta["URL"] = "/../../../../tmp/pwned"
    with pytest.raises(ValueError, match="climbs out of the site"):
        publication_path(doc)
    doc.meta["URL"] = "/reports/x"
    assert not Path(publication_path(doc)).is_absolute()


def _publication_dir(tmp_path: Path, recorded: dict[str, dict[str, str]]) -> Path:
    previous = tmp_path / "reports" / "x"
    (previous / "images").mkdir(parents=True)
    (previous / IMAGES_JSON).write_text(json.dumps(recorded))
    return previous


@pytest.mark.parametrize(
    ("on_disk", "images", "reused"),
    [(False, True, False), (True, True, True), (False, False, True)],
)
def test_a_response_is_reused_when_its_images_are_there_or_not_wanted(
    tmp_path: Path, on_disk: bool, images: bool, reused: bool
) -> None:
    """The response is committed and the images are not,
    so a fresh checkout has one describing pictures that are not beside it.
    Reused there, the build downloads nothing and publishes a page with no images.
    A build that wants no images is not going to download them either way,
    so the pictures on disk are not what it is asking about."""
    previous = _publication_dir(tmp_path, {"kix.1": {"file": "img-a.jpg"}})
    if on_disk:
        (previous / "images" / "img-a.jpg").write_bytes(b"")
    options = BuildOptions(
        images=images,
        archive=False,
        unpublished_url=HOSTS.unpublished,
        published_url=HOSTS.published,
    )
    assert reusable(previous, options) == (previous / "doc.json" if reused else None)


def test_an_image_the_code_now_names_differently_is_not_on_disk(tmp_path: Path) -> None:
    """The old file still passes `has_its_images`, so the saved response is reused,
    and it has no `contentUri` to download the new name from."""
    doc = build([para("Headline", "TITLE"), image(), field("Source: W125irtjeh.JPG")])
    images = tmp_path / "images"
    images.mkdir()
    (images / "img-a.jpg").write_bytes(b"")
    assert not has_its_figures(tmp_path, doc)
    (images / "W125irtjeh.jpg").write_bytes(b"")
    assert has_its_figures(tmp_path, doc)


def test_a_build_that_wants_no_images_does_not_ask_where_they_are(tmp_path: Path) -> None:
    """It is not going to download them either way,
    so the pictures on disk are not what it is asking about."""
    previous = _publication_dir(tmp_path, {"kix.1": {"file": "img-a.jpg"}})
    assert (
        reusable(
            previous,
            BuildOptions(
                images=False,
                archive=False,
                unpublished_url=HOSTS.unpublished,
                published_url=HOSTS.published,
            ),
        )
        == previous / "doc.json"
    )


def test_a_download_that_turned_up_nothing_does_not_erase_the_index(tmp_path: Path) -> None:
    """`images.json` is the one file that says which pictures a complete build wrote,
    and a build that fetched none of them knows less than it did, not more."""
    recorded = {"kix.1": {"file": "img-a.jpg", "sha256": "abc"}}
    previous = _publication_dir(tmp_path, recorded)
    write_image_index(previous, {})
    assert json.loads((previous / IMAGES_JSON).read_text()) == recorded


def _index_entry(tmp_path: Path, name: str, write: Callable[[Path], object]) -> JsonObject:
    path = tmp_path / name
    write(path)
    write_image_index(tmp_path, {"kix.1": path})
    return json.loads((tmp_path / IMAGES_JSON).read_text())["kix.1"]


def test_the_same_pixels_encoded_differently_are_recorded_the_same(tmp_path: Path) -> None:
    """Google Docs serves one picture as more than one file,
    and which one a build gets is a coin toss;
    what readers see is what the index has to follow."""
    picture = Pillow.new("RGB", (4, 3), "teal")
    fast = _index_entry(tmp_path, "fast.png", lambda p: picture.save(p, compress_level=1))
    small = _index_entry(tmp_path, "small.png", lambda p: picture.save(p, compress_level=9))
    assert (tmp_path / "fast.png").read_bytes() != (tmp_path / "small.png").read_bytes()
    assert fast["pixels_sha256"] == small["pixels_sha256"]

    picture.putpixel((0, 0), (0, 128, 129))
    changed = _index_entry(tmp_path, "changed.png", picture.save)
    assert changed["pixels_sha256"] != fast["pixels_sha256"]


def test_a_chart_is_recorded_flatter_than_a_photograph(tmp_path: Path) -> None:
    """A few flat colors against a pixel of its own almost everywhere."""
    chart = Pillow.new("RGB", (40, 30), "white")
    chart.paste((66, 133, 244), (5, 10, 15, 30))
    photo = Pillow.effect_noise((40, 30), 64).convert("RGB")
    flat = _index_entry(tmp_path, "chart.png", chart.save)
    noisy = _index_entry(tmp_path, "photo.png", photo.save)
    assert flat["flatness"] == 1.0
    assert noisy["flatness"] < 0.5


def test_a_drawing_is_recorded_by_its_bytes_and_has_no_flatness(tmp_path: Path) -> None:
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>'
    entry = _index_entry(tmp_path, "chart.svg", lambda p: p.write_bytes(svg))
    assert entry["sha256"] == hashlib.sha256(svg).hexdigest()
    assert "flatness" not in entry


def _counted_finds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Which pictures `write_image_index` decoded, one entry per decode of `_flatness`."""
    from eta_publish import build

    decoded: list[str] = []
    real = build._flatness
    code = build._found_code()

    def counting(path: Path) -> build.Found:
        decoded.append(path.name)
        return real(path)

    monkeypatch.setattr(build, "_flatness", counting)
    # The code hash reads the source of `_flatness`, which is now this wrapper's.
    monkeypatch.setattr(build, "_found_code", lambda: code)
    return decoded


def _two_pictures(tmp_path: Path) -> dict[str, Path]:
    written: dict[str, Path] = {}
    for n, color in enumerate(("teal", "orange"), start=1):
        path = tmp_path / f"img-{n}.png"
        Pillow.new("RGB", (4, 3), color).save(path)
        written[f"kix.{n}"] = path
    return written


def test_an_index_of_pictures_that_did_not_change_decodes_none_of_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Counting the colors of every pixel was most of what an unchanged rebuild spent here."""
    written = _two_pictures(tmp_path)
    write_image_index(tmp_path, written)
    first = (tmp_path / IMAGES_JSON).read_text()
    decoded = _counted_finds(monkeypatch)
    write_image_index(tmp_path, written)
    assert decoded == []
    assert (tmp_path / IMAGES_JSON).read_text() == first


@pytest.mark.usefixtures("empty_build_cache")
def test_the_index_is_the_same_with_and_without_what_was_found_before(tmp_path: Path) -> None:
    written = _two_pictures(tmp_path)
    write_image_index(tmp_path, written)
    cold = (tmp_path / IMAGES_JSON).read_text()
    write_image_index(tmp_path, written)
    assert (tmp_path / IMAGES_JSON).read_text() == cold
    kept = list((build_cache_dir() / FOUND_KIND).iterdir())
    assert len(kept) == 2
    for found in kept:
        found.unlink()
        found.write_text("[1, 2]")
    write_image_index(tmp_path, written)
    assert (tmp_path / IMAGES_JSON).read_text() == cold


@pytest.mark.usefixtures("empty_build_cache")
def test_a_picture_whose_bytes_changed_is_decoded_again_and_the_others_are_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written = _two_pictures(tmp_path)
    write_image_index(tmp_path, written)
    before = json.loads((tmp_path / IMAGES_JSON).read_text())
    Pillow.new("RGB", (4, 3), "purple").save(written["kix.2"])
    decoded = _counted_finds(monkeypatch)
    write_image_index(tmp_path, written)
    assert decoded == ["img-2.png"]
    after = json.loads((tmp_path / IMAGES_JSON).read_text())
    assert after["kix.2"]["pixels_sha256"] != before["kix.2"]["pixels_sha256"]
    assert after["kix.1"] == before["kix.1"]


@pytest.mark.usefixtures("empty_build_cache")
@pytest.mark.parametrize("part", ["flat colors", "code"])
def test_changing_what_the_fields_depend_on_decodes_every_picture_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, part: str
) -> None:
    from eta_publish import build

    written = _two_pictures(tmp_path)
    write_image_index(tmp_path, written)
    decoded = _counted_finds(monkeypatch)
    if part == "flat colors":
        monkeypatch.setattr(build, "FLAT_COLORS", build.FLAT_COLORS + 1)
    else:
        monkeypatch.setattr(build, "_found_code", lambda: "an edited _flatness")
    write_image_index(tmp_path, written)
    assert sorted(decoded) == ["img-1.png", "img-2.png"]


@pytest.mark.parametrize(
    ("fields", "shaped"),
    [
        ({"pixels_sha256": "ab", "width": 3, "height": 2, "flatness": 0.5}, True),
        ({"sha256": "ab"}, True),
        ({"width": "wide"}, False),
        ({"width": True}, False),
        ({"flatness": 1}, False),
        ({"colour": "red"}, False),
    ],
)
def test_only_an_entry_shaped_like_what_was_found_is_read_back(
    fields: dict[str, object], shaped: bool
) -> None:
    """Checked against `Found` itself,
    so a hand-edited or older file can't put a wrong type in `images.json`."""
    assert _is_found(fields) is shaped


@pytest.mark.usefixtures("empty_build_cache")
def test_a_drawing_is_read_every_time_and_never_kept(tmp_path: Path) -> None:
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"/>'
    drawing = tmp_path / "chart.svg"
    drawing.write_bytes(svg)
    write_image_index(tmp_path, {"kix.1": drawing})
    index = json.loads((tmp_path / IMAGES_JSON).read_text())
    assert index["kix.1"]["sha256"] == hashlib.sha256(svg).hexdigest()
    assert not (build_cache_dir() / FOUND_KIND).exists()


def test_a_build_elsewhere_reuses_what_another_found_in_the_same_pictures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Found once for every build: kept by the pictures' bytes, not by where they are."""
    last = tmp_path / "last"
    last.mkdir()
    written = _two_pictures(last)
    write_image_index(last, written)
    after = tmp_path / "next"
    (after / "images").mkdir(parents=True)
    moved = {k: after / "images" / v.name for k, v in written.items()}
    for k, v in written.items():
        moved[k].write_bytes(v.read_bytes())
    decoded = _counted_finds(monkeypatch)
    write_image_index(after, moved)
    assert decoded == []
    assert (after / IMAGES_JSON).read_text() == (last / IMAGES_JSON).read_text()


def test_a_picture_is_named_only_once_something_wrote_it(doc: Document) -> None:
    """The stem is not an answer: an extension is learned by fetching,
    so `images/img-d4734d4b` is a path no browser serves as an image,
    and a page that links one has a hole in it that nothing reports as this."""
    with pytest.raises(ValueError, match="was never written"):
        doc.image_href(doc.images[0])
    # The file being there is a different question:
    # a build that wants no images has no `images` directory,
    # and the paths it writes are the right paths to files it did not fetch.
    doc.image_files = {image.object_id: f"{image.filename}.jpg" for image in doc.images}
    assert doc.image_href(doc.images[0]).endswith(".jpg")


def test_what_this_build_downloaded_beats_what_the_last_one_recorded(tmp_path: Path) -> None:
    """They differ where a content type or a vector fallback changed,
    and there the file on disk is the one being published."""
    (tmp_path / IMAGES_JSON).write_text(json.dumps({"kix.1": {"file": "img-a.jpg"}}))
    doc = Document(image_files={"kix.1": "img-a.svg"})
    read_image_index(tmp_path, doc)
    assert doc.image_files == {"kix.1": "img-a.svg"}


def test_skipping_the_download_needs_the_record_of_one(tmp_path: Path, doc: Document) -> None:
    """Skipping is for not fetching 18 MB again, not for building in the dark:
    whatever is fetched stays on disk, so that cost is paid once and never again."""
    with pytest.raises(ValueError, match="build it once with the download"):
        require_image_index(tmp_path, doc)


def test_what_the_commands_say_is_not_on_stdout(tmp_path: Path) -> None:
    """A build's product is the files under `site/` and `add`'s is the line it
    wrote into `publications.toml`, so what either says about doing it is commentary,
    the way `cargo build` narrates on stderr and leaves stdout clear.
    Only `--help` answers a question that was asked, and only it uses stdout."""
    from typer.testing import CliRunner

    from eta_publish.__main__ import app

    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps({**FIXTURE, "title": "IBX Automation", "tabTitle": "Live version"}))
    path = tmp_path / "publications.toml"
    path.write_text('[[report]]\nname = "A"\ntab = "B"\nurl = "u"\npublished = "draft"\n')

    result = CliRunner().invoke(app, ["add", str(saved), "-p", str(path)])
    assert result.exit_code == 0
    assert result.stdout == ""
    assert "added `IBX Automation`, tab `Live version`" in result.stderr

    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "eta-publish" in result.stdout


def test_publications_are_separated_from_each_other(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A publication is a heading and everything under it,
    and two of them run together are one list of warnings rather than two.
    Nothing above the first, which would be a blank line opening the build."""
    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(FIXTURE))
    build_site(
        [Publication(url=str(saved)), Publication(url=str(saved))],
        tmp_path / "site",
        BuildOptions(
            images=False,
            archive=False,
            unpublished_url=HOSTS.unpublished,
            published_url=HOSTS.published,
        ),
    )
    lines = capsys.readouterr().err.splitlines()
    headings = [i for i, line in enumerate(lines) if line.startswith(("✓", "✗"))]
    assert len(headings) == 2
    assert headings[0] == 0
    assert lines[headings[1] - 1] == ""


@pytest.mark.parametrize(
    ("copied", "listed"),
    [
        (
            "https://docs.google.com/document/d/1GB5qDuIjDB/edit"
            "?pli=1&tab=t.0#heading=h.mkzkbxod1acf",
            "https://docs.google.com/document/d/1GB5qDuIjDB/edit?tab=t.0",
        ),
        (
            "https://docs.google.com/document/d/1GB5qDuIjDB/edit?pli=1",
            "https://docs.google.com/document/d/1GB5qDuIjDB/edit",
        ),
        # A bare document id and a path to a saved response
        # are both things `one` accepts, and neither has parts to drop.
        ("1GB5qDuIjDB", "1GB5qDuIjDB"),
        ("site/reports/ibx-automation", "site/reports/ibx-automation"),
    ],
)
def test_a_url_is_listed_without_what_the_browser_added(copied: str, listed: str) -> None:
    """`?pli=1` says the reader is signed into more than one account and
    `#heading=` is where their cursor was, and neither names the document."""
    assert canonical(copied) == listed


def test_the_same_document_copied_twice_is_recognized_as_listed(tmp_path: Path) -> None:
    """The second copy carries a different `?pli=` and a different heading,
    and it is the same document, which is what the refusal is about."""
    path = tmp_path / "publications.toml"
    listed = "https://docs.google.com/document/d/1GB5qDuIjDB/edit?tab=t.0"
    path.write_text(f'[[report]]\nname = "A"\ntab = "B"\nurl = "{listed}"\npublished = "draft"\n')
    with pytest.raises(ValueError, match="already lists"):
        add_publication(f"{listed}&pli=1#heading=h.mkzkbxod1acf", path)


def test_a_build_the_archive_did_not_answer_in_full_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sixteen sources that all had to get through one build together never did,
    and a capture can still be running a day later."""

    from eta_publish import archive, build
    from eta_publish.nodes import Archived

    answered: list[str] = []

    def capture(doc: Document, **_: object) -> tuple[int, int]:
        url = archive.missing(doc)[0]
        answered.append(url)
        doc.archives[url] = Archived(
            snapshot=f"https://web.archive.org/web/20261009000000/{url}",
            timestamp="20261009000000",
        )
        for other in archive.missing(doc)[1:]:
            doc.archives[other] = Archived(
                timestamp="20261009", error=archive.STILL_RUNNING, pending=True
            )
        return 1, 0

    monkeypatch.setattr(build, "capture", capture)

    saved = tmp_path / "doc.json"
    saved.write_text(json.dumps(FIXTURE))
    out = tmp_path / "site"
    seed_image_index(out)
    site = build_site(
        [Publication(url=str(saved))],
        out,
        BuildOptions(
            images=False, unpublished_url=HOSTS.unpublished, published_url=HOSTS.published
        ),
    )
    assert site.built
    assert not site.failed
    record = json.loads((out / SLUG / "archives.json").read_text())
    assert record[answered[0]]["timestamp"] == "20261009000000"
    assert not site.failed, site.failed


def test_capturing_without_keys_is_said_once_and_again_after_the_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Said among a document's warnings, it scrolled away under the next publication."""
    from eta_publish import archive, build, publish

    def capture(doc: Document, **_: object) -> tuple[int, int]:
        return 0, 0

    monkeypatch.setattr(build, "capture", capture)
    monkeypatch.delenv(archive.ACCESS_KEY, raising=False)
    monkeypatch.delenv(archive.SECRET_KEY, raising=False)
    monkeypatch.delenv(archive.CI, raising=False)
    monkeypatch.setattr(build, "ANONYMOUS_WARNED", build.ANONYMOUS_WARNED.__class__())
    monkeypatch.setattr(publish, "ANONYMOUS_WARNED", build.ANONYMOUS_WARNED)
    doc = parse(FIXTURE)
    doc.archives.clear()
    build.archive_sources(doc)
    build.archive_sources(doc)
    assert capsys.readouterr().err.count("WITHOUT archive.org keys") == 1
    publish.publication_outcome(Site(built=[], failed=[]))
    assert "WITHOUT archive.org keys" in capsys.readouterr().err


@pytest.mark.parametrize(
    "check",
    [Check.IMAGE_WITHOUT_URI, Check.EMBED_LOOKUP_FAILED, Check.EMBED_DOWNLOAD_FAILED],
)
def test_missing_media_in_either_list_blocks_only_deployment(
    check: Check, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """And a run says what blocked it last, leaving out the warnings that did not."""
    from eta_publish.publish import publication_outcome

    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    doc = Document()
    site = Site(built=[Built(Publication(url="example"), doc, SLUG)])
    doc.warn(Check.IMAGE_SOURCE_DOWNLOAD_FAILED, "using the document's copy")
    doc.warn(Check.ARCHIVE_FAILED, "archive unavailable")
    publication_outcome(site, deploying=True)

    doc.warn(check, "missing media")
    publication_outcome(site)
    assert "FAILED" not in capsys.readouterr().err
    unbuilt = Site(failed=[Failed(Publication(url="u2", name="Next"), "not found")])
    with pytest.raises(Exit):
        publication_outcome(site, unbuilt, deploying=True)
    _, _, last = capsys.readouterr().err.partition("FAILED: 2 errors")
    assert [line.rstrip() for line in last.splitlines()[2:]] == [
        "✗ Next",
        "  not found",
        "✗ example",
        "  cannot deploy with missing media:",
        "  missing media",
    ]
    for sites in [(site, Site()), (Site(), site)]:
        with pytest.raises(Exit) as caught:
            publication_outcome(*sites, deploying=True)
        assert caught.value.exit_code == 1


def test_one_ctrl_c_stops_a_build_without_waiting_for_its_publications(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`Ctrl+C` reaches only the main thread, and the publications are on others.

    Waiting for them to finish is what made the first `Ctrl+C` look like
    nothing and the second a traceback through the thread pool's join.
    """
    import os
    import signal
    import threading
    import time

    import eta_publish.site as site_module
    from eta_publish.archive import Stopped

    released = threading.Event()

    def stuck(*args: object, **kwargs: object) -> object:
        with console.watching() as rows:
            rows.show("https://slow.example/a.pdf", "capture pending")
            released.wait(10)
        raise RuntimeError("released")

    monkeypatch.setattr(site_module, "build_one", stuck)
    # A real `SIGINT`, as `Ctrl+C` sends: one only flagged for the main thread
    # does not wake it from waiting on a publication, and so tests nothing here.
    threading.Timer(0.2, os.kill, (os.getpid(), signal.SIGINT)).start()
    started = time.monotonic()
    try:
        with pytest.raises(Stopped) as stopped:
            build_site(
                [Publication(url=str(tmp_path / "doc.json"), name="Slow")],
                tmp_path / "site",
                options=BuildOptions(
                    unpublished_url=HOSTS.unpublished, published_url=HOSTS.published
                ),
            )
    finally:
        released.set()
    assert time.monotonic() - started < 2
    assert "stopped while building Slow" in str(stopped.value)
    assert "https://slow.example/a.pdf (capture pending, 0s)" in str(stopped.value)


def test_a_stopped_builds_leftovers_are_removed_and_a_running_ones_are_not(tmp_path: Path) -> None:
    """A build stopped partway can leave its directory behind; the next build takes it away."""
    import os
    import subprocess

    from eta_publish.publish import abandoned

    gone = subprocess.Popen(["true"])
    gone.wait()
    (tmp_path / f".site-building-{gone.pid}-abc").mkdir()
    (tmp_path / f".site-building-{os.getpid()}-def").mkdir()
    (tmp_path / "site").mkdir()

    abandoned(tmp_path, ".site-building-")

    assert sorted(p.name for p in tmp_path.iterdir()) == [
        f".site-building-{os.getpid()}-def",
        "site",
    ]


def test_the_social_image_is_the_sites_copy_of_the_card(doc: Document) -> None:
    """What to upload as Squarespace's social image, and nothing without a card."""
    doc.card = Image(object_id="io.card", filename="card")
    doc.image_files["io.card"] = "card.jpg"
    assert social_image(doc, "reports/r", site_url=HOST) == (f"{HOST}/reports/r/images/card.jpg")
    doc.card = None
    assert social_image(doc, "reports/r", site_url=HOST) == ""


def test_the_hosts_are_the_lists_own(tmp_path: Path) -> None:
    path = tmp_path / "publications.toml"
    path.write_text(
        '[site]\npublished = "https://reports.example.org/"\n'
        'unpublished = "https://preview.example.org"\n'
    )
    assert load_hosts(path) == Hosts(
        published="https://reports.example.org", unpublished="https://preview.example.org"
    )


def test_a_list_must_say_where_its_site_is(tmp_path: Path) -> None:
    """No host to fall back on: a default is a host someone forgot to change."""
    path = tmp_path / "publications.toml"
    path.write_text("")
    with pytest.raises(ValueError, match="no `\\[site\\]` table"):
        load_hosts(path)
    path.write_text('[site]\npublished = "https://reports.example.org"\n')
    with pytest.raises(ValueError, match="no `unpublished` URL"):
        load_hosts(path)
    path.write_text('[site]\npublished = "publications.example.org"\n')
    with pytest.raises(ValueError, match="not an `https://` URL"):
        load_hosts(path)
    with pytest.raises(OSError):
        load_hosts(tmp_path / "missing.toml")


DOC_URL = "https://docs.google.com/document/d/abc/edit?tab=t.0"


def test_a_preview_banner_links_the_google_doc_it_is_built_from(doc: Document) -> None:
    """Spelled as `canonical` spells it, whatever was copied from the address bar."""
    publication = Publication(
        url="https://docs.google.com/document/d/abc/edit?pli=1&tab=t.0#heading=h.x"
    )
    banner = kind_banner(publication, doc)
    assert banner.doc == DOC_URL
    assert f'<a class="kind-doc" href="{DOC_URL}">Google Doc</a>' in banner_markup(banner)


def test_a_banner_links_no_doc_for_a_saved_response(doc: Document, tmp_path: Path) -> None:
    """A path on the disk the build ran on, which no reader's browser can open."""
    banner = kind_banner(Publication(url=str(tmp_path / "doc.json")), doc)
    assert banner.doc == ""
    assert 'class="kind-doc"' not in banner_markup(banner)


@pytest.mark.parametrize("published", list(Published))
def test_every_banner_links_the_minified_squarespace_preview(
    published: Published, doc: Document
) -> None:
    """Beside the page, relative to it, after the Google Doc and before the kind."""
    publication = Publication(url=DOC_URL, published=published)
    shown = banner_markup(kind_banner(publication, doc))
    name = f"{publication_kind(doc)}.squarespace.min.html"
    assert f'<a class="kind-squarespace" href="{name}">Squarespace Preview</a>' in shown
    assert shown.index("Google Doc") < shown.index("Squarespace Preview")
    assert shown.index("Squarespace Preview") < shown.index('class="kind-label"')


def says(published: Published, doc: Document) -> str:
    """What the banner says a publication of the kind `published` is, as HTML."""
    return banner_markup(kind_banner(Publication(url=DOC_URL, published=published), doc))


def test_a_drafts_banner_says_it_is_not_published_yet(doc: Document) -> None:
    shown = says(Published.DRAFT, doc)
    assert "not published yet</div>" in shown
    assert "etany.org" not in shown


def test_a_manual_publications_banner_links_its_live_page_and_the_site(doc: Document) -> None:
    assert (
        f'<a href="https://www.etany.org/{SLUG}">live</a> on '
        '<a href="https://www.etany.org">etany.org</a></div>'
    ) in says(Published.MANUAL, doc)


def test_an_automated_publications_banner_credits_the_file_pasted_live(doc: Document) -> None:
    """The copy without the warnings, served as `report.partial.min.html` and beside the preview
    as `report.published.partial.min.html`, which is what it is called there."""
    assert (
        f'<a href="https://www.etany.org/{SLUG}">live</a> on '
        '<a href="https://www.etany.org">etany.org</a> using '
        '<a href="https://github.com/effective-transit-alliance/eta-publish"><code>eta-publish</code></a>'
        "&#39;s "
        '<a href="report.published.partial.min.html">'
        "<code>report.published.partial.min.html</code></a></div>"
    ) in says(Published.AUTOMATED, doc)


def test_a_banner_carries_the_phase_after_what_it_says(doc: Document) -> None:
    """One strip, not the banner with a second one under it."""
    banner = kind_banner(Publication(url=DOC_URL, published=Published.DRAFT), doc)
    shown = banner_markup(banner, "Compositing")
    assert (
        '<span class="kind-phase"><span class="phase-label">Phase: </span>Compositing</span></div>'
    ) in shown
    assert shown.index("not published yet") < shown.index("Phase: ")
    doc.meta["Phase"] = "Compositing"
    named_images(doc)
    page = publication_page(doc, banner=banner, site_url=HOST)
    assert 'class="kind-phase"' in page
    assert '<p class="phase">' not in page
    assert page.count("Phase: ") == 1


def test_a_page_without_a_banner_keeps_the_phase_strip(doc: Document) -> None:
    doc.meta["Phase"] = "Compositing"
    named_images(doc)
    page = publication_page(doc, site_url=HOST)
    assert '<p class="phase"><span class="phase-label">Phase: </span>Compositing</p>' in page
    assert '<span class="kind-phase"' not in page
