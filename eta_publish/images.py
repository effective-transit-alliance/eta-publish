"""Download the doc's inline images so they can be hosted somewhere stable.

The Docs API hands back short-lived `contentUri` values,
so they can never be the published `src`.
Each is fetched once at build time
and written under the deterministic filename the parser assigned.

Crops are applied here, to the file.
A Docs crop is fractions of the original and the API serves the uncropped image,
so every output would otherwise show the untrimmed picture.
Here rather than in the HTML is what makes it reach all three:
Markdown cannot express a crop, and a CSS one would never reach the PDF.

The PDF needs these same files,
so one download serves both the web and the print output.
"""

import hashlib
import io
import json
import os
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from glob import escape
from importlib.metadata import version as distribution_version
from pathlib import Path
lazy import shutil
lazy from xml.etree import ElementTree
lazy from xml.parsers import expat

import requests
lazy from PIL import Image as Pillow
lazy from PIL import ImageChops, ImageStat
lazy from PIL.features import version as library_version

from .build_cache import CacheKind, cache_bytes, cache_file, cached_path, code_hash, link_cached
from .charts import chart_svg
from .check_names import Check
from .naming import (
    PNG_SIDE,
    WEB_DIR,
    WEB_FORMATS,
    has_png,
    has_web_copies,
    png_href,
    print_href,
    replace_bytes,
    web_href,
    web_widths,
)
from .nodes import Crop, Document, Image, Shown
lazy from .branding import credited_to_eta, draw_svg, drawn_chart_is_eta, with_logo
lazy from .build import IMAGES_JSON
lazy from .dark import with_dark_mode
lazy from .fetch import FetchFailed, download_drive_file

EXTENSIONS = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
}


type Fetched = tuple[str, bytes, str, bool]
"""What `_fetch_image` got for a picture: its content type, its bytes,
why its live source could not be had, if it could not,
and whether the document's copy is out of date with it."""


MAX_AT_ONCE = 8
"""How many images to fetch at once.

The transfer is the whole cost: 16 MB over 29 requests,
none of which is waiting on any other.
Bounded rather than unbounded because `build_site` is already
running publications concurrently, and the two multiply.
"""

MAX_ENCODING_AT_ONCE = os.process_cpu_count() or 1
"""How many images to re-encode for print at once.

The opposite of fetching: the cost is a core's worth of decoding and encoding
each, so a thread past the cores this process may use only waits for one.
"""


def _renamed(image: Image, outdir: Path) -> Path | None:
    """The file the last build wrote for `image`, saved under the name it has now.

    For a build reusing a saved response, which has no URI to download from,
    of an image a code change renamed: the file is there under its old name,
    and `images.json` says which object it is.
    The picture is the same one, since a saved response is only reused
    for a document nobody has edited since it was saved.
    """
    try:
        recorded = json.loads((outdir.parent / IMAGES_JSON).read_text())
    except OSError, ValueError:
        return None
    name = recorded.get(image.object_id, {}).get("file", "")
    old = outdir / name
    if not name or not old.is_file():
        return None
    new = outdir / f"{image.filename}{old.suffix}"
    shutil.copyfile(old, new)
    return new


def draw_charts(doc: Document, outdir: Path, *, offline: bool = False) -> dict[str, Path]:
    """Draw every chart in `doc`, returning object id to written path.

    Drawn from the table, offline or not, with images or without,
    since there is nothing to fetch and the `.svg` extension is known without fetching.
    A build that skips the download still needs each chart's file name.
    """
    outdir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for image in doc.images:
        if image.plot is None:
            continue
        dest = outdir / f"{image.filename}.svg"
        is_eta = drawn_chart_is_eta(doc, image)
        drawn = chart_svg(image.plot, logo=is_eta, offline=offline)
        data = drawn
        if is_eta:
            try:
                data = with_logo(drawn, drawn, Crop(), svg_description(drawn))
            except FetchFailed as e:
                doc.warn(
                    Check.CHART_LOGO_FAILED,
                    f"could not put the ETA logo on the chart {{}} ({e}); "
                    "it is published without it",
                    Shown(image.alt or image.filename),
                )
        data = with_dark_mode(data, drawn)
        if not dest.exists() or dest.read_bytes() != data:
            replace_bytes(dest, data)
        written[image.object_id] = dest
        doc.image_files[image.object_id] = dest.name
    return written


def fetch_pictures(doc: Document, *, session: requests.Session | None = None) -> dict[str, Fetched]:
    """What `download` fetches for each raster with a URI, by object id, writing nothing.

    For a build that has to know a picture's pixels before naming it,
    which only the bytes say (see `download`): it names the pictures,
    then hands these to `download` rather than fetching them twice.
    Nothing is warned about here, since naming parses the document again:
    `download` warns of each picture in the document it writes.
    """
    wanted: list[tuple[Image, str]] = []
    for image in doc.images:
        uri = image.live_uri or image.source_uri
        if image.plot is None and image.vector is None and bool(uri):
            wanted.append((image, uri))
    return {
        image.object_id: (content_type, body, live_failure, stale)
        for image, content_type, body, live_failure, stale in _fetch_all(
            wanted, session or requests.Session()
        )
    }


def download(
    doc: Document,
    outdir: Path,
    *,
    session: requests.Session | None = None,
    offline: bool = False,
    fetched: Mapping[str, Fetched] | None = None,
) -> dict[str, Path]:
    """Fetch every image in `doc`, returning object id to written path.

    An image with a URI is always fetched, never taken from disk.
    Nothing available says whether the file already there is still the picture
    the document holds: the Docs object id survives a replacement unchanged,
    the `ETag` is the constant `"v0"` for every image, there is no
    `Last-Modified`, and a blob inside a document is not a Drive file and so
    has no checksum to ask for. The bytes are the only authority there is,
    and having them means fetching them.

    A file on disk is used only where there is no URI to check it against,
    which is a build from a saved response: those expire and are not saved.

    The fetches run together and the writes do not.
    A warning is part of the published page, so the order they are raised in
    has to be the order the document is in, whatever order the network answers.

    `fetched` is what `fetch_pictures` already got, by object id, which is not fetched again.

    Placements of one picture have one filename (see `image_filenames`),
    and the file is written once, from the first of them in the document.
    """
    outdir.mkdir(parents=True, exist_ok=True)
    http = session or requests.Session()
    written: dict[str, Path] = {}

    # A saved response carries no URIs, because they expire and are not
    # committed. That is the ordinary shape of a rebuild rather than a defect
    # in any one image, so it is said once below instead of 29 times.
    no_uris = bool(doc.images) and not any(image.source_uri for image in doc.images)
    # Said afterwards rather than here, because a URI is only missed by an
    # image that needed one: a rebuild whose images are already on disk
    # downloads nothing and wants nothing.
    missing: list[str] = []

    # Why every image with a URI is fetched again, every time, and never
    # taken from the copy already on disk.
    #
    # There is no way to ask whether the picture changed. Not one of the
    # things that usually answers this answers it here, and each fails in a
    # way that looks like it works:
    #
    # The Docs object id does not change. `kix.2b6311sni148` was replaced
    # with an entirely different picture, 219589 bytes becoming 382683, and
    # came back under the same id, with no id added or removed anywhere in
    # the document. The id names a slot in the document, not what is in it.
    #
    # The `ETag` is the literal string `"v0"` for every image in the
    # document, so a conditional request is worse than none: asking for one
    # image with a different image's `ETag` returns `304 Not Modified` and an
    # empty body. `If-None-Match` here would publication "unchanged" for a picture
    # that had been replaced.
    #
    # There is no `Last-Modified`, no `Content-MD5`, no `Digest`, and no
    # `x-goog-hash`. The only content-derived header is `Content-Length`,
    # which a `HEAD` will give without the body, and which a same-sized
    # replacement slips straight past.
    #
    # `Cache-Control: private, max-age=86400` is not permission to keep the
    # file for a day. It describes how long a cache may reuse a response it
    # already holds, which is a different question from whether the picture
    # is still the picture, and a different question again from how long the
    # URL keeps working: Google documents `contentUri` as having a default
    # lifetime of 30 minutes.
    #
    # Drive has all of this, and cannot help. `files.get` gives
    # `md5Checksum`, `sha1Checksum`, `sha256Checksum` and `modifiedTime` for
    # a file in Drive. An image pasted into a document is not a file in
    # Drive: it is a blob inside the document, with no id to ask about. The
    # document itself is a native Google file and has no checksums either.
    # `_fetch_vector` is the exception that proves it, because a linked chart
    # really is a Drive file.
    #
    # What Google offers instead is a content-addressed URL: the `AD_4nX...`
    # in a `contentUri` is stable across fetches of an unchanged image, which
    # is why the `ETag` can afford to be a constant. Whether it changes when
    # the bytes change is untested, and until it is tested it is not something
    # to skip a download on.
    #
    # So the bytes are the only authority, and having them means fetching
    # them. A file on disk is used only where there is no URI to check it
    # against, which is a build from a saved response, because a `contentUri`
    # is never saved.
    written.update(draw_charts(doc, outdir, offline=offline))
    wanted: list[tuple[Image, str]] = []
    written_as: dict[str, Path] = {}
    for image in doc.images:
        if image.plot is not None:
            continue
        if image.vector is not None and _fetch_vector(
            image, outdir, doc, written, http, online=not offline
        ):
            continue
        if image.live_uri and not offline:
            # From where the file is kept, with the document's copy to fall back on.
            wanted.append((image, image.live_uri))
            continue
        if bool(image.source_uri):
            # Carried along rather than read again where it is used:
            # only here is it known not to be `None`.
            wanted.append((image, image.source_uri))
            continue
        existing = next(iter(outdir.glob(f"{escape(image.filename)}.*")), None)
        if existing is None:
            existing = _renamed(image, outdir)
        if existing is None:
            missing.append(image.object_id)
            continue
        written[image.object_id] = existing
        doc.image_files[image.object_id] = existing.name

    for image, content_type, body, live_failure, stale in _fetch_all(wanted, http, fetched):
        _said_of_source(image, live_failure, stale, doc)
        extension = EXTENSIONS.get(content_type)
        if extension is None:
            # Refused rather than saved under a bare stem.
            # Nothing serves a file with no extension the way an image is served,
            # and `typst` will not open one at all,
            # so the alternative is a page that looks built and has holes in it.
            raise ValueError(
                f"image {image.object_id} came back as {content_type or 'nothing'}, "
                f"which is not an image type this knows how to name; "
                f"expected one of {', '.join(sorted(EXTENSIONS))}"
            )
        data = crop_to(image, body, doc)
        dest = written_as.get(image.filename)
        if dest is None:
            dest = outdir / f"{image.filename}{extension}"
            replace_bytes(dest, data)
            written_as[image.filename] = dest
        written[image.object_id] = dest
        doc.image_files[image.object_id] = dest.name

    if missing:
        if no_uris:
            doc.warn(
                Check.IMAGE_URIS_MISSING,
                "this response carries no image URIs, because they expire and are "
                "not saved; re-fetch the document to download its images",
            )
        else:
            for object_id in missing:
                doc.warn(
                    Check.IMAGE_WITHOUT_URI,
                    "image {} has no source URI; not downloaded",
                    Shown(object_id),
                )

    return written


def check_pictures(doc: Document, *, session: requests.Session | None = None) -> None:
    """Warn what `download` warns of the pictures themselves, writing nothing.

    That a live source differs from the document's copy, and that a crop leaves nothing,
    which only the bytes can tell: see `download` for why nothing else says
    whether a picture is still the one a file on disk was made from.
    So only the rasters either is about are fetched, one with a live source or a crop,
    and nothing else is.
    """
    wanted: list[tuple[Image, str]] = []
    for image in doc.images:
        uri = image.live_uri or image.source_uri
        if image.vector is None and (image.live_uri or image.crop.trims) and bool(uri):
            wanted.append((image, uri))
    for image, _, body, live_failure, stale in _fetch_all(wanted, session or requests.Session()):
        _said_of_source(image, live_failure, stale, doc)
        crop_to(image, body, doc)


def _said_of_source(image: Image, live_failure: str, stale: bool, doc: Document) -> None:
    """What `_fetch_image` found about an image's live source, as warnings."""
    if stale:
        doc.warn(
            Check.IMAGE_DIFFERS_FROM_SOURCE,
            "image {} differs from its source {}, which is what publishes; "
            "paste the current file into the document so its editors see it too",
            Shown(image.filename),
            Shown(image.live_uri),
            marks=[image.location],
            about=image.filename,
        )
    if live_failure:
        doc.warn(
            Check.IMAGE_SOURCE_DOWNLOAD_FAILED,
            f"could not download image {{}} from its source ({live_failure}); "
            "the copy in the document is published instead",
            Shown(image.live_uri),
        )


def _fetch_all(
    wanted: list[tuple[Image, str]],
    http: requests.Session,
    fetched: Mapping[str, Fetched] | None = None,
) -> Iterator[tuple[Image, str, bytes, str, bool]]:
    """Each image with what came back for it, in the order `wanted` is in,
    why its live source could not be had, if it could not,
    and whether the document's copy is out of date with it.
    An image `fetched` has, by object id, is not fetched again.

    The requests overlap; what is yielded does not.
    A failure is raised as the document reaches it rather than as it happens,
    so which image is blamed does not depend on which answered first.
    """
    if not wanted:
        return
    had = dict[str, Fetched]() if fetched is None else fetched
    asked = [(image, uri) for image, uri in wanted if image.object_id not in had]
    with ThreadPoolExecutor(max_workers=max(1, min(len(asked), MAX_AT_ONCE))) as pool:
        started = {
            image.object_id: pool.submit(_fetch_image, image, uri, http) for image, uri in asked
        }
        for image, _ in wanted:
            fetching = started.get(image.object_id)
            content_type, body, live_failure, stale = (
                had[image.object_id] if fetching is None else fetching.result()
            )
            yield image, content_type, body, live_failure, stale


def _fetch_image(image: Image, uri: str, http: requests.Session) -> tuple[str, bytes, str, bool]:
    """`_fetch_one`, falling back from a live source to the document's copy.

    Unlike an SVG, a raster has a real fallback: the document's copy is the same
    picture, only possibly older, which is better than a figure with no picture.

    Last, whether the live source differs from the document's copy of the same type,
    which is the document showing its editors an outdated picture.
    Compared by pixels, within a type: a copy of another type was converted on the way in,
    so its bytes could never match.
    """
    if uri != image.live_uri:
        return (*_fetch_one(uri, http), "", False)
    try:
        content_type, body = _fetch_one(uri, http)
        # `raw.githubusercontent.com` serves most files as `text/plain`,
        # so the type is read off the name when the server does not give an image one.
        if content_type not in EXTENSIONS:
            content_type = _type_by_name(uri)
        if content_type not in EXTENSIONS:
            raise ValueError("it is not an image type this knows how to name")
    except (OSError, ValueError, requests.RequestException) as e:
        if not bool(image.source_uri):
            raise
        return (*_fetch_one(image.source_uri, http), str(e), False)
    if not bool(image.source_uri):
        return content_type, body, "", False
    try:
        pasted_type, pasted = _fetch_one(image.source_uri, http)
    except requests.RequestException:
        # Only a check; the picture to publish is already in hand.
        return content_type, body, "", False
    return content_type, body, "", pasted_type == content_type and not _same_pixels(pasted, body)


SAME_PICTURE = 8
"""The mean difference per channel, out of 255, under which two copies are one picture.

Measured on IBX's track maps: a 4764 px original against the 2048 px copy Docs
shrank it to differs by about 3 once scaled to match, from resampling alone,
and a different page of the same study by about 25."""

ASPECT_SLACK = 0.01
"""How far apart two aspect ratios may be and still be one picture scaled,
since a shrunk side is rounded to whole pixels."""


def _same_pixels(pasted: bytes, live: bytes) -> bool:
    """Whether the document's copy is the live file's picture, decoded.

    Not the bytes: Docs may re-encode a file pasted into it,
    which changes every byte and not one pixel,
    and shrinks one wider than 2048 px, which changes every pixel slightly.
    So the larger is scaled to the smaller, and they are compared on average.
    A file that will not decode is not said to differ, since this is only a check.
    """
    if pasted == live:
        return True
    try:
        with Pillow.open(io.BytesIO(pasted)) as first, Pillow.open(io.BytesIO(live)) as second:
            if first.width * first.height <= second.width * second.height:
                small, large = first, second
            else:
                small, large = second, first
            if abs(small.width / small.height - large.width / large.height) > ASPECT_SLACK * (
                large.width / large.height
            ):
                return False
            a = small.convert("RGBA")
            b = large.convert("RGBA").resize(small.size, Pillow.Resampling.LANCZOS)
            difference = ImageStat.Stat(ImageChops.difference(a, b)).mean
            return max(difference) < SAME_PICTURE
    except OSError:
        return True


def _type_by_name(uri: str) -> str:
    suffix = Path(uri.split("?", 1)[0]).suffix.lower()
    return next(
        (t for t, ext in EXTENSIONS.items() if ext == suffix or (ext, suffix) == (".jpg", ".jpeg")),
        "",
    )


def _fetch_one(uri: str, http: requests.Session) -> tuple[str, bytes]:
    """One image's content type and bytes, as the server gave them.

    The content type is read here rather than guessed from the source line:
    a Docs `inlineObject` says nothing about what kind of file it is.
    """
    response = http.get(uri, timeout=60)
    response.raise_for_status()
    content = response.content
    # `None` only for a response whose body was streamed away, which this one is not.
    if not isinstance(content, bytes):
        raise ValueError(f"{uri} gave no body")
    return response.headers.get("content-type", "").split(";")[0].strip(), content


ORIGINALS = ".vectors"
"""Where each SVG is kept as it was downloaded, under the images.

The published file is made from it on every build, crop and all,
so a crop that could not be applied says so on every build, not only the first.
"""


def original_name(image: Image) -> str:
    """Where under the images `image`'s SVG is kept as downloaded, if it has one."""
    vector = image.vector
    if vector is None:
        return ""
    key = vector.file_id or hashlib.sha256(vector.uri.encode()).hexdigest()[:16]
    return f"{ORIGINALS}/{key}.svg"


def _fetch_vector(
    image: Image,
    outdir: Path,
    doc: Document,
    written: dict[str, Path],
    http: requests.Session,
    online: bool,
) -> bool:
    """Write the vector original, returning whether the image has one.

    The raster is never the fallback: it is in the doc only because Docs cannot
    place an SVG. An SVG that cannot be had is said, and the figure is published
    without a picture; one that cannot be cropped is said, and published whole.
    """
    vector = image.vector
    if vector is None:
        return False

    original = outdir / original_name(image)
    dest = outdir / vector.filename
    if not original.exists() and not image.crop.trims and dest.exists():
        # Written before the originals were kept apart, and uncropped,
        # so it is the original: an offline build has no other copy to work from.
        original.parent.mkdir(parents=True, exist_ok=True)
        replace_bytes(original, dest.read_bytes())
    # Downloaded again on every build that can, like the rasters, and for the
    # same reason: nothing says whether the copy here is still the picture.
    # A Drive file keeps its id when it is replaced, and a link to a branch,
    # like a `raw.githubusercontent.com/.../refs/heads/main/...`, keeps its URL
    # when the branch moves, and neither is an edit to the document, so a
    # build that reuses its saved response still has to ask.
    # The copy is for an `--offline` build, which asks nothing,
    # not even for a vector it has no copy of.
    if not online and not original.exists():
        doc.warn(
            Check.VECTOR_COPY_MISSING,
            "no copy of the vector {} to build offline from; "
            "the figure is published without a picture",
            Shown(vector.title or vector.uri),
        )
        doc.unpublished[image.object_id] = "no copy to build offline from"
        return True
    if online:
        try:
            if vector.file_id:
                data = download_drive_file(vector.file_id)
            else:
                response = http.get(vector.uri, timeout=60)
                response.raise_for_status()
                data = response.content
            if not _is_svg(data):
                raise FetchFailed("it is not an SVG")
        except (FetchFailed, OSError, requests.RequestException) as e:
            doc.warn(
                Check.VECTOR_DOWNLOAD_FAILED,
                f"could not download the vector {{}} ({e}); "
                "the figure is published without a picture",
                Shown(vector.title or vector.uri),
            )
            doc.unpublished[image.object_id] = str(e)
            return True
        original.parent.mkdir(parents=True, exist_ok=True)
        replace_bytes(original, data)

    data = original.read_bytes()
    downloaded = data
    description = svg_description(data)
    cropped = Crop()
    if image.crop.trims:
        try:
            data = crop_svg(data, image.crop)
            cropped = image.crop
        except FetchFailed as e:
            doc.warn(
                Check.VECTOR_CROP_FAILED,
                f"could not crop the vector {{}} ({e}); it is published uncropped",
                Shown(vector.title or vector.uri),
            )
    if credited_to_eta(doc, image):
        try:
            data = with_logo(data, downloaded, cropped, description)
        except FetchFailed as e:
            doc.warn(
                Check.VECTOR_LOGO_FAILED,
                f"could not put the ETA logo on the vector {{}} ({e}); it is published without it",
                Shown(vector.title or vector.uri),
            )
    data = with_dark_mode(data, downloaded)
    if not dest.exists() or dest.read_bytes() != data:
        replace_bytes(dest, data)
    written[image.object_id] = dest
    doc.image_files[image.object_id] = dest.name
    return True


def _is_svg(data: bytes) -> bool:
    """Whether `data` is an SVG, read from the bytes rather than a server's word for it.

    A link to a page about a chart answers `200` too, with HTML.
    """
    head = data.lstrip()[:15].lower()
    return b"<svg" in data and not head.startswith((b"<!doctype html", b"<html"))


def svg_size(data: bytes, doing: str) -> tuple[int, float, float]:
    """Where `data`'s root `svg` starts, and the width and height it draws at.

    `doing` is what this is being read for, which is what a failure says it could not do.
    """
    root: dict[str, str] = {}
    start = -1
    parser = expat.ParserCreate()

    def first(name: str, attrs: dict[str, str]) -> None:
        nonlocal start
        if start < 0:
            start = parser.CurrentByteIndex
            root.update(attrs)

    parser.StartElementHandler = first
    try:
        parser.Parse(data, True)
    except expat.ExpatError as e:
        raise FetchFailed(f"it could not be read to {doing} ({e})") from e
    width = _pixels(root.get("width"))
    height = _pixels(root.get("height"))
    if width is None or height is None:
        box = root.get("viewBox", "").replace(",", " ").split()
        if len(box) != 4:
            # Sized by whatever holds it and drawn at no scale of its own,
            # it has no whole for the raster to have been a picture of.
            raise FetchFailed(f"it has neither a `viewBox` nor a fixed size to {doing} by")
        width, height = float(box[2]), float(box[3])
    return start, width, height


def crop_svg(data: bytes, crop: Crop) -> bytes:
    """`data` with the doc's crop of its raster applied, by wrapping it.

    The crop is fractions of the raster, which is the whole SVG drawn out,
    so the same fractions of the SVG's own size are the same part of the picture.
    The original is nested whole inside an `svg` whose `viewBox` is that part,
    rather than edited: nothing of the drawing is rewritten, so nothing can be lost.
    The `svg` between them gives the original its full size to draw at,
    which it needs where it sizes itself to whatever holds it.
    """
    start, width, height = svg_size(data, "crop")
    kept = (
        crop.left * width,
        crop.top * height,
        width * (1 - crop.left - crop.right),
        height * (1 - crop.top - crop.bottom),
    )
    view = " ".join(f"{n:g}" for n in kept)
    wrapper = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" '
        f'width="{kept[2]:g}" height="{kept[3]:g}">'
        f'<svg width="{width:g}" height="{height:g}">'
    )
    return data[:start] + wrapper.encode() + data[start:].rstrip() + b"</svg></svg>\n"


PIXELS_PER = {
    "px": 1.0,
    "in": 96.0,
    "cm": 96 / 2.54,
    "mm": 96 / 25.4,
    "q": 96 / 101.6,
    "pt": 96 / 72,
    "pc": 16.0,
    "em": 16.0,
    "rem": 16.0,
    "ex": 8.0,
}
"""CSS's fixed ratios to the pixel, with a font size of the default 16 px.

Only the ratio of the kept part to the whole matters to a crop,
so even the font-relative ones only have to agree with each other.
"""


def _pixels(length: str | None) -> float | None:
    """A length in pixels, or `None` for one relative to what holds it, like `100%`."""
    if length is None:
        return None
    text = length.strip().lower()
    unit = next((u for u in sorted(PIXELS_PER, key=len, reverse=True) if text.endswith(u)), "")
    try:
        return float(text.removesuffix(unit)) * PIXELS_PER.get(unit, 1.0)
    except ValueError:
        return None


def svg_description(data: bytes) -> str:
    """The description an SVG gives itself: its own `<title>`, then its `<desc>`.

    Only the root's, not those of the shapes inside it,
    which describe one bar of the chart rather than the chart.
    """
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return ""
    said = [
        " ".join((child.text or "").split())
        for child in root
        if child.tag.rpartition("}")[2] in ("title", "desc")
    ]
    said = [s for s in said if s]
    if len(said) < 2:
        return "".join(said)
    return " ".join(s if s[-1] in ".!?" else f"{s}." for s in said)


SVG_NAMESPACE = "{http://www.w3.org/2000/svg}"

ANIMATION_ELEMENTS = frozenset(
    ("animate", "animateTransform", "animateMotion", "animateColor", "set", "discard")
)
"""The SMIL elements, any one of which makes an SVG move."""


def is_animated(data: bytes) -> bool:
    """Whether the SVG `data` moves: by a SMIL element, or by a CSS `@keyframes` in its `<style>`.

    Read from what the file says rather than by watching it,
    so a still SVG never starts a browser.
    """
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return False
    for element in root.iter():
        name = element.tag.removeprefix(SVG_NAMESPACE)
        if name == element.tag:
            continue
        if name in ANIMATION_ELEMENTS:
            return True
        if name == "style" and "@keyframes" in (element.text or ""):
            return True
    return False


def crop_to(image: Image, data: bytes, doc: Document) -> bytes:
    """Trim `data` to the image's crop, returning it unchanged if there is none."""
    if not image.crop.trims:
        return data

    try:
        with Pillow.open(io.BytesIO(data)) as opened:
            box = image.crop.box(opened.width, opened.height)
            if box[2] <= box[0] or box[3] <= box[1]:
                doc.warn(
                    Check.IMAGE_CROPS_TO_NOTHING,
                    "image {} crops to nothing; left uncropped",
                    Shown(image.object_id),
                    marks=[image.location],
                    about=image.object_id,
                )
                return data
            trimmed = opened.crop(box)
            buffer = io.BytesIO()
            # Keep the format it arrived in, so the extension stays honest.
            trimmed.save(buffer, format=opened.format)
            return buffer.getvalue()
    except OSError as e:
        doc.warn(
            Check.IMAGE_CROP_FAILED,
            f"could not crop image {{}} ({e}); left uncropped",
            Shown(image.object_id),
        )
        return data


PRINT_QUALITY = 85
"""The JPEG quality the PDF's copies are written at."""


def write_print_copies(written: dict[str, Path], dest: Path) -> dict[str, Path]:
    """Write the PDF's copy of every image, returning object id to written path.

    Every raster is re-encoded, even the few that a JPEG barely shrinks.
    What each file is called has to follow from the name it arrived under and
    nothing else: `report.typ` is committed and compared against a fresh
    build, so a name that depended on how well a picture happened to compress
    would make the committed file depend on the encoder, and a build that
    skipped the images would write a different one again.

    The cost is line art, which picks up ringing along hard edges for little
    saving. It is paid in the PDF only: `images/` keeps what the document
    holds, and that is what each picture in the PDF links to.

    A copy some build already made from the same bytes, in the same way,
    is linked from `build_cache_dir` rather than made again,
    under the key `_print_key` gives it, and only the rest are encoded.
    Anything else in `dest` is removed, so a picture taken out of the document
    takes its copy with it: the posters, which share the folder,
    are written after this by every build.
    """
    dest.mkdir(parents=True, exist_ok=True)
    copies: dict[str, Path] = {}
    stale: list[tuple[Path, Path, Path]] = []
    code = _print_code()
    for object_id, path in written.items():
        out = dest / print_href(path.name)
        copies[object_id] = out
        key = _print_key(hashlib.sha256(path.read_bytes()).hexdigest(), code)
        kept = cached_path(PRINT_KIND, key, out.suffix)
        if not link_cached(kept, out):
            stale.append((path, kept, out))
    if stale:
        # Several at once, because Pillow lets go of the GIL while it decodes and
        # encodes, which is nearly all of the time a picture takes here.
        with ThreadPoolExecutor(max_workers=min(len(stale), MAX_ENCODING_AT_ONCE)) as pool:
            encoded = pool.map(_for_print, [path for path, _, _ in stale])
            for (path, kept, out), data in zip(stale, encoded, strict=True):
                if data is None:
                    cache_file(kept, path)
                else:
                    cache_bytes(kept, data)
                if not link_cached(kept, out):
                    replace_bytes(out, path.read_bytes() if data is None else data)
    wanted = {out.name for out in copies.values()}
    for leftover in dest.iterdir():
        if leftover.name not in wanted:
            leftover.unlink()
    return copies


PRINT_KIND: CacheKind = "images/print"
"""The folder in `build_cache_dir` the print copies are kept in."""


def write_web_copies(
    written: dict[str, Path], images: Path, moving: dict[str, list[Path]]
) -> list[Path]:
    """Write the AVIF and WebP copies a page shows of each raster, and the PNG of each still SVG,
    returning them, with the GIF and the MP4 of each animated SVG in `moving`,
    which `write_motion_copies` wrote and these are written beside.

    One per width in `web_widths` and format in `WEB_FORMATS`, named by
    `web_href`, and the PNG named by `png_href`.
    A copy some build already made from the same bytes, in the same way, at the same width,
    is linked from `build_cache_dir` rather than encoded again,
    under the key `_web_key` gives it and the width,
    and anything else in `WEB_DIR` is removed, so a picture
    taken out of the document takes its copies with it.
    """
    web = images / WEB_DIR
    web.mkdir(parents=True, exist_ok=True)
    codes = {extension: _web_code(extension) for extension in ("png", *WEB_FORMATS)}
    wanted: dict[str, tuple[Path, int, str, Path]] = {}

    def want(name: str, path: Path, width: int, extension: str, digest: str) -> None:
        key = json.dumps([_web_key(digest, extension, codes[extension]), width])
        wanted[name] = (path, width, extension, cached_path(WEB_KIND, key, f".{extension}"))

    kept = {path.name: path for paths in moving.values() for path in paths}
    for object_id, path in written.items():
        if object_id in moving:
            # Its GIF and MP4 stand in for the PNG, which would show it stopped.
            continue
        if has_png(path.name):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            want(png_href(path.name).removeprefix(f"{WEB_DIR}/"), path, PNG_SIDE, "png", digest)
            continue
        if not has_web_copies(path.name):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with Pillow.open(path) as opened:
            width = opened.width
        for w in web_widths(width):
            for extension in WEB_FORMATS:
                name = web_href(path.name, w, extension).removeprefix(f"{WEB_DIR}/")
                want(name, path, w, extension, digest)
    stale = [
        (name, source) for name, source in wanted.items() if not link_cached(source[3], web / name)
    ]
    if stale:
        # Several at once: Pillow lets go of the GIL while it encodes.
        with ThreadPoolExecutor(max_workers=min(len(stale), MAX_ENCODING_AT_ONCE)) as pool:
            encoded = pool.map(
                _for_web,
                [source[0] for _, source in stale],
                [source[1] for _, source in stale],
                [source[2] for _, source in stale],
            )
            for (name, source), data in zip(stale, encoded, strict=True):
                cache_bytes(source[3], data)
                if not link_cached(source[3], web / name):
                    replace_bytes(web / name, data)
    for leftover in web.iterdir():
        if leftover.name not in wanted and leftover.name not in kept:
            leftover.unlink()
    return [web / name for name in sorted({*wanted, *kept})]


WEB_KIND: CacheKind = "images/web"
"""The folder in `build_cache_dir` the page copies are kept in."""


WEB_QUALITY = {"avif": {"quality": 60, "speed": 8}, "webp": {"quality": 80, "method": 4}}
"""What each format is encoded at.

Chosen by eye against a 4764-pixel track map and the photos in SAS West: at
these, the copies at 1600 pixels are hard to tell from the original scaled to
the same size, where AVIF at 55 started to smear foliage. `speed` 8 rather
than AVIF's default 6 halves the time for a file a few percent larger.
"""


def _for_web(path: Path, width: int, extension: str) -> bytes:
    """`path` at `width` pixels wide in `extension`, keeping any transparency.

    An SVG is drawn as a PNG instead, `width` pixels along its longer side,
    on the transparent background it has.
    """
    if extension == "png":
        data = path.read_bytes()
        _, w, h = svg_size(data, "draw it as a PNG")
        out = io.BytesIO()
        draw_svg(data.decode(), zoom=width / max(w, h)).save(out, "PNG", optimize=True)
        return out.getvalue()
    with Pillow.open(path) as opened:
        opened.load()
        picture = opened
        if picture.mode not in ("RGB", "RGBA"):
            picture = picture.convert("RGBA" if "transparency" in picture.info else "RGB")
        if picture.width > width:
            height = round(picture.height * width / picture.width)
            picture = picture.resize((width, height), Pillow.Resampling.LANCZOS)
        out = io.BytesIO()
        picture.save(out, extension.upper(), **WEB_QUALITY[extension])
        return out.getvalue()


def _for_print(path: Path) -> bytes | None:
    """`path` re-encoded as a JPEG, at the size it arrived.

    No resolution cap. One was measured at 300 DPI across the column and
    dropped: it saved 1.9 MB of a budget with 20 MB to spare, and a PDF is
    read on a screen that zooms, where the detail it threw away is the
    detail someone is zooming in to see.

    `None` for a file that is already what the PDF wants, which the caller
    copies rather than rewrites: a vector, which has no raster to re-encode,
    and a JPEG, which would only be decoded and recompressed into a second
    generation of its own artifacts.

    Both are decided by what the file is rather than by how well it compresses,
    so the name in `PRINT_DIR` stays a function of the name it arrived under.
    """
    if path.suffix.lower() == ".svg":
        return None
    with Pillow.open(path) as opened:
        if opened.format == "JPEG":
            return None
        # Flattened rather than composited onto white: every alpha channel in
        # these documents compresses to under 3 KB, which is a channel that
        # says nothing, and JPEG has nowhere to put one anyway.
        buffer = io.BytesIO()
        opened.convert("RGB").save(
            buffer, "JPEG", quality=PRINT_QUALITY, optimize=True, progressive=True
        )
        return buffer.getvalue()


def _print_code() -> str:
    """A hash of the code that decides a print copy's bytes."""
    return code_hash(_for_print)


def _print_key(digest: str, code: str) -> str:
    """What the print copy of a picture whose bytes hash to `digest` depends on.

    Its bytes, Pillow and the JPEG library it encodes with, `PRINT_QUALITY`, and `code`.
    The JPEG library by both the version of libjpeg it implements and, if it is libjpeg-turbo,
    its own, which is the one that changes with each release.
    """
    jpeg = (library_version("jpg"), library_version("libjpeg_turbo"))
    parts = (digest, Pillow.__version__, jpeg, PRINT_QUALITY, code)
    return json.dumps(parts)


def _web_code(extension: str) -> str:
    """A hash of the code that decides the bytes of a page copy in `extension`.

    A PNG is drawn from an SVG, so its code is also what sizes the SVG and draws it.
    """
    if extension == "png":
        return code_hash(_for_web, svg_size, _pixels, draw_svg)
    return code_hash(_for_web)


def _web_key(digest: str, extension: str, code: str) -> str:
    """What the page copy in `extension` of a picture whose bytes hash to `digest` depends on.

    Its bytes, Pillow, `code`, and for a raster the library that encodes `extension`
    and its `WEB_QUALITY`;
    for an SVG's PNG, `resvg-py`, which draws it, the `zlib` Pillow compresses it with,
    and `PNG_SIDE` and `PIXELS_PER`, which say how large it is drawn.
    """
    if extension == "png":
        parts: tuple[object, ...] = (
            digest,
            Pillow.__version__,
            library_version("zlib"),
            distribution_version("resvg-py"),
            PNG_SIDE,
            PIXELS_PER,
            code,
        )
    else:
        parts = (
            digest,
            Pillow.__version__,
            library_version(extension),
            WEB_QUALITY[extension],
            code,
        )
    return json.dumps(parts)
