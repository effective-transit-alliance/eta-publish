"""The GIF and the MP4 of each animated SVG, drawn by Chromium and encoded by `ffmpeg`.

An animated SVG moves on the page and in its lightbox, but not everywhere a reader may want it:
a slide, a message, or a post takes a GIF or a video, never an SVG.
So its lightbox offers those beside the SVG, in place of the still PNG another SVG has.

The browser does the animating, SMIL and CSS alike, as it does for a reader:
every animation is paused, and each frame is drawn at its own time and captured.
`ffmpeg` encodes the frames.
"""

import hashlib
import json
import math
import tempfile
from importlib.metadata import version as distribution_version
from pathlib import Path
from typing import TypedDict, cast
lazy import subprocess

lazy from playwright.sync_api import Page, Route, sync_playwright

from .build_cache import CacheKind, cache_file, cached_path, code_hash, link_cached
from .images import is_animated, svg_size
from .naming import motion_href

FRAME_RATE = 30
"""Frames a second the MP4 is drawn at, which the GIF takes every other one of."""

MP4_WIDTH = 1080
"""How many pixels wide the MP4 is: the shorter side of full HD."""

GIF_FRAME_RATE = 15
"""Frames a second the GIF is drawn at: half the MP4's, since its every frame is a whole picture,
compressed on its own."""

GIF_WIDTH = 936
"""How many pixels wide the GIF is: less than the MP4, for the same reason as its frame rate."""

GIF_COLORS = 64
"""How many colors the GIF's one palette holds, over the whole loop.

A figure is a few flat colors and the edges between them,
so 64 keeps the edges smooth, and undithered, every frame keeps its flat colors flat:
dithering speckles them, differently in each frame, which a GIF compresses badly.
"""

MP4_QUALITY = 23
"""`libx264`'s constant rate factor: its default."""

LONGEST_LOOP = 60.0
"""The longest loop, in seconds, drawn whole.

The loop is the least common multiple of every animation's period,
so two that almost line up can make one of hours;
past this, the frames stop here and the GIF jumps back to the start.
"""


class Motion(TypedDict):
    """The GIF and the MP4 of one animated SVG, under `IMAGE_DIR`."""

    gif: Path
    mp4: Path


CHROMIUM_ARGS = ("--disable-partial-raster",)
"""Draw again the whole of each tile that changes, not only the part an animation marked.

Without it, a few pixels at the edges of what moved differ with the frame drawn before,
so the same time drawn after a different frame comes out different.
"""

MOTION_KIND: CacheKind = "images/motion"
"""The folder in `build_cache_dir` the GIFs and MP4s are kept in."""


def write_motion_copies(written: dict[str, Path], images: Path) -> dict[str, list[Path]]:
    """Write the GIF and the MP4 of each animated SVG in `written`, returning them by object id.

    Named by `motion_href`, in `WEB_DIR`.
    A pair some build already made from the same bytes, in the same way,
    is linked from `build_cache_dir` rather than drawn again,
    under the key `_motion_key` gives it,
    and Chromium is started only for the rest.
    """
    made: dict[str, list[Path]] = {}
    stale: list[tuple[Path, Motion, Motion]] = []
    code = _motion_code()
    ffmpeg = ""
    for object_id, path in written.items():
        if path.suffix != ".svg":
            continue
        data = path.read_bytes()
        if not is_animated(data):
            continue
        ffmpeg = ffmpeg or _ffmpeg_version()
        key = _motion_key(hashlib.sha256(data).hexdigest(), ffmpeg, code)
        out: Motion = {
            "gif": images / motion_href(path.name, "gif"),
            "mp4": images / motion_href(path.name, "mp4"),
        }
        kept: Motion = {
            "gif": cached_path(MOTION_KIND, key, ".gif"),
            "mp4": cached_path(MOTION_KIND, key, ".mp4"),
        }
        made[object_id] = [out["gif"], out["mp4"]]
        if not (link_cached(kept["gif"], out["gif"]) and link_cached(kept["mp4"], out["mp4"])):
            stale.append((path, kept, out))
    if stale:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                channel="chromium-headless-shell", args=list(CHROMIUM_ARGS)
            )
            for path, kept, out in stale:
                # Light, as the SVG draws itself everywhere but a page in dark mode:
                # a GIF or an MP4 goes where no reader's color scheme reaches it.
                _draw(browser.new_page(color_scheme="light"), path, kept)
                link_cached(kept["gif"], out["gif"])
                link_cached(kept["mp4"], out["mp4"])
    return made


ADDRESS = "https://figure.invalid/figure.svg"
"""Where the page is served the SVG from: a name of its own, since nothing else may load.

As its own document rather than in a page, so it is read as the XML it is,
as a reader's browser reads it when the lightbox opens it.
"""

PAUSE = """() => {
    // Every `svg`, not only the root: Chromium keeps a clock for each,
    // and a nested one, as the logo and the dark mode wrap the drawing in, runs on its own.
    for (const svg of document.querySelectorAll("svg")) svg.pauseAnimations();
    const css = document.getAnimations();
    for (const animation of css) animation.pause();
    const periods = [];
    let end = 0;
    const smil = "animate, animateTransform, animateMotion, animateColor, set, discard";
    for (const element of document.querySelectorAll(smil)) {
        let begin;
        try {
            begin = element.getStartTime();
        } catch {
            continue;
        }
        let duration;
        try {
            duration = element.getSimpleDuration();
        } catch {
            end = Math.max(end, begin);
            continue;
        }
        const count = element.getAttribute("repeatCount");
        if (count === "indefinite" || element.getAttribute("repeatDur") === "indefinite") {
            periods.push(duration);
            end = Math.max(end, begin);
        } else {
            end = Math.max(end, begin + duration * (Number(count) || 1));
        }
    }
    for (const animation of css) {
        const timing = animation.effect.getComputedTiming();
        if (timing.iterations === Infinity) {
            const turns = timing.direction.startsWith("alternate") ? 2 : 1;
            periods.push((timing.duration * turns) / 1000);
            end = Math.max(end, timing.delay / 1000);
        } else {
            end = Math.max(end, timing.endTime / 1000);
        }
    }
    return { periods, end };
}"""
"""Pause every animation, and say how long each repeats over, and when the last one that ends does.

In seconds, as SMIL counts them; a CSS animation's, in milliseconds, are divided down.
"""

SEEK = """(time) => {
    for (const svg of document.querySelectorAll("svg")) svg.setCurrentTime(time);
    for (const animation of document.getAnimations()) animation.currentTime = time * 1000;
}"""
"""Put every animation at `time` seconds, SMIL and CSS together, in every `svg`."""


class Timing(TypedDict):
    """What `PAUSE` says of an SVG's animations, in seconds."""

    periods: list[float]
    end: float


def loop_length(timing: Timing) -> float:
    """How many seconds the SVG takes to come back to where it started: one loop of the GIF.

    Every repeating animation's period divides it, so the loop joins up,
    and it lasts until the last that ends has ended.
    In milliseconds while it is worked out, so periods like 0.75 s divide exactly.
    """
    periods = [max(1, round(period * 1000)) for period in timing["periods"]]
    end = math.ceil(timing["end"] * 1000)
    if not periods:
        length = end
    else:
        period = math.lcm(*periods)
        length = period * max(1, math.ceil(end / period))
    return min(length / 1000, LONGEST_LOOP)


def _draw(page: Page, path: Path, kept: Motion) -> None:
    """Draw `path`'s frames in `page`, and encode them as the GIF and the MP4 at `kept`."""
    data = path.read_bytes()
    _, width, height = svg_size(data, "draw it as a GIF and an MP4")
    # Even, as `libx264`'s halved chroma needs both sides to be.
    tall = 2 * round(MP4_WIDTH * height / width / 2)

    def serve(route: Route) -> None:
        if route.request.url == ADDRESS:
            route.fulfill(body=data, content_type="image/svg+xml")
        else:
            route.abort()

    page.route("**/*", serve)
    page.set_viewport_size({"width": MP4_WIDTH, "height": tall})
    page.goto(ADDRESS)
    # Drawn at the size of the frame, by the SVG's own `viewBox`,
    # or by one of its own size where it has none.
    page.evaluate(
        """([width, height, box]) => {
            const svg = document.documentElement;
            if (!svg.hasAttribute("viewBox")) svg.setAttribute("viewBox", box);
            svg.setAttribute("width", width);
            svg.setAttribute("height", height);
        }""",
        [MP4_WIDTH, tall, f"0 0 {width} {height}"],
    )
    timing = cast(Timing, page.evaluate(PAUSE))
    # Drawn once and thrown away: the first frame drawn after the animations are paused
    # differs, in a few edge pixels, with how long they ran before.
    page.screenshot()
    frames = max(1, round(loop_length(timing) * FRAME_RATE))
    # Beside the pictures rather than in the system's temporary directory,
    # which is often memory: a 20-second loop is 600 frames.
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".frames-") as folder:
        drawn = Path(folder)
        for frame in range(frames):
            page.evaluate(SEEK, frame / FRAME_RATE)
            page.screenshot(path=drawn / f"{frame:06}.png")
        page.close()
        _encode(drawn, kept)


def _encode(drawn: Path, kept: Motion) -> None:
    """Encode the frames in `drawn` as the MP4 and the GIF at `kept`."""
    frames = ["-framerate", str(FRAME_RATE), "-i", str(drawn / "%06d.png")]
    quiet = ["ffmpeg", "-y", "-loglevel", "error"]
    mp4 = drawn / "motion.mp4"
    subprocess.run(
        [
            *quiet,
            *frames,
            "-c:v",
            "libx264",
            "-crf",
            str(MP4_QUALITY),
            "-tune",
            "animation",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(mp4),
        ],
        check=True,
    )
    # The palette from every frame first, then the frames in it:
    # one pass would hold every frame in memory until the palette was done.
    small = f"fps={GIF_FRAME_RATE},scale={GIF_WIDTH}:-1:flags=lanczos"
    palette = drawn / "palette.png"
    subprocess.run(
        [
            *quiet,
            *frames,
            "-vf",
            f"{small},palettegen=max_colors={GIF_COLORS}:stats_mode=full",
            str(palette),
        ],
        check=True,
    )
    gif = drawn / "motion.gif"
    subprocess.run(
        [
            *quiet,
            *frames,
            "-i",
            str(palette),
            "-lavfi",
            f"{small}[frames];[frames][1:v]paletteuse=dither=none",
            "-loop",
            "0",
            str(gif),
        ],
        check=True,
    )
    cache_file(kept["mp4"], mp4)
    cache_file(kept["gif"], gif)


def _ffmpeg_version() -> str:
    """The first line of `ffmpeg -version`, which names the release and how it was built."""
    result = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, check=True)
    return result.stdout.partition("\n")[0]


def _motion_code() -> str:
    """A hash of the code that decides the GIF's and the MP4's bytes."""
    return code_hash(_draw, _encode, loop_length, svg_size) + json.dumps([PAUSE, SEEK])


def _motion_key(digest: str, ffmpeg: str, code: str) -> str:
    """What the GIF and the MP4 of an SVG whose bytes hash to `digest` depend on.

    Its bytes; Playwright, whose version pins the Chromium that draws it;
    `ffmpeg`, the first line of the `ffmpeg -version` that encodes it;
    what they are drawn and encoded at; and `code`.
    """
    settings = (
        FRAME_RATE,
        MP4_WIDTH,
        MP4_QUALITY,
        GIF_FRAME_RATE,
        GIF_WIDTH,
        GIF_COLORS,
        LONGEST_LOOP,
        CHROMIUM_ARGS,
    )
    parts = (digest, distribution_version("playwright"), ffmpeg, settings, code)
    return json.dumps(parts)
