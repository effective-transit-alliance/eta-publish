"""The headline and hero as Squarespace's page shows them, in a browser."""

import pytest
from docs_json import field
from paths import HOST
from playwright.sync_api import Route, sync_playwright
from test_conventions import build, para

from eta_publish.assets import read
from eta_publish.emit.html import HtmlEmitter
from eta_publish.squarespace import squarespace_page

NAVY = "rgb(37, 53, 81)"
CLEAR = "rgba(0, 0, 0, 0)"
WHITE = "rgb(255, 255, 255)"


@pytest.mark.parametrize(
    ("path", "band", "white"),
    [
        ("/reports/sas-west", NAVY, True),
        ("/briefs/too-damn-loud", NAVY, True),
        ("/statements/deinterlining", CLEAR, False),
        ("/public-comments/mta-board/2026-12-16", CLEAR, False),
    ],
)
def test_only_a_report_opens_on_the_navy_band(path: str, band: str, white: bool) -> None:
    doc = build(
        [
            para("Header", "HEADING_2"),
            field(f"URL: {path}"),
            para("Headline", "TITLE"),
            para("The first paragraph."),
        ]
    )
    html = squarespace_page(HtmlEmitter(site_url=HOST).emit(doc), "Title", HOST)

    def serve(route: Route) -> None:
        name = route.request.url.removeprefix(f"{HOST}/")
        if name == "":
            route.fulfill(body=html, content_type="text/html")
        elif name.endswith("publication.css"):
            route.fulfill(body=read("publication.css"), content_type="text/css")
        else:
            route.fulfill(status=404)

    with sync_playwright() as playwright:
        page = playwright.chromium.launch().new_page()
        page.route("**/*", serve)
        page.goto(f"{HOST}/")
        masthead = page.locator(".masthead")
        assert masthead.evaluate("m => getComputedStyle(m, '::before').backgroundColor") == band
        color = masthead.locator("h1").evaluate("h => getComputedStyle(h).color")
        assert (color == WHITE) is white
