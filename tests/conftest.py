import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from eta_publish.build_cache import BUILD_CACHE

# Rich draws errors in a box the width of the terminal
# and breaks anything longer than the box wherever the box ends, mid-word,
# so a test asking whether a message names a file
# would be asking it of `absent.tom` and `l` on separate lines.
# The command line keeps its formatting; only the tests read it plain.
# Set here rather than in a test:
# Typer reads this once, when it is first imported.
os.environ.setdefault("TYPER_USE_RICH", "0")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--regenerate-snapshots",
        action="store_true",
        help="overwrite the committed snapshots with current output",
    )


SITE_BUILD = "built_site"
"""The fixture a test asks for to read the whole site as an offline build writes it."""


class _Build:
    """The offline build of the whole site, started as soon as a test is known to want it.

    A process rather than a thread, so it runs alongside the rest of the suite
    instead of taking turns with it for the interpreter, and so the hundred or
    so warnings it writes go to a file rather than through the test output.

    With the images where they are on disk, so the cropping, the print copies,
    the PDF and `images.json` are all built as a real build builds them:
    offline, nothing is downloaded, only reused. Without them where they are
    not, which is a fresh checkout or CI, since they are not committed: a build
    without them writes the same committed files, from `images.json`.
    """

    def __init__(self) -> None:
        from eta_publish.build import has_its_images
        from eta_publish.naming import UNPUBLISHED_DIR

        root = Path(__file__).parent.parent
        # Beside `site/` rather than in the system's temporary directory, which
        # is often another filesystem: the build hard-links the images it
        # reuses, and a link cannot cross one.
        from eta_publish.publish import abandoned

        abandoned(root, ".site-test-")
        self.dir = Path(tempfile.mkdtemp(dir=root, prefix=f".site-test-{os.getpid()}-"))
        self.out = self.dir / "site"
        self.log = (self.dir / "build.log").open("w")
        unpublished = root / "site" / UNPUBLISHED_DIR
        publications = [saved.parent for saved in unpublished.glob("*/*/doc.json")]
        images = all(
            (publication / "images").is_dir() and has_its_images(publication)
            for publication in publications
        )
        self.images = images
        self.process = subprocess.Popen(
            [sys.executable, "-m", "eta_publish", "all", "--offline"]
            + ([] if images else ["--no-images"])
            + ["-o", str(root / "site"), "--into", str(self.out)],
            cwd=root,
            stdout=self.log,
            stderr=subprocess.STDOUT,
        )

    def wait(self) -> Path:
        code = self.process.wait()
        self.log.close()
        if code != 0:
            pytest.fail(f"the offline build failed:\n{(self.dir / 'build.log').read_text()}")
        return self.out


_build: _Build | None = None


def pytest_collection_finish(session: pytest.Session) -> None:
    global _build
    # Every build sets its pages and its PDF in the fonts in the cache, an offline one too,
    # and fails without them, so they are downloaded here once on a machine without them,
    # as on CI's test runner, before any build asks for them.
    from eta_publish.fonts import fonts

    fonts()
    if any(SITE_BUILD in getattr(item, "fixturenames", ()) for item in session.items):
        _build = _Build()


def pytest_sessionfinish(session: pytest.Session) -> None:
    if _build is not None:
        _build.process.kill()
        _build.process.wait()
        shutil.rmtree(_build.dir, ignore_errors=True)


@pytest.fixture(scope="session")
def built_site() -> Path:
    """Where the offline build wrote the whole site, waited for."""
    if _build is None:
        pytest.fail(f"`{SITE_BUILD}` was not started; see `pytest_collection_finish`")
    return _build.wait()


@pytest.fixture(scope="session")
def built_with_images(built_site: Path) -> Path:
    """`built_site`, skipping the test where the images were not on disk to build with."""
    if _build is None or not _build.images:
        pytest.skip("the images are not on disk; a build with a fetch puts them there")
    return built_site


@pytest.fixture(scope="session")
def regenerate_snapshots(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--regenerate-snapshots"))


@pytest.fixture(autouse=True)
def _forget_credentials(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """`_credentials` is worked out once per process, and a test is not a process.

    Two tests that set up different credentials would otherwise get whichever
    ran first, in whichever order the suite happened to run them.

    Opening a browser is then refused outright, for every test but a `network`
    one. `_sign_in` ends at `InstalledAppFlow.run_local_server`, which opens a
    browser and waits for a redirect that is never coming: a test that reaches
    it does not fail, it hangs, and the suite hangs with it. A test reaching
    that is one that missed something it meant to stub, so say which one and
    say it immediately.

    Refused there rather than at `_sign_in`, which has a branch that reads
    credentials the environment names and is worth a test of its own.
    """
    import eta_publish.fetch as fetch

    fetch._sign_in.cache_clear()
    if "network" in request.keywords:
        return

    from google_auth_oauthlib.flow import InstalledAppFlow

    def refused(self: object, *args: object, **kwargs: object) -> object:
        raise AssertionError(
            f"{request.node.name} would open a browser to sign in to Google; "
            "stub what it calls, or mark it `network`"
        )

    monkeypatch.setattr(InstalledAppFlow, "run_local_server", refused)


@pytest.fixture(autouse=True)
def _no_staff_page(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """A build in a test keeps the staff it was given rather than reading `ABOUT_US`.

    Every build that is not offline reads the page, and most of the tests here
    build from a saved response without `--offline`, so each would otherwise be
    a request to the live site, and pass or fail with it. What reading the page
    does is tested in `test_staff.py`, against a saved copy.
    """
    if "network" in request.keywords:
        return
    from eta_publish import publish

    def kept(saved: tuple[str, ...]) -> tuple[str, ...]:
        return saved

    monkeypatch.setattr(publish, "look_up", kept)


@pytest.fixture(autouse=True)
def _no_squarespace_page(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """A build in a test does not check `report.squarespace.html`'s copy against etany.org.

    For the reason `_no_staff_page` gives: every build that is not offline reads the live page.
    What the check says is tested in `test_squarespace_check.py`, against pages made there.
    """
    if "network" in request.keywords:
        return
    from eta_publish import publish

    def unchecked() -> None:
        pass

    monkeypatch.setattr(publish, "check_copy", unchecked)


@pytest.fixture(autouse=True)
def _fresh_lookup_cache(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A cache of the person's own builds is not a fixture.

    `archive.to_ask` skips a source looked up in the last week and not found, and
    the file saying which those are lives in the person's cache directory. Left
    alone, a suite run after a real build would be told to skip the very lookups
    the test set up an answer for, and would pass or fail depending on what the
    machine happened to have done that week.
    """
    from eta_publish.archive import ARCHIVE_CACHE

    monkeypatch.setenv(ARCHIVE_CACHE, str(tmp_path_factory.mktemp("cache") / "archive.json"))


@pytest.fixture(autouse=True)
def _fresh_build_cache(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each test starts with nothing made from the pictures or the fonts,
    and keeps what it makes to itself.

    What is kept is what a build would make, so a test would pass either way,
    but one that counts what was made again would count what the machine's own builds left,
    and one that makes a file in place of an encoder's would leave it for every build after.
    The offline build of the whole site uses the machine's, as a build does.
    """
    monkeypatch.setenv(BUILD_CACHE, str(tmp_path_factory.mktemp("build-cache")))


@pytest.fixture(autouse=True)
def _no_ia_config(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The person's own archive.org keys are not a fixture either.

    `archive._keys` falls back to the file `ia configure` writes, so a suite
    run on a machine with one would ask for captures in every test that set up
    no keys, and the tests of a build without them would test nothing.
    """
    from eta_publish.archive import IA_CONFIG

    monkeypatch.setenv(IA_CONFIG, str(tmp_path_factory.mktemp("ia") / "ia.ini"))


@pytest.fixture(autouse=True)
def _no_anonymous_capture(monkeypatch: pytest.MonkeyPatch) -> None:
    """As in CI, so a test without keys is the lookup-only build it was written as.

    Otherwise every one of them would ask Save Page Now for real, thirty seconds
    apart. The tests of anonymous capture unset it themselves.
    """
    from eta_publish.archive import CI

    monkeypatch.setenv(CI, "true")
