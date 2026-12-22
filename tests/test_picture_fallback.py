"""A live page whose pictures' files a later build renamed, in a browser."""

import io

import pytest
from paths import HOST
from PIL import Image
from playwright.sync_api import Route, expect, sync_playwright
from test_conventions import build, image, para

from eta_publish.assets import read
from eta_publish.emit.html import HtmlEmitter
from eta_publish.squarespace import squarespace_page

ORIGINAL = "images/train.jpg"
COPY = "images/web/train-1600w"


@pytest.mark.parametrize(
    ("gone", "shown", "linked"),
    [
        (COPY, ORIGINAL, ORIGINAL),
        (ORIGINAL, f"{COPY}.avif", f"{COPY}.webp"),
    ],
)
def test_a_picture_with_one_file_gone_uses_the_other(gone: str, shown: str, linked: str) -> None:
    doc = build([para("Headline", "TITLE"), image(), para("The first paragraph.")])
    doc.image_files["io.1"] = "train.jpg"
    doc.image_shapes["io.1"] = (2000, 1000)
    fragment = HtmlEmitter(image_base=f"{HOST}/images", site_url=HOST).emit(doc)
    html = squarespace_page(fragment, "Title", HOST)
    photo = io.BytesIO()
    Image.new("RGB", (2000, 1000), "red").save(photo, "JPEG")

    def serve(route: Route) -> None:
        path = route.request.url.removeprefix(f"{HOST}/")
        if path == "":
            route.fulfill(body=html, content_type="text/html")
        elif path.endswith(("publication.css", "publication.js")):
            name = path.rpartition("/")[2]
            kind = "css" if name.endswith("css") else "javascript"
            route.fulfill(body=read(name), content_type=f"text/{kind}")
        elif path.startswith("images/") and not path.startswith(gone):
            # The browser goes by the bytes, whatever the copy's extension says.
            route.fulfill(body=photo.getvalue(), content_type="image/jpeg")
        else:
            route.fulfill(status=404)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        # Sharp enough a screen to be sent the largest copy.
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
        page.route("**/*", serve)
        page.goto(f"{HOST}/")
        picture = page.locator(".full-size img")
        expect(picture).to_have_js_property("currentSrc", f"{HOST}/{shown}")
        expect(picture).not_to_have_js_property("naturalWidth", 0)
        picture.click()
        link = page.locator(".lightbox-media")
        expect(link).to_have_attribute("href", f"{HOST}/{linked}")
        # The lightbox's picture is the largest WebP copy alone.
        large = ORIGINAL if gone == COPY else f"{COPY}.webp"
        expect(link.locator("img")).to_have_js_property("currentSrc", f"{HOST}/{large}")
        expect(link.locator("img")).not_to_have_js_property("naturalWidth", 0)
        browser.close()
