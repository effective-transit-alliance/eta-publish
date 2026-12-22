"""The subway routes a document writes in brackets, as the MTA's service alerts do:
`[7]` for the round bullet, `[7X]` for the express diamond.

Each is drawn as its bullet wherever a publication's text goes,
and is the word for it, `7` or `7 express`, where only plain text can go.
Anything else in brackets is the text it is.
"""

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass(frozen=True)
class Bullet:
    """How a route's bullet is drawn, and what it says."""

    letters: str
    """What is written in it: the route without the `X` of an express one."""

    color: str
    text_color: str
    express: bool = False
    """Whether it is a diamond rather than a circle."""

    @property
    def spoken(self) -> str:
        """The bullet as plain text, for what cannot draw it, and for a screen reader."""
        return f"{self.letters} express" if self.express else self.letters


BULLETS: dict[str, Bullet] = {
    route: Bullet(route.removesuffix("X"), color, text_color, express=route.endswith("X"))
    for routes, color, text_color in (
        ("1 2 3", "#d82233", "#ffffff"),
        ("4 5 6 6X", "#009952", "#ffffff"),
        ("7 7X", "#9a38a1", "#ffffff"),
        ("A C E", "#0062cf", "#ffffff"),
        ("B D F FX M", "#eb6800", "#ffffff"),
        ("G", "#799534", "#ffffff"),
        ("J Z", "#8e5c33", "#ffffff"),
        ("L S", "#7c858c", "#ffffff"),
        ("N Q R W", "#f6bc26", "#000000"),
        ("SIR", "#08179c", "#ffffff"),
    )
    for route in routes.split()
}
"""Every route with a bullet, by what is written in its brackets.

The colors are the `route_color` and `route_text_color` of `routes.txt`
in the MTA's static subway GTFS, https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip,
linked from https://www.mta.info/developers, as of December 2026.
"""


def bracketed_routes(text: str) -> Iterator[tuple[int, int, str]]:
    """Each route in brackets in `text`: where it starts and ends, brackets included, and which.

    None in a URL, whose brackets are part of the address.
    """
    start = text.find("[")
    while start >= 0:
        end = text.find("]", start) + 1
        route = text[start + 1 : end - 1]
        if end and route in BULLETS and not _in_url(text, start, end):
            yield start, end, route
            start = text.find("[", end)
        else:
            start = text.find("[", start + 1)


def spoken(text: str) -> str:
    """`text` with each route in brackets as its bullet says it."""
    out = ""
    done = 0
    for start, end, route in bracketed_routes(text):
        out += text[done:start] + BULLETS[route].spoken
        done = end
    return out + text[done:]


def _in_url(text: str, start: int, end: int) -> bool:
    """Whether `text[start:end]` is in a word that is a URL."""
    first = start
    while first and not text[first - 1].isspace():
        first -= 1
    last = end
    while last < len(text) and not text[last].isspace():
        last += 1
    return "://" in text[first:last]
