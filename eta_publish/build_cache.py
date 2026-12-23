"""What a build makes from the pictures and the fonts and a later one reuses,
kept by what it is made from.

What the image index finds in each picture, each picture's copies for the page and for the PDF,
each picture cropped, encoded again, or given the logo, what comparing one with its source found,
each animated SVG's GIF and MP4,
each public comment's part of a video and the frame shown for it,
each chart drawn from a table, the `woff2` the pages load from each font, and the PDFs,
in the `CacheKind` folders under `build_cache_dir`:
one file each, named by a hash of everything it is made from,
its sources' bytes and what made it (the versions of Pillow and the libraries it encodes with,
of `fontTools` and `brotli`, of `matplotlib`, of Playwright and `ffmpeg`, or of `typst`,
what it is encoded at, and a hash of the code that makes it).
So a file found under the name a build would give it is what that build would make,
whichever build made it: this one's last, another publication's, or the drafts'.

A build links each into its own directory, or copies it across filesystems,
and makes only what it finds no file for.
Nothing in here is ever rewritten: every file is put in place whole, as a new file,
so a build reading one while another writes it reads the old file or the new, never half of one,
and a link in a build's directory keeps what it was linked to.

Each file says when it was last used by its modification time,
which every build that uses it sets,
and `prune_build_cache` removes the files no build has used for `UNUSED_LIFETIME`,
or for a PDF, which is large, `PDF_LIFETIME`.
Not anything a build didn't use: another build may be using it.

Never committed, and not a record of anything:
a build with none of it makes the same bytes, only more slowly.

Except the pictures themselves, in `images/recorded/`, which an offline build can't make:
see `build.keep_pictures`.
And the files a build downloaded, in `downloads/`, which it asks after before it uses them again:
see `downloads`.
"""

from collections.abc import Callable
from datetime import timedelta
from functools import cache
from hashlib import sha256
from importlib.metadata import version
from inspect import getsource
from os import environ, link, replace, utime
from pathlib import Path
from secrets import token_hex
from time import time
from typing import Literal, get_args

from platformdirs import user_cache_path

from . import PACKAGE_NAME
from .naming import link_or_copy, replace_bytes

BUILD_CACHE = "ETA_BUILD_CACHE"
"""Where `build_cache_dir` is instead, if set: for the tests that need one of their own, empty.

It stands in for the whole of `~/.cache/eta-publish`, the folders' parent,
though only the `CacheKind` folders are looked for in it:
not `fonts/`, `archive.json`, or `logo.json`, which are found where they always are,
or for the archive lookups where `archive.ARCHIVE_CACHE` says.
"""

CacheKind = Literal[
    "images/recorded",
    "images/found",
    "images/web",
    "images/print",
    "images/motion",
    "images/frames",
    "images/avatars",
    "images/checked",
    "images/edited",
    "downloads",
    "videos/clips",
    "charts",
    "woff2",
    "pdfs",
]
"""The folders under `build_cache_dir` the files are kept in, one for each kind of file.
The `woff2` folder is not under `fonts/`, which is `typst`'s font directory and holds only fonts.

The only folders `prune_build_cache` looks in, since the rest of the cache is not what builds make:
`fonts/`, `archive.json`, and `logo.json` are kept by rules of their own.
"""

UNUSED_LIFETIME = timedelta(days=7)
"""How long a file no build uses is kept.

A week, as the archive lookups' answers are kept,
and as GitHub keeps a cache no run restores, so CI never keeps one longer.
Every build uses all of what its publications make, so this is only what a build no longer makes:
a picture replaced or taken out,
and what a branch made that nothing has built for a week.
"""

PDF_LIFETIME = timedelta(days=1)
"""How long a PDF in `pdfs/` no build uses is kept.

Shorter than `UNUSED_LIFETIME`, since each has every picture of its publication in it:
an edit to one, or to the code that sets them, makes new ones of tens of megabytes,
which within a week are most of the cache, and most of what CI spends restoring and saving it.
One made again takes a second or two.
"""

PICTURE_LIFETIME = timedelta(days=90)
"""How long a picture in `images/recorded/` no build uses is kept.

Longer than `UNUSED_LIFETIME`, since nothing can make it again:
once it is replaced in the document, this may be the only copy
of what a branch that has not been built for a while still records.
"""

LIFETIMES: dict[CacheKind, timedelta] = {
    "images/recorded": PICTURE_LIFETIME,
    "pdfs": PDF_LIFETIME,
}
"""How long an unused file is kept in each folder that is not `UNUSED_LIFETIME`."""


def build_cache_dir() -> Path:
    """Where the `CacheKind` folders are: the cache, as `fonts.font_dir` is in it.

    Read on each call rather than resolved once, so a test can point it somewhere else.
    """
    override = environ.get(BUILD_CACHE, "")
    if override:
        return Path(override)
    return user_cache_path(PACKAGE_NAME)


@cache
def code_hash(*functions: Callable[..., object]) -> str:
    """A hash of the source of `functions`, so editing any of them makes what they made again."""
    source = "".join(getsource(function) for function in functions)
    return sha256(source.encode()).hexdigest()


@cache
def distribution_version(name: str) -> str:
    """The version of the package `name` installed, which its metadata is only read for once."""
    return version(name)


def cached_path(kind: CacheKind, key: str, suffix: str) -> Path:
    """Where the file of `kind` made from what `key` says is kept, ending in `suffix`.

    `key` is everything it is made from, so two files with the same key are interchangeable.
    """
    return build_cache_dir() / kind / f"{sha256(key.encode()).hexdigest()}{suffix}"


def link_cached(kept: Path, dest: Path) -> bool:
    """Link `kept` at `dest`, saying it was used, if it is there; whether it was.

    Not there because nothing made it yet, or because `prune_build_cache` removed it just now.
    """
    try:
        utime(kept)
        dest.parent.mkdir(parents=True, exist_ok=True)
        link_or_copy(kept, dest)
    except FileNotFoundError:
        return False
    return True


def read_cached(kept: Path) -> bytes | None:
    """What `kept` holds, saying it was used, or `None` if it is not there."""
    try:
        utime(kept)
        return kept.read_bytes()
    except FileNotFoundError:
        return None


def made_once(kind: CacheKind, key: str, suffix: str, make: Callable[[], bytes]) -> bytes:
    """What `make` makes from what `key` says, as some build already made it if one did."""
    kept = cached_path(kind, key, suffix)
    data = read_cached(kept)
    if data is None:
        data = make()
        cache_bytes(kept, data)
    return data


def cache_bytes(kept: Path, data: bytes) -> None:
    """Keep `data` as `kept`, for every build after."""
    replace_bytes(kept, data)


def is_cached(kept: Path) -> bool:
    """Whether `kept` is there, saying it was used if it is."""
    try:
        utime(kept)
    except FileNotFoundError:
        return False
    return True


def cache_file(kept: Path, source: Path) -> None:
    """Keep `source` as `kept`, linked rather than copied where it can be.

    So `source` must never be rewritten either, only replaced, as everything a build writes is.
    """
    kept.parent.mkdir(parents=True, exist_ok=True)
    # Linked at a name of its own first, then put in place, as `replace_bytes` puts a file.
    temporary = kept.with_name(f".{kept.name}.{token_hex(8)}")
    try:
        link(source, temporary)
    except OSError:
        replace_bytes(kept, source.read_bytes())
        return
    try:
        replace(temporary, kept)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def prune_build_cache() -> None:
    """Remove every file in the `CacheKind` folders no build has used for `UNUSED_LIFETIME`,
    or for what `LIFETIMES` says of its folder.

    Also what a build stopped partway left of a file it was putting in place.
    A file removed as a build reaches for it is one that build makes again.
    Nothing else in the cache, though it is the same directory.
    """
    now = time()
    for kind in get_args(CacheKind):
        lifetime = LIFETIMES.get(kind, UNUSED_LIFETIME)
        cutoff = now - lifetime.total_seconds()
        folder = build_cache_dir() / kind
        if not folder.is_dir():
            continue
        for kept in folder.iterdir():
            try:
                if kept.stat().st_mtime < cutoff:
                    kept.unlink()
            except FileNotFoundError:
                continue
