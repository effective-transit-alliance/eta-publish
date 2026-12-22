"""The committed site is what an offline build of it writes, and holds up as published.

`site/` is the site this project publishes, and every file in it a build wrote:
the publications, the index, the shared assets. A change to the code changes what a
build writes, so a commit that leaves `site/` as the old code wrote it publishes
pages no commit of the code would produce. This rebuilds all of it, offline and
without the images, and compares. It runs in the background from the moment
collection ends, so it costs the suite about what the slowest test does.

When it differs, read the diff: it is exactly what the change does to the
live publications. Accept it with `pytest --regenerate-snapshots`.

The rest of this file asks of every publication what a live publication has to be,
whatever document it came from: what `test_real_document.py` asks of one.
"""

import difflib
import json
import re
import shutil
import subprocess
import warnings
from pathlib import Path
from urllib.parse import unquote

import pytest
from paths import ROOT, SITE, UNPUBLISHED

from eta_publish.emit.html import CODE_BLOCK_LIMIT
from eta_publish.json_values import json_object
from eta_publish.minify import min_name
from eta_publish.naming import (
    IMAGE_DIR,
    PRINT_DIR,
    UNPUBLISHED_DIR,
    partial_name,
    path_kind,
    print_href,
    squarespace_name,
)


def kind(publication: Path) -> str:
    """What the outputs of the publication in `publication` are named, `report` or `statement`."""
    return str(path_kind(publication.parent.name))


def committed() -> set[str]:
    """Every file under `site/` in the index, relative to `site/`.

    The index rather than the working tree, because the index is the commit:
    a file the build writes that is not staged is a commit missing it.
    Read from the working tree, which a commit hook has made the index.
    """
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "site"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode()
    return {path.removeprefix("site/") for path in listed.split("\0") if path}


def published(built: Path) -> set[str]:
    """Every file the build wrote that `.gitignore` does not leave out."""
    written = sorted(p.relative_to(built).as_posix() for p in built.rglob("*") if p.is_file())
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=ROOT,
        input="\n".join(f"site/{path}" for path in written),
        capture_output=True,
        text=True,
    ).stdout.split()
    return set(written) - {path.removeprefix("site/") for path in ignored}


PICTURE_WARNINGS = (
    "is larger in the document than its source",
    "differs from its source",
    "could not publish image",
)
"""What each warning about a picture's source says, on a page of any format."""


def differ_only_in_picture_warnings(committed: str, built: str) -> bool:
    """Whether one has a warning about a picture's source, and all but the warnings is the same.

    A build says one only of the pictures it downloads, and this one downloads none,
    so a page as the daily pull writes it can have one that this build's has not.
    It is about a picture, and no reason to fail anything.
    """
    said = " ".join(f"{committed} {built}".split())
    if not any(warning in said for warning in PICTURE_WARNINGS):
        return False
    # Without the spaces too, since `biome` lays out what is beside the warnings by what they are.
    first, second = ("".join(unwarned(page).split()) for page in (committed, built))
    return first == second


def unwarned(page: str) -> str:
    """`page`, HTML, Markdown, or Typst, without its list of warnings."""
    before, found, after = page.partition("**Warnings**\n")
    if found:
        lines = after.splitlines(keepends=True)
        while lines and lines[0].startswith(("- ", " ", "\n")):
            del lines[0]
        return before + "".join(lines)
    before, found, after = page.partition("\n  warnings: (\n")
    if found:
        return before + after.partition("\n  ),\n")[2]
    return without_warnings(page)


def test_the_committed_site_is_what_an_offline_build_writes(
    built_site: Path, regenerate_snapshots: bool
) -> None:
    expected = committed()
    actual = published(built_site)
    if regenerate_snapshots:
        for path in expected - actual:
            (SITE / path).unlink(missing_ok=True)
        for path in actual:
            (SITE / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(built_site / path, SITE / path)
        return

    problems = [f"no longer written: site/{path}" for path in sorted(expected - actual)]
    problems += [f"written and not committed: site/{path}" for path in sorted(actual - expected)]
    for path in sorted(expected & actual):
        # Bytes, since a font is not text; `replace` only so that one that differs
        # is reported rather than failing the report of it.
        theirs = (SITE / path).read_bytes().decode(errors="replace")
        ours = (built_site / path).read_bytes().decode(errors="replace")
        if theirs != ours and differ_only_in_picture_warnings(theirs, ours):
            warnings.warn(
                f"site/{path} differs only in its warnings about pictures' sources, "
                "which only a build that downloads the pictures can say",
                stacklevel=1,
            )
        elif theirs != ours:
            diff = difflib.unified_diff(
                theirs.splitlines(keepends=True),
                ours.splitlines(keepends=True),
                f"site/{path} (committed)",
                f"site/{path} (built)",
            )
            problems.append("".join(list(diff)[:60]))
    assert not problems, (
        "an offline build of the site differs from what is committed. Read the diff "
        "before accepting it, then rerun with --regenerate-snapshots.\n\n" + "\n".join(problems)
    )


# ---- properties that must hold for any live publication -------------


def publications() -> list[str]:
    """Every publication directory in the committed site, by its path under `site/unpublished/`."""
    return sorted(
        p.parent.relative_to(UNPUBLISHED).as_posix() for p in UNPUBLISHED.glob("*/*/doc.json")
    )


@pytest.fixture(params=publications())
def publication(request: pytest.FixtureRequest, built_site: Path) -> Path:
    name = request.param
    assert isinstance(name, str)
    return built_site / UNPUBLISHED_DIR / name


def without_warnings(html: str) -> str:
    """The publication as a reader reads it: a warning quotes the line it is about.

    Laid out by `biome`, which breaks a tag before its closing `>`.
    """
    return re.sub(r'<div class="warnings"\s*>.*?</div\s*>', "", html, flags=re.DOTALL)


def test_ids_are_unique_and_every_link_resolves(publication: Path) -> None:
    for name in (partial_name(kind(publication)), f"{kind(publication)}.html"):
        html = (publication / name).read_text()
        ids = re.findall(r'id="([^"]+)"', html)
        assert len(ids) == len(set(ids)), name
        refs = set(re.findall(r'id="fnref(\d+)"', html))
        notes = set(re.findall(r'id="fn(\d+)"', html))
        backlinks = set(re.findall(r'href="#fnref(\d+)"', html))
        assert refs == notes == backlinks, name
        for target in re.findall(r'href="#([^"]+)"', html):
            assert unquote(target) in ids, f"{name}: #{target}"


def test_no_editorial_note_reaches_a_published_output(publication: Path) -> None:
    """`Source:`, `Image Source`, and `SVG:` name assets for whoever assembles the page.

    Not `drive.google.com` in general, as `test_real_document.py` asks of its
    publication: a caption can cite a file in Drive on purpose.
    """
    typst = (publication / f"{kind(publication)}.typ").read_text()
    # Everything after the `#show: publication.with(...)` call, which is the publication itself.
    typst_body = re.split(r"^\)$", typst, maxsplit=1, flags=re.MULTILINE)[-1]
    html_body = without_warnings((publication / partial_name(kind(publication))).read_text())
    for emitted in (html_body, typst_body):
        for note in ("Source:", "Image Source", "SVG:"):
            assert note not in emitted, note


def test_no_chip_email_reaches_any_output(publication: Path) -> None:
    """A person chip carries an email beside the name, and the address is not the publication's."""
    emails = set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", (publication / "doc.json").read_text()))
    stem = kind(publication)
    for name in (partial_name(stem), *(f"{stem}{s}" for s in (".html", ".md", ".typ"))):
        emitted = (publication / name).read_text()
        for email in emails:
            assert email not in emitted, f"{name}: {email}"


def test_the_fragment_fits_in_one_code_block(publication: Path) -> None:
    """Squarespace allows 400 KB, and the fragment is meant to be pasted whole.

    The one pasted is the `.min` copy, as the build checks it,
    so how the formatted `report.partial.html` is laid out is no part of this.
    """
    pasted = publication / min_name(partial_name(kind(publication)))
    assert pasted.stat().st_size < CODE_BLOCK_LIMIT


def test_every_figure_is_described(publication: Path) -> None:
    """Every picture on the page carries alt text or a caption."""
    page = (publication / f"{kind(publication)}.html").read_text()
    for figure in re.findall(r"<figure\b.*?</figure>", page, flags=re.DOTALL):
        described = re.search(r'alt="[^"]+"', figure) or "<figcaption" in figure
        assert described, figure[:200]


# ---- what only a build with the images can be asked ----------------------


@pytest.fixture(params=publications())
def publication_with_images(request: pytest.FixtureRequest, built_with_images: Path) -> Path:
    name = request.param
    assert isinstance(name, str)
    return built_with_images / UNPUBLISHED_DIR / name


def test_every_image_is_served_and_has_a_print_copy(publication_with_images: Path) -> None:
    """What `images.json` records is on disk, and so is the copy the PDF embeds."""
    index = publication_with_images / "images.json"
    entries = json_object(json.loads(index.read_text())) if index.exists() else {}
    files = [str(entry["file"]) for entry in map(json_object, entries.values()) if "file" in entry]
    for file in files:
        assert (publication_with_images / IMAGE_DIR / file).is_file(), file
        assert (publication_with_images / PRINT_DIR / print_href(file)).is_file(), file


def test_the_pdf_is_built(publication_with_images: Path) -> None:
    pdf = publication_with_images / f"{kind(publication_with_images)}.pdf"
    assert pdf.is_file()
    assert pdf.read_bytes().startswith(b"%PDF")


def test_the_directory_serves_the_page_by_a_link_to_it(publication: Path) -> None:
    """`index.html` is `report.html` under the name a directory is served by, and not a copy."""
    index = publication / "index.html"
    assert index.is_symlink()
    assert index.readlink() == Path(f"{kind(publication)}.html")


def test_the_squarespace_page_has_a_min_copy(publication: Path) -> None:
    """`report.squarespace.min.html` beside `report.squarespace.html`, wherever that is written."""
    page = publication / squarespace_name(kind(publication))
    if page.exists():
        assert (publication / min_name(page.name)).is_file()
