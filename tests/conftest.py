import os
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from subprocess import STDOUT, Popen
from threading import Thread
from time import sleep

import pytest
from xdist.workermanage import WorkerController

from eta_publish.build_cache import BUILD_CACHE
from eta_publish.minify import min_name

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

_SHARED = "site_test_dir"
"""The key in a `pytest-xdist` worker's `workerinput` naming the directory the build writes."""

_WANTED = "wanted"
"""The file a worker puts in that directory when it collected a test that asks for `SITE_BUILD`."""

_LOG = "build.log"
_STATUS = "exit"
"""The file holding the build's exit status, there once the build has exited."""

_WITH_IMAGES = "with-images"
"""The file there when the build had the images to build with."""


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

    Made once per run, by the process that is not a `pytest-xdist` worker:
    the only process without `-n`, and the controller with it.
    Every process reads what it wrote from its directory, through `_finished`.
    """

    def __init__(self) -> None:
        self.root = Path(__file__).parent.parent
        # Beside `site/` rather than in the system's temporary directory, which
        # is often another filesystem: the build hard-links the images it
        # reuses, and a link cannot cross one.
        from eta_publish.publish import abandoned

        abandoned(self.root, ".site-test-")
        self.dir = Path(tempfile.mkdtemp(dir=self.root, prefix=f".site-test-{os.getpid()}-"))
        self.process: Popen[bytes] | None = None
        self._waiting: Thread | None = None

    def start(self) -> None:
        from eta_publish.build import has_its_images
        from eta_publish.naming import UNPUBLISHED_DIR

        unpublished = self.root / "site" / UNPUBLISHED_DIR
        publications = [saved.parent for saved in unpublished.glob("*/*/doc.json")]
        images = all(
            (publication / "images").is_dir() and has_its_images(publication)
            for publication in publications
        )
        if images:
            (self.dir / _WITH_IMAGES).touch()
        with (self.dir / _LOG).open("w") as log:
            self.process = Popen(
                [sys.executable, "-m", "eta_publish", "all", "--offline"]
                + ([] if images else ["--no-images"])
                + ["-o", str(self.root / "site"), "--into", str(self.dir / "site")],
                cwd=self.root,
                stdout=log,
                stderr=STDOUT,
            )
        self._waiting = Thread(target=self._record, args=(self.process,))
        self._waiting.start()

    def _record(self, process: Popen[bytes]) -> None:
        """Write `process`'s exit status to `_STATUS` once it exits, whole or not at all."""
        status = process.wait()
        partial = self.dir / f"{_STATUS}.partial"
        partial.write_text(str(status))
        partial.replace(self.dir / _STATUS)

    def remove(self) -> None:
        if self.process is not None:
            self.process.kill()
        if self._waiting is not None:
            self._waiting.join()
        shutil.rmtree(self.dir, ignore_errors=True)


_build: _Build | None = None


def _shared(config: pytest.Config) -> Path | None:
    """In a `pytest-xdist` worker, the directory the controller's build writes; elsewhere `None`."""
    workerinput: object = getattr(config, "workerinput", None)
    if not isinstance(workerinput, dict):
        return None
    directory = workerinput[_SHARED]
    if not isinstance(directory, str):
        raise TypeError(f"`workerinput[{_SHARED!r}]` is {directory!r}, not a path")
    return Path(directory)


def _finished(directory: Path) -> Path:
    """Where the build writing `directory` put the whole site, once it has exited.

    Fails the test with the build's log when it failed.
    """
    if not (directory / _LOG).exists():
        pytest.fail(f"`{SITE_BUILD}` was not started; see `pytest_collection_finish`")
    status = directory / _STATUS
    while not status.exists():
        sleep(0.05)
    if int(status.read_text()) != 0:
        pytest.fail(f"the offline build failed:\n{(directory / _LOG).read_text()}")
    return directory / "site"


def pytest_sessionstart(session: pytest.Session) -> None:
    global _build
    if _shared(session.config) is not None:
        return
    # Every build sets its pages and its PDF in the fonts in the cache, an offline one too,
    # and fails without them, so they are downloaded here once on a machine without them,
    # as on CI's test runner, before any build asks for them.
    # Before `pytest-xdist`'s own `pytest_sessionstart` starts the workers, too,
    # so the builds in their tests find them.
    from eta_publish.fonts import fonts

    fonts()
    if session.config.pluginmanager.has_plugin("dsession"):
        _build = _Build()


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: WorkerController) -> None:
    if _build is not None:
        node.workerinput[_SHARED] = str(_build.dir)


# First, so a worker's `_WANTED` is written
# before `pytest-xdist`'s own `pytest_collection_finish` tells the controller it has collected.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_finish(session: pytest.Session) -> None:
    global _build
    if not any(SITE_BUILD in getattr(item, "fixturenames", ()) for item in session.items):
        return
    shared = _shared(session.config)
    if shared is not None:
        (shared / _WANTED).touch()
        return
    _build = _Build()
    _build.start()


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_node_collection_finished(node: WorkerController, ids: Sequence[str]) -> None:
    """Start the build in the controller once a worker has collected a test that wants it.

    The controller collects nothing itself, and schedules no test before every worker has collected.
    """
    if _build is not None and _build.process is None and (_build.dir / _WANTED).exists():
        _build.start()


# Last, so under `-n` the workers have been shut down before what they read is removed.
@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    if _build is not None:
        _build.remove()


@pytest.fixture(scope="session")
def built_site(pytestconfig: pytest.Config) -> Path:
    """Where the offline build wrote the whole site, waited for."""
    directory = _shared(pytestconfig) or (_build.dir if _build is not None else None)
    if directory is None:
        pytest.fail(f"`{SITE_BUILD}` was not started; see `pytest_collection_finish`")
    return _finished(directory)


@pytest.fixture(scope="session")
def built_with_images(built_site: Path) -> Path:
    """`built_site`, skipping the test where the images were not on disk to build with."""
    if not (built_site.parent / _WITH_IMAGES).exists():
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
def _own_downloads(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What was downloaded, and what its hosts said of it, in a folder of the test's own.

    Unlike the rest of the build cache, it is not what any build would make again:
    a test's document and its pictures are at the addresses another test's are.
    """
    # In place of the folder's name in the cache, which an absolute path stands on its own beside.
    downloads = tmp_path_factory.mktemp("downloads", numbered=True)
    monkeypatch.setattr("eta_publish.downloads.DOWNLOAD_KIND", str(downloads))


@pytest.fixture
def empty_build_cache(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """A build cache of the test's own, with nothing in it yet; where it is.

    Every other test uses the machine's, as a build does:
    what it keeps there is what a build would make from the same bytes,
    so it is only made once, not once in each test.
    This is for a test that counts what is made again,
    which would count what the machine's builds or an earlier run left;
    one that looks at what is in the cache;
    one that checks a file is hard-linked from it,
    which needs the cache on the filesystem `tmp_path` is on, often not the machine's;
    and one that keeps there what no build makes,
    bytes in place of an encoder's or a file made under a key no build has,
    which would be left in the machine's for every build after.
    """
    path = tmp_path_factory.mktemp("build-cache")
    monkeypatch.setenv(BUILD_CACHE, str(path))
    return path


@pytest.fixture(autouse=True)
def _no_build_cache_pruning(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A test that publishes does not remove what the machine's builds kept.

    `publish` ends by removing every file in the build cache unused for a week.
    A test publishing a small fixture never used the real publications' files,
    so with the machine's cache it would remove what the next real build reuses.
    A test with `empty_build_cache` has a cache of its own, so it keeps the real pruning.
    """
    if "empty_build_cache" in request.fixturenames:
        return
    from eta_publish import publish

    def kept() -> None:
        pass

    monkeypatch.setattr(publish, "prune_build_cache", kept)


@pytest.fixture(autouse=True)
def _no_biome(monkeypatch: pytest.MonkeyPatch) -> None:
    """A build in a test writes its pages as emitted, without running `biome` over them.

    A build runs `biome` twice, each a process of its own,
    and no test that builds inside pytest's process checks what it does:
    each passes the same with the pages laid out or not.
    What `biome` writes, and that its lint passes, is checked by `test_committed_site.py`,
    against the offline build `built_site` waits for, a process of its own,
    which this does not reach.
    """

    def unformatted(root: Path) -> None:
        pass

    monkeypatch.setattr("eta_publish.format.tree", unformatted)
    monkeypatch.setattr("eta_publish.format.lint", unformatted)


@pytest.fixture
def minifiers() -> None:
    """The real `minhtml`, `lightningcss`, and `oxc`, for a test that reads what they write.

    Every other test gets `_no_minifiers`' copies.
    """


@pytest.fixture(autouse=True)
def _no_minifiers(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """A build in a test writes each `.min` copy as the file it is made from, not minified.

    `minify.page` runs `minhtml`, once per page,
    and `minify.assets` runs `minify.mjs` in `bun`,
    which minifies the stylesheets with `lightningcss` and the script with `oxc`.
    Each is a process of its own, and most tests that build check nothing they do.
    Only the processes are left out: `minify.page` still links the `.min` assets,
    or refuses a page that does not link them once,
    and every `.min` copy, and each asset's source map, is still written where it would be,
    so a test that reads a page's links or looks for a copy finds it.
    A test with `minifiers` runs the real ones;
    the offline build `built_site` waits for runs in a process of its own,
    which this does not reach, so `test_committed_site.py` checks the real ones too.
    """
    if "minifiers" in request.fixturenames:
        return

    def unminified(args: list[str], cwd: Path, stdin: str | None = None) -> None:
        if stdin is not None:
            # `minhtml`, reading the page from `stdin`.
            (cwd / args[args.index("--output") + 1]).write_text(stdin)
            return
        # `bun minify.mjs <directory> <file>...`
        directory, *names = args[2:]
        for name in names:
            source = cwd / directory / name
            dest = source.with_name(min_name(name))
            shutil.copyfile(source, dest)
            dest.with_name(f"{dest.name}.map").write_text("{}")

    monkeypatch.setattr("eta_publish.minify._run", unminified)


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
