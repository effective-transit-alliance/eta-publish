"""The build itself: fetch, emit, compile, and the checks around them."""

import glob
import hashlib
import io
import json
import threading
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import TypedDict, TypeIs, cast, get_type_hints
lazy import shutil
lazy import subprocess

from rich.console import RenderableType
lazy from PIL import Image as Pillow
lazy from PIL import ImageSequence, UnidentifiedImageError

from . import console
from .archive import (
    ACCESS_KEY,
    ANONYMOUS_EVERY,
    ARCHIVES_JSON,
    IA_CONFIG,
    KEYS_PAGE,
    SECRET_KEY,
    anonymous_allowed,
    capture,
    check_pending,
    check_unreadable,
    count_pages,
    have_keys,
    missing,
    read_archive_index,
    uncounted,
    write_archive_index,
)
from .board_meeting import (
    RECORDING_JSON,
    look_up_recording,
    name_meeting,
    place_comments,
    read_recording,
    write_recording,
)
from .build_cache import (
    CacheKind,
    cache_bytes,
    cache_file,
    cached_path,
    code_hash,
    is_cached,
    link_cached,
    read_cached,
)
from .check_names import Check
from .checks import check, check_charts, check_described, check_pages, plural
from .docs_json import JsonObject
from .downloads import keep_pictures_of, kept_pictures_of
from .embeds import (
    EMBEDS_JSON,
    check_embeds,
    look_up,
    name_saved_comment_previews,
    read_embed_index,
    write_captions,
    write_embed_index,
)
from .embeds import download as download_embeds
from .emit.html import (
    CODE_BLOCK_LIMIT,
    CODE_BLOCK_WARN,
    Banner,
    HtmlEmitter,
    Piece,
    publication_page,
)
from .emit.markdown import MarkdownEmitter
from .emit.typst import TypstEmitter
from .json_values import json_str
from .logo import LOGO, warning_poster
from .naming import (
    ASSET_DIR,
    IMAGE_DIR,
    LIVE_SITE,
    PRINT_DIR,
    VIDEO_DIR,
    avatar_name,
    link_or_copy,
    partial_name,
    replace_bytes,
    squarespace_name,
    video_frame_name,
    warning_poster_name,
)
from .nodes import Document, Shown, SourceFinding, Span
from .parse import parse, read_review
from .style import style
lazy from .assets import read
lazy from .board_meeting_card import write_board_meeting_card
lazy from .board_meeting_hero import SPEAKERS, write_speakers
lazy from .fetch import FetchFailed, drive_file_name, fetch, live_document, open_comments
lazy from .fonts import fonts, woff2s
lazy from .images import (
    EXTENSIONS,
    MAX_AT_ONCE,
    Fetched,
    Recorded,
    as_published,
    download,
    draw_charts,
    fetch_committed,
    fetch_pictures,
    is_animated,
    original_name,
    svg_description,
    warn_of_recorded_sources,
    write_print_copies,
    write_web_copies,
)
lazy from .motion import write_motion_copies
lazy from .pdf import TypstMissing, compile_pdf, install_template
lazy from .site import check_kind, publication_kind, publication_path
lazy from .squarespace import squarespace_page


@dataclass(frozen=True)
class BuildOptions:
    """Everything the command line can vary about one build.

    A record rather than six parameters:
    all of these have to reach `build_one` from the argument parser,
    and a positional list that long is where a caller transposes two flags.
    """

    suggestions: str = "rejected"
    split: bool = False
    images: bool = True

    archive: bool = True
    """Whether to ask the Wayback Machine about the sources the publication cites.

    On, because a link is archived at the moment it is cited or not at the
    moment it is cited. Off is for a build that should touch nothing: the
    record still decides what every output says, so the pages are the same
    either way for a source already in it.
    """

    offline: bool = False
    """Whether to rebuild from the responses a previous build saved.

    No credentials, no network, and no way to notice a document that changed.
    A rebuild of what is committed, for a change to this code rather than to a doc.
    """

    committed: bool = False
    """Whether to build from the responses a previous build saved, fetching only the images.

    What the deploy builds, so that a merge publishes what was committed and reviewed,
    not whatever the documents say by the time it runs.
    The images are not committed, and the URIs to download them from expire,
    so each document is fetched for those alone, matched to the saved response by object id;
    a picture that is not the one `images.json` records is only warned of,
    and one there is no copy of anywhere fails its publication.
    Nothing is asked that would change what is committed:
    the record of the archive, the staff page's names, and `embeds.json`
    stand as the last build left them,
    so an embed with no record is not looked up and shows as a link, as it does offline.
    The videos of the embeds `embeds.json` records are downloaded, since they are not committed.
    """

    unpublished_url: str = field(kw_only=True)
    """Where `site/unpublished/` is served, which a preview's absolute links start with:
    `publications.toml`'s `[site] unpublished`."""

    published_url: str = field(kw_only=True)
    """Where `site/published/` is served, which a live page's absolute links start with:
    `publications.toml`'s `[site] published`."""

    embed_assets: bool = False
    """Whether `report.partial.html` carries its stylesheet and script rather than linking them.

    Linked by default, at `published_url`,
    so a fragment is 28 KB smaller and every publication shares one copy.
    A linked copy only exists once the site is pushed, though,
    so embedding is for a fragment to paste before then.
    """

    source_brackets: bool = False
    """Whether a cited link shows its `[n]` in the text where the device hovers.

    Off, the number is in the box hovering opens and in the Sources list,
    and not in the sentence, where a second numbering beside the footnotes' clutters it.
    """

    hosted_media: bool = True
    """Whether `report.partial.html` links its images and videos where the site serves them.

    The fragment is pasted into Squarespace, which has no way to upload a
    folder of images and names each one it is given by a hash nobody can
    predict, so each would otherwise be uploaded by hand and its link copied
    back one at a time. Linked on the site instead, the files the build already
    wrote are the ones the page shows. Off, it links them relative to itself,
    for a page served beside its `images/`.
    """

    comments: bool = True
    """Whether to ask how many comment threads are open.

    The one expensive question a build asks: it is a text export of the whole
    document rather than an API call, and it costs more than fetching the
    document does. Left unasked, the last answer stands, the way it already
    does for the service account that cannot ask it at all.
    """

    banners: bool = False
    """Whether each preview page says which kind of publication it is.

    Only the preview, `report.html`:
    the fragment, the Markdown, and the PDF are what is pasted and passed around.
    """

    built: Piece | None = None
    """What the banners say the build was built from, on the drafts site alone:
    see `provenance.says`. None for any other build,
    whose pages are committed and would otherwise change with every commit."""

    staff: tuple[str, ...] = ()
    """The names ETA's staff page lists, which a contributor is linked to the page by:
    read once for the whole build, see `staff.look_up`."""


DOC_JSON = "doc.json"
IMAGES_JSON = "images.json"
"""The saved API response, written by every build beside its outputs."""


def load(
    ref: str,
    suggestions: str = "rejected",
    cached: Path | None = None,
) -> JsonObject:
    """Resolve a reference to the document it names.

    A saved response can be the file itself or the directory holding it,
    so whatever a previous run produced can be handed straight back
    without knowing the filename inside it.

    Which tab to read is part of the reference, as `?tab=` in the URL,
    which is the only way it can be named in `publications.toml`.
    """
    path = Path(ref)
    if path.is_dir():
        saved = path / DOC_JSON
        if not saved.is_file():
            raise FileNotFoundError(f"{path} holds no {DOC_JSON}; is it a publication directory?")
        return json.loads(saved.read_text())
    if path.is_file():
        return json.loads(path.read_text())

    return fetch(ref, suggestions=suggestions, cached=cached)


REVIEW_KEYS = ("openSuggestions", "openComments")
"""What the fetch records about the editing still open on a document.

Left out of the response entirely when the account could not read it,
which is not the same as there being none.
"""


def carry_over_review(document: JsonObject, saved: Path) -> None:
    """Keep the last answer about suggestions and comments where this run has none.

    Reading suggestions needs edit access,
    and reading comments needs an export the service account is refused,
    which is what rebuilds the site in CI.
    Without this it would write a page saying nothing is open,
    differ from the committed one, and fail the check that the two match
    over something no document changed.
    A stale count beats a wrong one.
    """
    previous: JsonObject = {}
    if saved.is_file():
        try:
            previous = json.loads(saved.read_text())
        except OSError, ValueError:
            previous = {}
    for key in REVIEW_KEYS:
        if key not in document and key in previous:
            document[key] = previous[key]


def carry_over(previous: Path, dest: Path, doc: Document) -> None:
    """Copy what the last build of this publication left that this one reads.

    A build writes into a directory of its own and reads the last one's,
    so nothing is read from a file it is halfway through rewriting,
    and nothing it no longer writes is left behind:
    an image taken out of the document is not carried over, and so is gone.

    The records, which say what no saved response can: what each image was
    written as, what the archive and each platform said. And the files they
    name, which are not committed and so are only on disk: the images, the
    downloaded SVGs this document still links, and the embeds' thumbnails,
    videos, and channels' pictures. Those are hard-linked rather than copied, which is 50 MB a build
    does not copy; every write to one goes through `replace_bytes`, which puts
    a new file in its place and leaves the last build's copy alone.
    The records are copied, since each is rewritten.

    Not what the build makes from the pictures, which `build_cache` keeps in the cache,
    nor the posters or the outputs: every build writes those.
    """
    if previous.resolve() == dest.resolve():
        return
    dest.mkdir(parents=True, exist_ok=True)
    media: list[str] = []
    for record in (DOC_JSON, IMAGES_JSON, ARCHIVES_JSON, EMBEDS_JSON, RECORDING_JSON):
        if not (previous / record).is_file():
            continue
        shutil.copyfile(previous / record, dest / record)
        if record not in (IMAGES_JSON, EMBEDS_JSON):
            continue
        try:
            entries = json.loads((previous / record).read_text())
        except ValueError:
            continue
        files = [entry["file"] for entry in entries.values() if entry.get("file")]
        media += [f"{folder}/{name}" for name in files for folder in (IMAGE_DIR, VIDEO_DIR)]
        avatars = {entry["avatar"] for entry in entries.values() if entry.get("avatar")}
        media += [f"{IMAGE_DIR}/{avatar_name(avatar)}" for avatar in sorted(avatars)]
    media += [f"{IMAGE_DIR}/{original_name(image)}" for image in doc.images if image.vector]
    for name in media:
        if (previous / name).is_file():
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            link_or_copy(previous / name, dest / name)


def fragment_emitter(
    image_base: str,
    linked: str,
    pdf_href: str = "",
    source_brackets: bool = False,
    *,
    site_url: str,
) -> HtmlEmitter:
    """The emitter for `report.partial.html`:
    linking its stylesheet and script at `linked`, if given, and carrying them otherwise."""
    return HtmlEmitter(
        image_base=image_base,
        inline_css=not linked,
        inline_js=not linked,
        asset_base=linked,
        pdf_href=pdf_href,
        source_brackets=source_brackets,
        site_url=site_url,
    )


def write_split(
    doc: Document,
    outdir: Path,
    image_base: str = IMAGE_DIR,
    linked: str = "",
    source_brackets: bool = False,
    stem: str = "report",
    *,
    site_url: str,
) -> list[Path]:
    """One file per piece, named so paste order is obvious."""
    emitter = fragment_emitter(
        image_base, linked, source_brackets=source_brackets, site_url=site_url
    )
    pieces = [emitter.join(emitter.wrapped(group)) for group in emitter.groups(doc)]
    written = []
    for n, piece in enumerate(pieces, start=1):
        dest = outdir / partial_name(stem, n)
        dest.write_text(piece)
        written.append(dest)
    return written


def write_image_index(
    dest: Path,
    written: dict[str, Path],
    unpublished: dict[str, str] | None = None,
    sources: Mapping[str, str] | None = None,
    drive_files: Mapping[str, JsonObject] | None = None,
    findings: Mapping[str, SourceFinding] | None = None,
) -> None:
    """Record what each image was written as, and what is in it.

    The images are not committed,
    so without this nothing says whether a rebuild fetched the same pictures.

    The filename is here because it cannot be derived:
    a Docs `inlineObject` says nothing about what kind of file it is,
    so `.jpg` or `.png` is learned by fetching.

    The pixel size is here because only the written file knows it:
    Docs says how large an image is placed, not how large it is,
    and the crop applied on the way down changes the shape of the file.
    The HTML lays a row of figures out by it,
    and a build without the images has to write the same page.

    `sources` is the hash of the source file each picture was published from,
    for those published from one: see `Document.image_sources`.

    `drive_files` is the Drive file each SVG was named for, as `drive_files` gives them.

    `findings` is what is wrong with the pictures' sources: see `Document.image_findings`.

    Only written when images were downloaded:
    a `--no-images` build knows nothing about them
    and must not replace what a real build recorded.

    A download that turned up nothing is the same thing arrived at differently,
    and is why an empty result is refused rather than written.
    The caller only asks when the document has images,
    so nothing to record means none of them could be fetched,
    and recording that would erase the one file
    that says which pictures a complete build wrote.
    """
    if not written and (dest / IMAGES_JSON).exists():
        return
    code = _found_code()
    index: dict[str, JsonObject] = {}
    for object_id, path in sorted(written.items()):
        fields = _find(path) if path.suffix == ".svg" else _found_fields(path, code)
        index[object_id] = {"file": path.name, **fields, **_description(path)}
        if sources is not None and object_id in sources:
            index[object_id]["source_sha256"] = sources[object_id]
        if drive_files is not None and object_id in drive_files:
            index[object_id]["drive_file"] = drive_files[object_id]
        if findings is not None and object_id in findings:
            index[object_id]["source_finding"] = findings[object_id]
    for object_id, why in (unpublished or {}).items():
        index[object_id] = {"unpublished": why}
    index = dict(sorted(index.items()))
    (dest / IMAGES_JSON).write_text(json.dumps(index, indent=2, sort_keys=True) + "\n")


PICTURE_KIND: CacheKind = "images/recorded"
"""The folder in `build_cache_dir` the pictures themselves are kept in,
each under the hash `images.json` records for it."""


def _recorded_pictures(doc: Document, dest: Path) -> Iterator[tuple[Path, Path]]:
    """Each picture `images.json` in `dest` records a hash for:
    the file an offline build reads it from, and where it is kept in the cache.

    For an SVG, that file is the original it was downloaded as,
    which the published file is made from again on every build,
    though the hash is still the published file's, the only one recorded.
    Not a chart, which is drawn from the document.
    """
    index = dest / IMAGES_JSON
    if not index.exists():
        return
    recorded: dict[str, JsonObject] = json.loads(index.read_text())
    for image in doc.images:
        entry = recorded.get(image.object_id, {})
        digest = entry.get("pixels_sha256") or entry.get("sha256")
        if image.plot is not None or "file" not in entry or not digest:
            continue
        name = original_name(image) or json_str(entry["file"])
        file = dest / IMAGE_DIR / name
        yield file, cached_path(PICTURE_KIND, json_str(digest), file.suffix)


def keep_pictures(doc: Document, dest: Path) -> None:
    """Keep each picture `images.json` in `dest` records, for `restore_pictures`."""
    for file, kept in _recorded_pictures(doc, dest):
        if not is_cached(kept):
            cache_file(kept, file)


def kept_vectors(doc: Document, dest: Path) -> dict[str, Path]:
    """Where the cache has the SVG `images.json` in `dest` records for each figure of one,
    by object id, for those it has."""
    digests = recorded_digests(dest)
    kept = {
        image.object_id: cached_path(PICTURE_KIND, digests[image.object_id], ".svg")
        for image in doc.images
        if image.vector is not None and image.object_id in digests
    }
    return {object_id: path for object_id, path in kept.items() if is_cached(path)}


def restore_pictures(doc: Document, dest: Path) -> None:
    """Put back each picture `images.json` in `dest` records, for a build that downloads none.

    The pictures are not committed, so what is on disk is what the last download wrote,
    which may have been for another branch, where the document had another picture
    under the same name.
    `images.json` is committed, so it says which one this branch has.
    One that is not in the cache is left as it is on disk.
    """
    for file, kept in _recorded_pictures(doc, dest):
        link_cached(kept, file)


FOUND_KIND: CacheKind = "images/found"
"""The folder in `build_cache_dir`
what `write_image_index` found in each raster is kept in.

Not committed: `images.json` is, and is all that says what a build wrote;
this only lets a rebuild that changed no picture skip decoding every one
of them again (`_flatness` alone counts the colors of every pixel).
Each file holds the fields found in a raster, under the key `_found_key` gives it.
"""


class Found(TypedDict, total=False):
    """What `_find` learns about a file: each key from one of the functions it calls."""

    pixels_sha256: str
    sha256: str
    width: int
    height: int
    flatness: float
    animated: bool


FOUND_TYPES: Mapping[str, object] = get_type_hints(Found)
"""Each of `Found`'s keys and the type its value has, to check a record read back against.

Read off `Found` itself, so a field added there is checked without being listed twice.
"""


def _find(path: Path) -> Found:
    """What `write_image_index` records about `path`, besides its name and any description."""
    found: Found = {}
    found.update(_digest(path))
    found.update(_pixel_size(path))
    found.update(_flatness(path))
    found.update(_animated(path))
    return found


def _found_code() -> str:
    """A hash of the code that finds the fields, so editing any of it finds them again."""
    return code_hash(_find, _digest, _digest_of, _pixel_size, _flatness, _animated)


def _found_key(data: bytes, code: str) -> str:
    """What the fields found in a file of `data` depend on:
    its bytes, Pillow, `FLAT_COLORS`, and `code`."""
    parts = (hashlib.sha256(data).hexdigest(), Pillow.__version__, FLAT_COLORS, code)
    return json.dumps(parts)


def _cached_found(data: bytes, code: str) -> Found | None:
    """What `_find` found in a file of `data`, if some build already found it."""
    kept = read_cached(cached_path(FOUND_KIND, _found_key(data, code), ".json"))
    if kept is None:
        return None
    try:
        recorded: object = json.loads(kept)
    except ValueError:
        return None
    return recorded if _is_found(recorded) else None


def _found_fields(path: Path, code: str) -> Found:
    """What `_find` finds in the raster `path`, as some build already found it if one did."""
    data = path.read_bytes()
    found = _cached_found(data, code)
    if found is not None:
        return found
    fields = _find(path)
    kept = cached_path(FOUND_KIND, _found_key(data, code), ".json")
    cache_bytes(kept, (json.dumps(fields, indent=2, sort_keys=True) + "\n").encode())
    return fields


def pixels_sha256(data: bytes) -> str:
    """The `pixels_sha256` `images.json` records for a raster written as `data`,
    or nothing for a file that has no pixels.

    For naming a picture by what it shows before it is written:
    see `parse` for why the name depends on it.
    Read from what a build already found where one did, which is the usual case,
    since a picture placed in a document is downloaded by every build of it.
    """
    found = _cached_found(data, _found_code()) or _digest_of(data)
    return found.get("pixels_sha256", "")


def _is_found(fields: object) -> TypeIs[Found]:
    """Whether `fields`, read back from JSON, is shaped like a `Found`."""
    if not isinstance(fields, dict):
        return False
    return all(
        name in FOUND_TYPES and type(value) is FOUND_TYPES[name]
        for name, value in cast(dict[str, object], fields).items()
    )


def _digest(path: Path) -> Found:
    """A hash of what `path` shows: its decoded pixels, or its bytes for a file that has none.

    Google Docs serves the same picture in more than one encoding,
    switching between them from one download to the next:
    one Monthly Passes photo came down as three different JPEG files.
    Hashing the bytes made every build a coin toss as to whether `site/` changed.
    The pixels were the same each time,
    and the embedded color profiles differed by at most one level in one channel,
    so neither the profile nor any other metadata is hashed.

    Every frame is hashed, so an animation that changes partway through still shows,
    and in the file's own orientation:
    the EXIF tag that turns a photo upright is metadata too,
    and Docs has applied it by the time it serves the file.
    An SVG is a drawing rather than a grid, and is written by the build itself,
    so its bytes are already what it shows.
    """
    return _digest_of(path.read_bytes())


def _digest_of(data: bytes) -> Found:
    """`_digest` of a file holding `data`."""
    try:
        with Pillow.open(io.BytesIO(data)) as opened:
            digest = hashlib.sha256()
            for frame in ImageSequence.Iterator(opened):
                digest.update(f"{frame.mode} {frame.width}x{frame.height}\n".encode())
                digest.update(frame.tobytes())
            return {"pixels_sha256": digest.hexdigest()}
    except OSError, UnidentifiedImageError:
        return {"sha256": hashlib.sha256(data).hexdigest()}


def _pixel_size(path: Path) -> Found:
    """`path`'s width and height, or nothing for a file that has no pixels.

    An SVG has none: it is a drawing rather than a grid, and Pillow will not open one.
    Nothing else reads a size it did not get,
    so this stays a missing key rather than a guess.
    """
    try:
        with Pillow.open(path) as opened:
            return {"width": opened.width, "height": opened.height}
    except OSError, UnidentifiedImageError:
        return {}


FLAT_COLORS = 16
"""How many of an image's most common colors `_flatness` counts the pixels of."""


def _flatness(path: Path) -> Found:
    """The share of `path`'s pixels in its `FLAT_COLORS` most common colors, or nothing for an SVG.

    What tells a chart pasted as a raster from a photograph without looking at it:
    see `Document.image_flatness`.
    Of the full-size pixels, not a thumbnail's,
    since resampling blends colors and a Pillow release could change how.
    Rounded, so the committed `images.json` doesn't carry float noise.
    """
    try:
        with Pillow.open(path) as opened:
            pixels = opened.convert("RGB")
    except OSError, UnidentifiedImageError:
        return {}
    total = pixels.width * pixels.height
    colors = sorted((count for count, _ in pixels.getcolors(total) or []), reverse=True)
    return {"flatness": round(sum(colors[:FLAT_COLORS]) / total, 2)}


def _animated(path: Path) -> Found:
    """Whether `path` is an SVG that moves, recorded only where it does.

    See `Document.image_animated`.
    """
    if path.suffix != ".svg" or not is_animated(path.read_bytes()):
        return {}
    return {"animated": True}


def _description(path: Path) -> dict[str, str]:
    """What an SVG says it shows, as alt text, or nothing for any other file."""
    if path.suffix != ".svg":
        return {}
    alt = svg_description(path.read_bytes())
    return {"alt": alt} if alt else {}


def has_its_figures(dest: Path, doc: Document) -> bool:
    """Whether every figure's file is on disk under the name this build gives it.

    `has_its_images` asks the same of the names the last build wrote,
    which is not enough when the code now names an image differently:
    the old file is still there, the saved response is reused,
    and it has no `contentUri` to download the new name from.
    The extension is not known until the download, so any one will do.
    """
    images = dest / IMAGE_DIR
    drawn = [chart.figure for chart in doc.charts]
    return all(
        any(images.glob(f"{glob.escape(figure.image.filename)}.*"))
        for figure in doc.figures
        if figure.image.filename
        and not figure.image.vector
        and not any(figure is chart for chart in drawn)
    )


def has_its_images(dest: Path) -> bool:
    """Whether the last build's image files are still beside its response.

    The images are not committed and the response is,
    so a fresh checkout has a saved response describing pictures that are not there.
    Reusing that response is what makes the build write a page with no images in it:
    a saved `contentUri` expires within the hour and so is never saved,
    which leaves the download nothing to fetch from
    and the emitters no filename to write.

    Asked of `images.json` rather than of the directory,
    because only the index says which files a complete build wrote.
    An index that is missing or unreadable is not evidence that anything is gone,
    so it reads as present and the build goes on to answer the question itself.
    """
    try:
        recorded = json.loads((dest / IMAGES_JSON).read_text())
    except OSError, ValueError:
        return True
    return all(
        (dest / IMAGE_DIR / entry["file"]).exists()
        for entry in recorded.values()
        if "file" in entry
    )


def read_image_index(dest: Path, doc: Document) -> None:
    """Tell `doc` what the last build's images were written as, and how large.

    Neither can be derived. A Docs `inlineObject` says nothing about what kind
    of file it is, so `.jpg` or `.png` is learned by fetching; Docs says how
    large an image is placed rather than how large it is, and the crop applied
    on the way down changes the shape of the file.

    The files are not committed and `images.json` is, which makes it the record
    of both. A build that downloads them learns it first-hand and this changes
    nothing; a build that skips the download has nothing else to go on, and
    `require_image_index` is why it can count on this being here.
    """
    index = dest / IMAGES_JSON
    if not index.exists():
        return
    for object_id, entry in json.loads(index.read_text()).items():
        if "file" in entry:
            doc.image_files.setdefault(object_id, entry["file"])
        if "width" in entry and "height" in entry:
            doc.image_shapes.setdefault(object_id, (entry["width"], entry["height"]))
        if "flatness" in entry:
            doc.image_flatness.setdefault(object_id, entry["flatness"])
        if "alt" in entry:
            doc.image_alts.setdefault(object_id, entry["alt"])
        if entry.get("animated"):
            doc.image_animated.add(object_id)
        if "unpublished" in entry:
            doc.unpublished.setdefault(object_id, entry["unpublished"])


def require_image_index(dest: Path, doc: Document) -> None:
    """Refuse to skip the download when nothing records what was downloaded.

    Skipping is for not fetching 18 MB again, not for building in the dark.
    Whatever is fetched stays on disk and `download` leaves it there,
    so the cost this avoids is paid once and never again,
    and one build that pays it leaves the `images.json` every later one reads.

    Without it there is no filename and no shape, and the page that comes out
    links every picture by a stem with no extension and lays the rows out
    differently from the page beside it in the repository.
    """
    if not (dest / IMAGES_JSON).exists():
        raise ValueError(
            f"no `{IMAGES_JSON}` here, so nothing says what this publication's "
            f"{len(doc.images)} images were written as; "
            "build it once with the download before building it without"
        )


OBJECT_PROPERTIES = {
    "inlineObjects": "inlineObjectProperties",
    "positionedObjects": "positionedObjectProperties",
}
"""Where each kind of embedded object keeps the object itself.

An image floating on the page and one sitting in the text
are the same `embeddedObject` reached by a different name.
Both carry a `contentUri`, so both have to be stripped of it,
including `positionedObjects`, which nothing reads yet.
"""


def without_content_uris(document: JsonObject) -> JsonObject:
    """The response as it is worth saving: no `contentUri` values.

    A `contentUri` is a signed URL that expires within the hour,
    so a saved one is dead on arrival and changes on every fetch,
    which made re-publishing an unedited document a diff in a committed file.

    The parser treats an inline object with `imageProperties` as an image
    whether or not a URI came with it,
    so everything but the download works from a saved response.
    """
    stripped = dict(document)
    for collection, properties in OBJECT_PROPERTIES.items():
        objects = document.get(collection)
        if not objects:
            continue
        stripped[collection] = {
            object_id: _without_uri(embedded, properties) for object_id, embedded in objects.items()
        }
    return stripped


def _without_uri(embedded_object: JsonObject, properties_key: str) -> JsonObject:
    properties = embedded_object.get(properties_key, {})
    embedded = properties.get("embeddedObject", {})
    if "imageProperties" not in embedded:
        return embedded_object
    image_properties = {k: v for k, v in embedded["imageProperties"].items() if k != "contentUri"}
    return {
        **embedded_object,
        properties_key: {
            **properties,
            "embeddedObject": {**embedded, "imageProperties": image_properties},
        },
    }


def content_uris(document: JsonObject) -> dict[str, str]:
    """The `contentUri` of each image in `document`, by its object id."""
    return {
        object_id: uri
        for collection, properties in OBJECT_PROPERTIES.items()
        for object_id, embedded_object in document.get(collection, {}).items()
        if (
            uri := embedded_object.get(properties, {})
            .get("embeddedObject", {})
            .get("imageProperties", {})
            .get("contentUri")
        )
    }


def with_content_uris(saved: JsonObject, uris: Mapping[str, str]) -> JsonObject:
    """`saved` with each image's `contentUri` taken from `uris`, those of the document as it is now.

    Matched by object id, which names a slot in the document rather than what is in it,
    so the picture there may have changed: `images.fetch_committed` compares it.
    Nothing else is taken, so the response saved afterwards is `saved` again, byte for byte.

    An image in `saved` that `uris` has none for
    was taken out or replaced after `saved` was, and is left with no `contentUri`:
    `images.fetch_committed` finds another copy of it, if there is one.
    """
    filled = dict(saved)
    for collection, properties_key in OBJECT_PROPERTIES.items():
        objects = saved.get(collection)
        if not objects:
            continue
        filled[collection] = {}
        for object_id, embedded_object in objects.items():
            properties = embedded_object.get(properties_key, {})
            embedded = properties.get("embeddedObject", {})
            if "imageProperties" not in embedded or object_id not in uris:
                filled[collection][object_id] = embedded_object
                continue
            image_properties = {**embedded["imageProperties"], "contentUri": uris[object_id]}
            filled[collection][object_id] = {
                **embedded_object,
                properties_key: {
                    **properties,
                    "embeddedObject": {**embedded, "imageProperties": image_properties},
                },
            }
    return filled


def _edition(document: JsonObject, suggestions: str) -> str:
    """What `document` is of, which its images are the same for as long as it is:
    the document, the tab, and the moment it was last edited."""
    keys = ("documentId", "tabId", "modifiedTime")
    return " ".join([*(str(document.get(key, "")) for key in keys), suggestions])


def _downloaded(document: JsonObject, doc: Document) -> set[str]:
    """The object id of each image in `document`, parsed as `doc`,
    whose picture a build downloads from it, as it does no chart's or SVG's."""
    pasted: set[str] = set()
    for objects in OBJECT_PROPERTIES:
        pasted.update(document.get(objects, {}))
    return pasted & {
        image.object_id for image in doc.images if image.plot is None and image.vector is None
    }


def recorded_pictures(directory: Path) -> dict[str, Recorded]:
    """What `images.json` in `directory` says of each raster, by object id,
    for a build from what is committed to publish the same ones."""
    index = directory / IMAGES_JSON
    if not index.exists():
        return {}
    types = {extension: content_type for content_type, extension in EXTENSIONS.items()}
    entries: dict[str, JsonObject] = json.loads(index.read_text())
    recorded: dict[str, Recorded] = {}
    for object_id, entry in entries.items():
        if "pixels_sha256" not in entry:
            continue
        pixels = json_str(entry["pixels_sha256"])
        suffix = Path(json_str(entry["file"])).suffix
        recorded[object_id] = Recorded(
            types[suffix],
            pixels,
            json_str(entry.get("source_sha256", "")),
            cached_path(PICTURE_KIND, pixels, suffix),
        )
    return recorded


def recorded_findings(directory: Path) -> dict[str, SourceFinding]:
    """What `images.json` in `directory` says is wrong with each picture's source, by object id."""
    index = directory / IMAGES_JSON
    if not index.exists():
        return {}
    recorded: dict[str, JsonObject] = json.loads(index.read_text())
    return {
        object_id: entry["source_finding"]
        for object_id, entry in recorded.items()
        if "source_finding" in entry
    }


def recorded_drive_names(directory: Path) -> dict[str, str]:
    """What `images.json` in `directory` says each Drive file an SVG was named for is called,
    by the file's id."""
    index = directory / IMAGES_JSON
    if not index.exists():
        return {}
    recorded: dict[str, JsonObject] = json.loads(index.read_text())
    files = [entry["drive_file"] for entry in recorded.values() if "drive_file" in entry]
    return {json_str(file["id"]): json_str(file["name"]) for file in files}


def asked_drive_names(unnamed: Document) -> dict[str, str]:
    """What Drive calls each SVG `unnamed` links by nothing but its address, by the file's id.

    `unnamed` is parsed without any of their names, so has no title for each.
    One Drive does not answer for is left out, since downloading it is what warns of that.
    """
    vectors = [image.vector for image in unnamed.images if image.vector is not None]
    # Once each, in the order the document has them.
    asked = list(dict.fromkeys(v.file_id for v in vectors if v.file_id and not v.title))
    if not asked:
        return {}

    def name(file_id: str) -> str | None:
        with suppress(FetchFailed):
            return drive_file_name(file_id)
        return None

    with ThreadPoolExecutor(max_workers=min(len(asked), MAX_AT_ONCE)) as pool:
        named = zip(asked, pool.map(name, asked), strict=True)
        return {file_id: called for file_id, called in named if called is not None}


def drive_files(doc: Document, names: Mapping[str, str]) -> dict[str, JsonObject]:
    """The id and name of the Drive file each SVG in `doc` is named for, one of `names`,
    by object id, for `images.json` to record."""
    return {
        image.object_id: {"id": image.vector.file_id, "name": names[image.vector.file_id]}
        for image in doc.images
        if image.vector is not None and image.vector.file_id in names
    }


def recorded_pixels(directory: Path) -> dict[str, str]:
    """What `images.json` in `directory` says each picture's pixels hash to, by object id.

    Only the rasters: a drawn chart or an SVG has no pixels to hash,
    and an unpublished picture has no file.
    """
    index = directory / IMAGES_JSON
    if not index.exists():
        return {}
    recorded: dict[str, JsonObject] = json.loads(index.read_text())
    return {
        object_id: json_str(entry["pixels_sha256"])
        for object_id, entry in recorded.items()
        if "pixels_sha256" in entry
    }


def recorded_digests(directory: Path) -> dict[str, str]:
    """The hash `images.json` in `directory` records for each picture, by object id:
    of a raster's pixels, or of an SVG's bytes."""
    index = directory / IMAGES_JSON
    if not index.exists():
        return {}
    recorded: dict[str, JsonObject] = json.loads(index.read_text())
    return {
        object_id: json_str(entry.get("pixels_sha256") or entry["sha256"])
        for object_id, entry in recorded.items()
        if "pixels_sha256" in entry or "sha256" in entry
    }


def warn_of_changed(doc: Document, committed: dict[str, str], now: dict[str, str]) -> None:
    """Warn of each picture that is not the one `committed`, in a build from what is committed.

    Warned of rather than refused: a picture out of date is no reason
    to hold back the rest of the page, let alone the rest of the site.
    A raster by its pixels, never its bytes: Docs re-encodes a picture from one download
    to the next, which changes every byte and not one pixel (see `_digest`).
    """
    for image in doc.images:
        if image.plot is not None or image.object_id in doc.unpublished:
            continue
        if committed.get(image.object_id, now.get(image.object_id)) != now.get(image.object_id):
            doc.warn(
                Check.IMAGE_CHANGED,
                "image {} has changed since `site/` was committed, and is published as it is now; "
                "rebuild `site/` and commit it",
                Shown(image.filename),
            )


# The stylesheets and the script every publication page shares, and the formatter
# each is read by. Written once per build rather than into each page.
SHARED_ASSETS = (
    "page.css",
    "publication.css",
    "publication.js",
    # The pages' tab icon, as well as what a chart credited to ETA carries.
    "logo.svg",
)

FONT_DIR = "fonts"
"""Where in `ASSET_DIR` the `woff2` of each font in `fonts.PAGE_FONTS` is, which `page.css` loads.
Built from the cached `ttf` by every build, and not committed."""


def write_assets(siteroot: Path, doc: Document, fonts_dir: Path) -> list[Path]:
    """The one copy of what every publication page links.

    Written as they are; `format.tree` lays out and checks the whole build
    afterwards, these among the rest.
    The fonts are made from the ones in `fonts_dir`, as `fonts.fonts` returns it.
    Each `woff2` carries the font's copyright and license in its `name` table,
    as the `ttf` does, which is how the Open Font License lets a font travel.
    """
    dest = siteroot / ASSET_DIR
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for name in SHARED_ASSETS:
        path = dest / name
        path.write_text(read(name))
        written.append(path)
    for name, data in woff2s(fonts_dir).items():
        path = dest / FONT_DIR / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        written.append(path)
    written += write_posters(doc, dest)
    return written


def write_frames(doc: Document, dest: Path) -> None:
    """The first frame of each served video with no `Warning:`:
    what the page, the PDF, and the Markdown show of it until it plays.

    Made from the video on disk, so offline as well, and again only when the video is newer.
    A video not on disk has no frame, and its PDF is not built, as for a missing picture.
    """
    for embed in doc.embeds:
        file = doc.served_video(embed)
        if file is None or embed.warning:
            continue
        video = dest / VIDEO_DIR / file
        frame = dest / IMAGE_DIR / video_frame_name(file)
        if not video.exists() or (
            frame.exists() and frame.stat().st_mtime >= video.stat().st_mtime
        ):
            continue
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg is None:
            doc.warn(
                Check.FFMPEG_MISSING,
                "{} is not on PATH, so {} has no frame for the PDF",
                Shown("ffmpeg"),
                Shown(file),
            )
            return
        frame.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(video),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(frame),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            doc.warn(
                Check.VIDEO_FRAME_FAILED,
                "{} could not take a frame from {}: {}",
                Shown("ffmpeg"),
                Shown(file),
                result.stderr.strip(),
            )


def write_posters(doc: Document, dest: Path) -> list[Path]:
    """What each kind of warning this publication's videos carry shows before its video does.

    Made from the logo rather than kept, so an edit to the logo reaches them.
    Into the site's assets for the page, and beside the print copies for the PDF,
    which can only read what is under the publication.
    """
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for kind in sorted({embed.warning_kind for embed in doc.embeds if embed.warning}):
        path = dest / warning_poster_name(kind)
        # Replaced rather than rewritten: `dest` holds links to the print copies every build reuses.
        replace_bytes(path, warning_poster(LOGO.read_text(), kind).encode())
        written.append(path)
    return written


def asset_base(path: str) -> str:
    """`ASSET_DIR` as seen from a publication at `path`, which says how deep it is.

    Relative rather than rooted at `/`, because the site is served from
    wherever Pages puts it and a publication's own `URL:` decides its depth.
    """
    return "/".join([".."] * len(PurePosixPath(path).parts) + [ASSET_DIR])


UNWARNED = "published"
"""What names a live publication's outputs as `site/published/` takes them,
as `report.published.partial.html`: linking the published host, and without the warnings."""


def pdf_name(stem: str) -> str:
    """What `typst` compiles `<kind>.typ` to, beside it, for the outputs named `stem`.

    The preview's name for the published copies too: `report.published.pdf`
    is served in `site/published/` as the `report.pdf` its page links.
    """
    return f"{stem.partition('.')[0]}.pdf"


def markdown_name(stem: str) -> str:
    """The Markdown written for the outputs named `stem`, `report.md` or `statement.md`."""
    return f"{stem}.md"


def media_base(path: str, site_url: str) -> str:
    """Where the site serves the images of the publication at `path`, as a URL."""
    return f"{site_url}/{path}/{IMAGE_DIR}"


def emit(
    doc: Document,
    outdir: Path,
    assets: str = ASSET_DIR,
    images: str = IMAGE_DIR,
    linked: str = "",
    pdf: str = "",
    cards: str = "",
    url: str = "",
    source_brackets: bool = False,
    stem: str = "report",
    page_url: str = "",
    banner: Banner | None = None,
    *,
    site_url: str,
) -> dict[str, Path]:
    """Run each emitter,
    reporting the ones not yet implemented rather than failing the whole build for them.

    `pdf` is where `report.partial.html` links the PDF: the site's copy, since the fragment
    is pasted into Squarespace, which does not serve it. `report.html` links its neighbor.
    `cards` is where the site serves the images, for the share card's absolute URL,
    and `url` is where it serves this publication, for `og:url`.
    `page_url` is the live page, for the PDF to link its videos' figures on.
    A `stem` that is more than the kind, `report.published`,
    writes only the files `site/published/` takes, so not `report.html`, which is the preview,
    nor `report.squarespace.html`, the preview as etany.org shows it.
    `banner` goes on `report.html` and nowhere else:
    the fragment, the Markdown, and the PDF are what is pasted and passed around.
    """
    outdir.mkdir(parents=True, exist_ok=True)
    emitters = {
        partial_name(stem): fragment_emitter(
            images, linked, pdf, source_brackets, site_url=site_url
        ),
        markdown_name(stem): MarkdownEmitter(),
        f"{stem}.typ": TypstEmitter(site_url=site_url, page_url=page_url),
    }
    written: dict[str, Path] = {}
    if "." in stem:
        return _emit_each(doc, outdir, emitters, written)
    # `report.html` or `statement.html`, the whole publication as a page,
    # as `report.md` and `report.pdf` are in theirs;
    # `report.partial.html` beside it is the fragment, a piece of a page rather than one.
    # `index.html` is linked to it once the site is laid out, by `publish.index_links`.
    page = outdir / f"{stem}.html"
    page.write_text(
        publication_page(
            doc,
            asset_base=assets,
            pdf_href=pdf_name(stem),
            card_base=cards,
            page_url=url,
            source_brackets=source_brackets,
            banner=banner,
            site_url=site_url,
        )
    )
    written[page.name] = page
    # `report.squarespace.html`: the fragment as it is pasted, so with no warnings,
    # which are for whoever reviews a build, in the page Squarespace shows it in.
    squarespace = outdir / squarespace_name(stem)
    squarespace.write_text(
        squarespace_page(
            fragment_emitter(images, linked, pdf, source_brackets, site_url=site_url).emit(
                replace(doc, warnings=[])
            ),
            doc.title,
            f"{LIVE_SITE}{doc.slug}",
        )
    )
    written[squarespace.name] = squarespace
    return _emit_each(doc, outdir, emitters, written)


def _emit_each(
    doc: Document,
    outdir: Path,
    emitters: dict[str, HtmlEmitter | MarkdownEmitter | TypstEmitter],
    written: dict[str, Path],
) -> dict[str, Path]:
    """Run each emitter into `outdir`, adding what it wrote to `written`."""
    for name, emitter in emitters.items():
        try:
            source = emitter.emit(doc)
        except NotImplementedError as e:
            console.write(console.note("skipped {}: not implemented ({})", Shown(name), str(e)))
            continue
        dest = outdir / name
        dest.write_text(source)
        written[name] = dest
    return written


ANONYMOUS_WARNED = threading.Event()
"""Set once the run has said it is capturing anonymously, to say it again at the end."""


def anonymous_warning() -> RenderableType:
    """What capturing without keys costs, and how not to."""
    return console.alarm(
        "Capturing sources WITHOUT archive.org keys",
        "No archive.org keys were found, so new captures are asked for anonymously:\n"
        "  • slow: one every {} seconds, so a dozen new sources is minutes\n"
        "  • rate-limited much harder: builds stop more often and need rerunning\n"
        "  • vaguer: a failed capture says less about why\n"
        "  • never done in CI, where those sources stay unarchived\n"
        "\n"
        "To use an account, set {} and {} from {},\n"
        "or run {} (or point {} at its {}).",
        str(int(ANONYMOUS_EVERY.total_seconds())),
        Shown(f"${ACCESS_KEY}"),
        Shown(f"${SECRET_KEY}"),
        console.Linked(KEYS_PAGE),
        Shown("ia configure"),
        Shown(f"${IA_CONFIG}"),
        Shown("ia.ini"),
    )


def warn_anonymous() -> None:
    """Say, once a run however many publications it builds, what capturing without keys costs.

    Again after the summary, from `publish`: said while the first publication with a
    new source was building, it scrolls away under every publication after it.
    """
    with _WARNING_ANONYMOUS:
        if ANONYMOUS_WARNED.is_set():
            return
        ANONYMOUS_WARNED.set()
    console.write(anonymous_warning())


_WARNING_ANONYMOUS = threading.Lock()


def counted_pages(doc: Document, only: set[str] | None = None) -> None:
    """Count the pages of the PDFs cited by page, saying which are being downloaded."""
    wanted = [url for url in uncounted(doc) if only is None or url in only]
    if not wanted:
        return
    console.step("counting the pages of cited PDFs")
    with (
        console.progress("counting PDF pages", len(wanted)) as along,
        console.watching() as rows,
    ):
        count_pages(doc, only=set(wanted), rows=rows, along=along)


def archive_sources(doc: Document) -> None:
    """Find or make a capture of every source nothing has one for yet.

    Part of an ordinary build rather than a step somebody remembers to run: a
    source is archived because it was cited, and the moment it was cited is
    this one. Captured later, the snapshot is of whatever the page said later,
    which is not what the publication read.

    Only what is missing, so the cost is a handful of lookups on the build
    after a draft gains a link, and the whole of a publication's sources only on the
    first build that asks.

    Every one of them is asked of the replay, which is half a second and is what
    finds a capture somebody else has just made. What a build without keys skips,
    for a week, is the index query that confirms there is none: that one is slow,
    and nothing is written down for it either way.

    Asking what the Wayback Machine already holds needs no account, and most of
    what these publications cite is already in it. That half runs on every build.
    Asking for a new capture needs keys, and without them the sources nothing
    has captured are left as they are, to be asked for by a build that can.
    """
    wanted = missing(doc)
    if not wanted:
        return
    if not have_keys() and anonymous_allowed():
        warn_anonymous()
    console.write(console.note(f"looking up {plural(len(wanted), 'source')} in the archive"))
    with (
        console.progress("checking the archive", len(wanted)) as along,
        console.watching() as rows,
    ):
        found, submitted = capture(doc, along=along, rows=rows)
    # A list of clauses and the values in them, joined once at the end: a
    # value is handed to the log as the value it is, so a clause is a template
    # and its values rather than a finished string.
    said: list[tuple[str, tuple[Span | console.Linked, ...]]] = [
        (f"{plural(found, 'source')} already archived", ())
    ]
    if submitted:
        said.append((f"{plural(submitted, 'source')} captured", ()))
    left = len(missing(doc))
    if left and not have_keys():
        said.append(
            (
                f"{left} not archived and no keys to ask for a capture; "
                "set {} and {} from {}",
                (Shown(f"${ACCESS_KEY}"), Shown(f"${SECRET_KEY}"), console.Linked(KEYS_PAGE)),
            )
        )
    elif left:
        said.append((f"{left} could not be captured", ()))
    console.write(
        console.note(
            "; ".join(template for template, _ in said),
            *(value for _, values in said for value in values),
        )
    )


def check_code_block_size(doc: Document, publication: Path) -> None:
    """Say something before a paste fails, not after.

    Asked once the tree has been formatted, because that is what the file
    will be when it is pasted: laying it out adds around an eighth to it,
    and a limit checked against the bytes before that is not the limit.
    """
    size = publication.stat().st_size
    if size > CODE_BLOCK_LIMIT:
        doc.warn(
            Check.CODE_BLOCK_TOO_LARGE,
            f"{publication.name} is {size:,} bytes, over Squarespace's "
            f"{CODE_BLOCK_LIMIT:,} byte code block limit; "
            "split it at h2 boundaries with {}",
            Shown("--split"),
        )
    elif size > CODE_BLOCK_WARN:
        doc.warn(
            Check.CODE_BLOCK_NEAR_LIMIT,
            f"{publication.name} is {size:,} bytes, within Squarespace's "
            f"{CODE_BLOCK_LIMIT:,} byte limit but large enough that the editor "
            "may be slow to save it",
        )


def build_pdf(source: Path, outdir: Path, skipped_images: bool, fonts_dir: Path) -> Path | None:
    """Compile the publication PDF, reporting rather than failing the whole build.

    The `.typ` is written either way,
    so a missing `typst` or a compile error costs the PDF and nothing else.
    `fonts_dir` is the fonts it is set in, as `fonts.fonts` returns them.
    """
    if skipped_images:
        console.write(
            console.note(
                "skipping the PDF because images were not downloaded; "
                "Typst embeds them from disk, so it needs the real files"
            ),
        )
        return None

    install_template(outdir)
    try:
        return compile_pdf(source, fonts_dir)
    except TypstMissing:
        # Said here rather than raised with the exception: the exception is
        # control flow, and a sentence with a command and a URL in it is
        # written where the values in it can be handed over as values.
        console.write(
            console.note(
                "{} is not on PATH, so the PDF was not built. Install it with {} "
                "or from {}, then rerun. The {} source has already been written.",
                Shown("typst"),
                Shown("mise use -g typst"),
                console.Linked("https://typst.app/"),
                Shown(".typ"),
            )
        )
    except RuntimeError as e:
        # `typst`'s own diagnostics, verbatim: what it quotes out of the source
        # it was compiling is not this codebase's prose to pick values out of.
        console.write(console.warning("{}", str(e)))
    return None


def write_outputs(
    doc: Document,
    dest: Path,
    path: str,
    options: BuildOptions,
    site_url: str,
    stem: str,
    skipped_images: bool,
    fonts_dir: Path,
    page_url: str = "",
    banner: Banner | None = None,
) -> None:
    """Write the publication's outputs as `stem.*`, linking the site at `site_url`, and its PDF.

    Twice for a publication that is published: as `report.*` for the preview, linking the preview's
    host, and as `report.published.*` for `site/published/`, linking the published host,
    or `statement.*` and `statement.published.*` for a statement,
    and without the warnings, which are for whoever reviews a build and never for a reader.
    """
    images = media_base(path, site_url) if options.hosted_media else IMAGE_DIR
    linked = "" if options.embed_assets else f"{site_url}/{ASSET_DIR}"
    pdf = f"{site_url}/{path}/{pdf_name(stem)}" if options.hosted_media else pdf_name(stem)
    written = emit(
        doc,
        dest,
        asset_base(path),
        images,
        linked,
        pdf,
        media_base(path, site_url),
        f"{site_url}/{path}/",
        options.source_brackets,
        stem=stem,
        site_url=site_url,
        page_url=page_url,
        banner=banner,
    )
    typ = written.get(f"{stem}.typ")
    if typ is not None:
        console.step("compiling the PDF")
        build_pdf(typ, dest, skipped_images, fonts_dir)
    if options.split:
        write_split(
            doc, dest, images, linked, options.source_brackets, stem=stem, site_url=site_url
        )


def build_one(
    ref: str,
    outdir: Path,
    options: BuildOptions,
    verify: Callable[[Document], None] | None = None,
    cached: Path | None = None,
    previous: Path | None = None,
    read_from: Path | None = None,
    publishes: bool = False,
    banner: Callable[[Document], Banner] | None = None,
    images_from: str | None = None,
) -> tuple[Document, str]:
    """Build one publication, returning it and the site-relative path it went to.

    `publishes` is a publication out on a live page this build writes,
    which writes its outputs a second time for `site/published/`.

    The whole per-document order of operations lives here, and only here.

    Where a publication goes comes from its own front matter, inside the document,
    so the destination is unknown until the document has been read.
    That is why the response is not written on the way in:
    it is saved into the publication's directory afterwards,
    whether it came from the API or from a previous build.

    `verify` is the caller's chance to say this is not the document it meant,
    given the parsed document and called before anything is written.

    `cached` is the response the last build of this publication saved, if there is one.
    It is not read unless Drive says the document has not been edited since,
    which is a cheaper question than any of the ones it saves asking.

    `previous` is the directory the last build of this publication wrote, if it
    was not this one: what it recorded is carried over before anything reads it.
    Without one, it is the publication's own path under `read_from`, the last site.

    `banner` says which kind of publication the preview page is, given the parsed document.

    `images_from` is the document itself, for a `ref` that is the response the last build saved,
    to download the images from: see `BuildOptions.committed`.
    """
    console.step(
        "reading the saved response"
        if options.offline or images_from is not None
        else "fetching the document"
    )
    # Counted while the rest is built, up to the checks, which are the first to use it.
    counting: Future[int | None] | None = None
    if options.comments and not options.offline and images_from is None and not Path(ref).exists():
        aside = ThreadPoolExecutor(max_workers=1)
        counting = aside.submit(open_comments, ref)
        aside.shutdown(wait=False)
    document = load(ref, options.suggestions, cached)
    console.step("parsing")
    doc = parse(document)
    if verify is not None:
        # Before the first directory is made,
        # so a wrong answer leaves no publication's worth of files behind.
        verify(doc)
    path = publication_path(doc)
    # Refused here as well as checked against an entry:
    # a document named on the command line has no entry to check it.
    kind = publication_kind(doc)
    dest = outdir / path
    if previous is None and read_from is not None:
        previous = read_from / path
    if previous is not None and previous.is_dir():
        carry_over(previous, dest, doc)
    # What the pictures were when the saved response was, read before this build records its own.
    recorded: dict[str, Recorded] = {}
    digests: dict[str, str] = {}
    if images_from is not None and previous is not None:
        recorded = recorded_pictures(previous)
        digests = recorded_digests(previous)
    # What the pictures were when the last build wrote them, which is what names them
    # in a build that does not download them: see `parse`.
    known = recorded_pixels(dest)
    # Drive is not asked by a build from what is committed, whose names were reviewed.
    names = recorded_drive_names(dest)
    if options.images and not options.offline and images_from is None:
        names |= asked_drive_names(doc)
    refetched = False
    if images_from is not None and options.images and doc.images:
        console.step("fetching the document for its images")
        live = live_document(images_from, options.suggestions)
        document = with_content_uris(document, content_uris(live))
        refetched = True
    if refetched or known or names:
        doc = parse(document, known, names)
        if verify is not None:
            verify(doc)
    # Only a reused response: a fetched one has the URIs to download from.
    reused = cached is not None and '"contentUri"' not in json.dumps(document)
    # A figure downloaded from its own source is still checked against the document's copy,
    # which only a response with the URIs can download.
    checks_live = any(image.live_uri and image.vector is None for image in doc.images)
    if (
        reused
        and options.images
        and not options.offline
        and (checks_live or not has_its_figures(dest, doc))
    ):
        # The document was not edited, so neither were its pictures, which the cache may have.
        kept_uris = kept_pictures_of(_edition(document, options.suggestions))
        uris = kept_uris if _downloaded(document, doc) <= kept_uris.keys() else None
        if uris is None:
            console.step("fetching the document again for its images")
            live = live_document(ref, options.suggestions)
            # The same document still, unless it was edited in the moment since Drive was asked.
            if all(document.get(key) == value for key, value in without_content_uris(live).items()):
                uris = content_uris(live)
        document = (
            with_content_uris(document, uris)
            if uris is not None
            else load(ref, options.suggestions)
        )
        doc = parse(document, known, names)
        if verify is not None:
            verify(doc)
    # A build that downloads the pictures names them for what they show now,
    # which only their bytes say, so they are fetched before anything uses a name.
    fetched: dict[str, Fetched] = {}
    if options.images and not options.offline and doc.images:
        console.step("downloading the images")
        # For the archived copies of the pictures' sources.
        read_archive_index(dest, doc)
        if images_from is None:
            fetched = fetch_pictures(doc)
            uris = content_uris(document)
            wanted = _downloaded(document, doc) & uris.keys()
            keep_pictures_of(
                _edition(document, options.suggestions),
                {object_id: uris[object_id] for object_id in sorted(wanted)},
            )
        else:
            fetched = fetch_committed(doc, recorded)
        # Hashed as `images.json` will record them: cropped, as they are written.
        # The crop warns into a document of its own, as `download` warns into this one.
        now = {
            image.object_id: pixels_sha256(
                as_published(image, fetched[image.object_id], Document())
            )
            for image in doc.images
            if image.object_id in fetched
        }
        pixels = known | {object_id: digest for object_id, digest in now.items() if digest}
        if pixels != known:
            doc = parse(document, pixels, names)
            if verify is not None:
                verify(doc)
    dest.mkdir(parents=True, exist_ok=True)

    # Not asked when the caller said not to, and a key left out is a key
    # `carry_over_review` fills in from the last build that did ask,
    # which is the same shape as being unable to ask.
    if counting is not None:
        console.step("counting the open comments")
        threads = counting.result()
        if threads is not None:
            document["openComments"] = threads
    # Before the checks, which warn about what it says,
    # and before the response is written, which is what the next build reads.
    carry_over_review(document, dest / DOC_JSON)
    read_review(doc, document)
    # Before the checks too, which read the summary that names the meeting.
    # Looked up only when it is not recorded, as the embeds are.
    read_recording(doc, dest)
    if not options.offline and not options.committed:
        look_up_recording(doc)
    write_recording(doc, dest)
    name_meeting(doc)
    check(doc)
    check_kind(doc)
    style(doc)

    # Sorted, as `images.json` is: this file is committed and compared against
    # a fresh build, so any two runs that agree about the document have to
    # write the same bytes, which insertion order does not promise.
    (dest / DOC_JSON).write_text(
        json.dumps(without_content_uris(document), indent=2, sort_keys=True)
    )

    written_images: dict[str, Path] = {}
    moving: dict[str, list[Path]] = {}
    if doc.images:
        if options.images:
            console.step("reusing the images" if options.offline else "writing the images")
            if options.offline:
                doc.image_sources.update(
                    (object_id, was.source_sha256)
                    for object_id, was in recorded_pictures(dest).items()
                    if was.source_sha256
                )
                doc.image_findings.update(recorded_findings(dest))
                restore_pictures(doc, dest)
            written_images = download(
                doc,
                dest / IMAGE_DIR,
                offline=options.offline,
                fetched=fetched,
                kept=None if images_from is None else kept_vectors(doc, dest),
            )
            write_image_index(
                dest,
                written_images,
                doc.unpublished,
                doc.image_sources,
                drive_files(doc, names),
                doc.image_findings,
            )
            if images_from is not None:
                warn_of_changed(doc, digests, recorded_digests(dest))
            keep_pictures(doc, dest)
            # Not recorded in `images.json`: that file is committed, and a
            # JPEG encoder is not byte-stable between versions, so a Pillow
            # release would break the committed-site check months later
            # over pictures nothing publishes.
            console.step("encoding the images for print")
            write_print_copies(written_images, dest / PRINT_DIR)
            console.step("encoding the images for the page")
            moving = write_motion_copies(written_images, dest / IMAGE_DIR)
            write_web_copies(written_images, dest / IMAGE_DIR, moving)
        else:
            doc.image_findings.update(recorded_findings(dest))
            warn_of_recorded_sources(
                doc, [image for image in doc.images if image.plot is None and image.vector is None]
            )
            # A chart is drawn from the document itself, so it needs no index to be named.
            draw_charts(doc, dest / IMAGE_DIR, offline=options.offline)
            if any(image.plot is None for image in doc.images):
                require_image_index(dest, doc)
    read_image_index(dest, doc)
    check_described(doc)
    check_charts(doc)

    # Every build, embeds or none, so a publication that loses its last one loses
    # its record too. Only what is missing is asked about, so the cost after
    # the first build is nothing; offline, the record is all there is.
    # A build from what is committed looks up none, since a lookup that found
    # something new would change `embeds.json` and so what was reviewed; it
    # still downloads the videos the record names, which are not committed.
    # Before the embeds, which each comment's part of the meeting's video is one of.
    place_comments(doc)
    read_embed_index(dest, doc)
    if not options.offline:
        if not options.committed:
            console.step("looking up embeds")
            look_up(doc)
        if options.images:
            download_embeds(doc, dest, hosted=f"{options.unpublished_url}/{path}")
    if options.images:
        name_saved_comment_previews(doc, dest)
    # After the embeds, whose pictures it is made of.
    speakers = write_speakers(doc, dest)
    if speakers is not None and options.images:
        # Again with it too, since each removes the copies of what it is not given.
        written_images[SPEAKERS] = speakers
        write_print_copies(written_images, dest / PRINT_DIR)
        write_web_copies(written_images, dest / IMAGE_DIR, moving)
    write_frames(doc, dest)
    write_captions(doc, dest)
    write_embed_index(dest, doc)
    check_embeds(doc)

    # After the document is parsed, because what it cites is what it cites,
    # and before the emitters, which write the Sources section off it.
    read_archive_index(dest, doc)
    # Not asked in a build from what is committed: a capture finished since the commit
    # would change the Sources section, which would then not be what was reviewed.
    if options.archive and not options.offline and not options.committed:
        # Before the lookups as well as after, because counting is what finds a
        # recorded capture that is not the PDF, and dropping it is what has
        # this build's lookups find one that is.
        tried = set(uncounted(doc))
        counted_pages(doc)
        console.step("checking the archive")
        archive_sources(doc)
        counted_pages(doc, only=set(uncounted(doc)) - tried)
    write_archive_index(dest, doc)
    # After the record is read, because the page counts it checks against are in it.
    check_pages(doc)
    check_pending(doc)
    check_unreadable(doc)

    doc.staff = options.staff

    # Written here rather than once per site, so that building a single
    # publication produces a page with everything it links.
    # Before the pages and the PDF are written, so a font that cannot be got
    # fails the publication rather than leaving either set in another font.
    fonts_dir = fonts(options.offline)
    write_board_meeting_card(doc, dest / IMAGE_DIR, fonts_dir, draw=options.images)
    write_assets(outdir, doc, fonts_dir)
    write_posters(doc, dest / PRINT_DIR)
    console.step("writing the outputs")
    skipped_images = not options.images and bool(doc.images)
    write_outputs(
        doc,
        dest,
        path,
        options,
        options.unpublished_url,
        kind,
        skipped_images,
        fonts_dir,
        banner=banner(doc) if banner is not None else None,
    )
    for stale in dest.glob(f"{kind}.{UNWARNED}.*"):
        # From a build that published it, which this one may not.
        stale.unlink()
    if publishes:
        console.step("writing the outputs to publish")
        write_outputs(
            replace(doc, warnings=[]),
            dest,
            path,
            options,
            options.published_url,
            f"{kind}.{UNWARNED}",
            skipped_images,
            fonts_dir,
            f"{LIVE_SITE}{doc.slug}" if doc.slug else "",
        )

    return doc, path
