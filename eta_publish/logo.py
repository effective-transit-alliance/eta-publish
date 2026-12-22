"""The logo a chart credited to ETA carries: the logo as drawn, minified.

`assets/logo.src.svg` is the logo as Inkscape saved it, and is what gets edited.
`assets/logo.svg` is what `svgo` makes of it, as `logo.svgo.mjs` says,
and is what a chart carries: under a quarter of the size, and drawn the same.
It is committed like the site, so a diff shows what an edit to the logo did.

Every build writes it first, so an edited logo cannot go out as the old one.
`svgo` runs on `bun`, and starting it is most of the eighth of a second it takes,
which every build and every test of one would pay for an answer that almost never changes.
So the answer is cached, keyed on everything that decides it.
"""

import hashlib
import json
import subprocess
from html import escape
from pathlib import Path

import platformdirs

from . import PACKAGE_NAME
from .format import LOCKFILE, ROOT, bun

ASSETS = Path(__file__).parent / "assets"
SOURCE = ASSETS / "logo.src.svg"
LOGO = ASSETS / "logo.svg"
CONFIG = Path(__file__).with_name("logo.svgo.mjs")


def cache_path() -> Path:
    return platformdirs.user_cache_path(PACKAGE_NAME) / "logo.json"


def minify(source: Path) -> str:
    """What `svgo` makes of `source`."""
    result = subprocess.run(
        [
            bun(),
            "run",
            "--bun",
            "svgo",
            "--quiet",
            "--config",
            CONFIG,
            "--input",
            source,
            "--output",
            "-",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"`svgo` failed on `{source}`:\n{result.stderr.strip()}")
    return result.stdout


def write_logo(source: Path = SOURCE, logo: Path = LOGO, cache: Path | None = None) -> bool:
    """Write `logo` from `source`, saying whether that changed it.

    The key is the source, the configuration,
    `bun.lock`, which pins `svgo` and every package it uses,
    and which `bun` runs it, whose path names its version:
    anything else the same, the answer is too.
    A cache that cannot be read or written is only a slower build.
    """
    cache = cache or cache_path()
    key = hashlib.sha256(
        source.read_bytes() + CONFIG.read_bytes() + LOCKFILE.read_bytes() + bun().encode()
    ).hexdigest()
    cached: object
    try:
        cached = json.loads(cache.read_text())
    except OSError, ValueError:
        cached = None
    if isinstance(cached, dict) and cached.get("key") == key and isinstance(cached.get("svg"), str):
        svg = cached["svg"]
    else:
        svg = minify(source)
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"key": key, "svg": svg}))
        except OSError:
            pass
    if logo.exists() and logo.read_text() == svg:
        return False
    logo.write_text(svg)
    return True


SIGN_WIDTH = 170
"""How wide the poster's warning sign is: a little taller than the words beside it."""


LOGO_LEFT = 171
"""Where the poster's logo starts: what centres the logo, the warning sign,
and the words after them, `WARNING:` the widest of those."""

SIGN_LEFT = LOGO_LEFT + 487 + 40
"""Where the poster's warning sign starts, between the logo and the words."""

TEXT_LEFT = SIGN_LEFT + SIGN_WIDTH + 40
"""Where the poster's words start."""

POSTER_LINE = 12
"""The most characters a line of a warning poster holds, at its size beside the logo."""


def warning_poster(logo: str, kind: str) -> str:
    """What a video with a `Warning:` shows until it is played:
    the logo beside "WARNING:" and what it warns of, "Graphic Content" say.

    Laid out as ETA's own card for its videos, the logo on the dark blue it sits on,
    and made from the logo here, so an edit to the logo reaches it too.
    The words are text in the publication's own type, `system-ui`:
    an SVG shown as a picture cannot use the page's fonts, only the reader's.
    DejaVu Sans after it is for the PDF, since Typst has no `system-ui`
    and would otherwise set the words in the PDF's serif.
    """
    opening, _, rest = logo.partition(">")
    view_box = opening.split('viewBox="', 1)[1].split('"', 1)[0]
    drawing = rest.rsplit("</svg>", 1)[0]
    lines = ["WARNING:"]
    for word in kind.split():
        if len(lines) > 1 and len(f"{lines[-1]} {word}") <= POSTER_LINE:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    # Centred on the logo's middle, a line every 138.
    ys = [round(435 + (i - (len(lines) - 1) / 2) * 138) for i in range(len(lines))]
    text = "".join(
        f'<tspan x="{TEXT_LEFT}" y="{y}">{escape(line)}</tspan>'
        for y, line in zip(ys, lines, strict=True)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1719 787">'
        '<rect width="1719" height="787" fill="#000516"/>'
        f'<svg x="{LOGO_LEFT}" y="147" width="487" height="487" viewBox="{view_box}">'
        f"{drawing}</svg>"
        f"{_warning_sign(SIGN_LEFT, 147 + (487 + 150) // 2)}"
        '<text fill="#fff" font-family="system-ui, DejaVu Sans, sans-serif" font-size="128">'
        f"{text}</text></svg>\n"
    )


def _warning_sign(left: int, baseline: int) -> str:
    """The poster's ⚠, drawn rather than written: a picture has only the reader's fonts,
    which draw the character as an emoji, or as an outline, or not at all.
    In the amber of the notice above the video."""
    top = baseline - 150
    middle = left + SIGN_WIDTH // 2
    return (
        f'<path d="M{left + 8} {baseline - 8}H{left + SIGN_WIDTH - 8}L{middle} {top + 8}Z" '
        'fill="#d97706" stroke="#d97706" stroke-width="16" stroke-linejoin="round"/>'
        f'<rect x="{middle - 9}" y="{top + 45}" width="18" height="60" rx="9" fill="#000516"/>'
        f'<circle cx="{middle}" cy="{baseline - 26}" r="11" fill="#000516"/>'
    )
