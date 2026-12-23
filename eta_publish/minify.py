"""The `.min` copies of what a build wrote: smaller to paste and to serve, and drawn the same.

`report.partial.min.html` is `report.partial.html` minified,
linking `publication.min.css` and `publication.min.js`
where `report.partial.html` links `publication.css` and `publication.js`.
It is the one to paste into a Squarespace code block: a fifth to a quarter smaller,
which is that much further under the code block's limit and that much less for the editor to save.

None of it is committed. The formatted files are what a diff reviews,
and these are made from them by tools that `mise.toml` and `bun.lock` pin, on every build,
locally and on GitHub Pages alike.

`minhtml` for the page, which drops a space between two tags only where it draws nothing.
`lightningcss` for the stylesheets and `oxc` for the script, as `minify.mjs` says,
each writing a source map that carries the file as written.
"""

import subprocess
from pathlib import Path

from .format import bun, pinned

SCRIPT = Path(__file__).with_name("minify.mjs")

FRAGMENT_ASSETS = ("publication.css", "publication.js")
"""What `report.partial.html` links,
and so what `report.partial.min.html` links the `.min` copies of."""

PAGE_ASSETS = ("page.css", *FRAGMENT_ASSETS)
"""What a publication's page, `report.html`, links."""

MIN_ASSETS = ("publication.min.css", "publication.min.js")
"""What `report.partial.min.html` links, each with its source map beside it as `<name>.map`."""


def min_name(name: str) -> str:
    """`report.partial.min.html` for `report.partial.html`, and the same for any file name."""
    stem, dot, suffix = name.rpartition(".")
    return f"{stem}.min{dot}{suffix}"


def is_min(name: str) -> bool:
    """Whether `name` is one of the `.min` copies, which a glob for the originals also finds."""
    return ".min." in name


def assets(directory: Path) -> list[Path]:
    """Write the `.min` copy of each of `PAGE_ASSETS` beside it,
    with its source map, returning what was written."""
    _run(
        [
            bun(),
            str(SCRIPT),
            # Where it runs, rather than `directory` again, which a relative one
            # would name from inside itself.
            ".",
            *PAGE_ASSETS,
        ],
        directory,
    )
    names = [min_name(name) for name in PAGE_ASSETS]
    return [directory / f for name in names for f in (name, f"{name}.map")]


def minhtml() -> str:
    """The `minhtml` that `mise.toml` pins."""
    return pinned("github:wilsonzlin/minify-html", "minhtml")


def page(source: Path, asset_base: str, linked: tuple[str, ...] = FRAGMENT_ASSETS) -> Path:
    """Write `source` minified beside it, linking the `.min` copies of `linked` at `asset_base`.

    A page that does not link each of them there exactly once
    is refused rather than written still linking the unminified ones,
    which would only look like it worked.
    """
    html = source.read_text()
    for name in linked:
        href = f'"{asset_base}/{name}"'
        if html.count(href) != 1:
            raise RuntimeError(
                f"`{source.name}` links `{href}` {html.count(href)} times rather than once, "
                "so it has no minified copy"
            )
        html = html.replace(href, f'"{asset_base}/{min_name(name)}"')
    dest = source.with_name(min_name(source.name))
    _run(
        [
            minhtml(),
            # Neither is the one to leave out, for a fragment that is pasted into a page
            # that has its own `<html>` and `<head>`, or anywhere else.
            "--keep-closing-tags",
            "--keep-html-and-head-opening-tags",
            "--output",
            dest.name,
        ],
        source.parent,
        stdin=html,
    )
    return dest


def _run(args: list[str], cwd: Path, stdin: str | None = None) -> None:
    result = subprocess.run(args, cwd=cwd, input=stdin, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"`{Path(args[0]).name}` failed in `{cwd}`:\n{result.stderr.strip()}")
