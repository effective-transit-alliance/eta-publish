"""The social title card of a board meeting's public comments, drawn rather than pasted.

Laid out as ETA's own cards are: the logo on the left, a photo of the boardroom on the right,
and the headline over both, on a shade that darkens toward it,
under the line the page has above its own.
The headline is made of the comments' headings, so a card made by hand
would be out of date whenever one is added or renamed.
"""

import io
from pathlib import Path

lazy import resvg_py
lazy from PIL import ExifTags, ImageDraw, ImageFilter, ImageFont, ImageOps
lazy from PIL import Image as Pillow

from .board_meeting import PHOTO, PHOTO_CREDIT, PHOTO_LICENSE
from .check_names import Check
from .fonts import YALDEVI
from .logo import LOGO
from .naming import replace_bytes
from .nodes import Document, Image, plain_text
from .parse import with_bullets

OBJECT_ID = "board.card"

SIZE = (1200, 628)
HALF = SIZE[0] // 2
BACKGROUND = "#000616"
LOGO_AT = (37, 48)
LOGO_SIDE = 533

SHADE = (0, 11, 40, 78, 117, 152, 178, 179)
"""How dark the shade over the card is at even steps down it, out of 255."""

TITLE_SIZE = 72
TITLE_WEIGHT = 600
OVERLINE_SIZE = 46
OVERLINE_WEIGHT = 480
OVERLINE_GAP = 20
"""How far the rule under the line above the headline is from each of them."""

SMALLEST = 30
LEADING = 1.2
MARGIN = 48
TEXT_WIDTH = SIZE[0] - 2 * MARGIN
TEXT_HEIGHT = 330
"""How much of the card the headline may cover, leaving the top of the logo and the photo clear."""
BOTTOM = SIZE[1] - 24


def write_board_meeting_card(doc: Document, outdir: Path, fonts_dir: Path, *, draw: bool) -> None:
    """Draw `doc`'s card into `outdir`, if it is a board meeting's with none of its own.

    `draw` is whether this build writes pictures at all:
    one that does not still names the card, whose name says nothing about what is in it.
    A photo that is not there leaves the page with no card, and warns.
    """
    if doc.board is None or doc.card is not None:
        return
    stem = f"social_card-mta-board-{doc.board.day.isoformat()}"
    name = f"{stem}.jpg"
    if draw:
        photo = outdir / doc.image_files.get(PHOTO, PHOTO)
        if not photo.is_file():
            doc.warn(
                Check.SOCIAL_CARD_NOT_DRAWN,
                "there is no photo of the boardroom to draw the social title card on, "
                "so there is no card; build with the network to download it",
            )
            return
        replace_bytes(outdir / name, card(doc, photo.read_bytes(), fonts_dir / YALDEVI.ttf))
    doc.card = Image(object_id=OBJECT_ID, filename=stem, alt=doc.title)
    doc.image_files[OBJECT_ID] = name
    doc.image_shapes[OBJECT_ID] = SIZE


def _font(path: Path, size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(path, size)
    font.set_variation_by_axes([weight])
    return font


def _wrapped(text: str, font: ImageFont.FreeTypeFont) -> list[str]:
    """`text` in as few lines as fit the card, broken so that they are as even as they can be."""

    def broken(width: float) -> list[str]:
        out: list[str] = []
        for word in text.split():
            if out and font.getlength(f"{out[-1]} {word}") <= width:
                out[-1] += f" {word}"
            else:
                out.append(word)
        return out

    fewest = broken(TEXT_WIDTH)
    width = TEXT_WIDTH
    while width > 0 and len(broken(width - 10)) == len(fewest):
        width -= 10
    return broken(width)


def _set(text: str, font: Path, height: int) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """`text`'s lines, as large as fits them in `height`."""
    size = TITLE_SIZE
    while True:
        bold = _font(font, size, TITLE_WEIGHT)
        lines = _wrapped(text, bold)
        if len(lines) * size * LEADING <= height or size <= SMALLEST:
            return lines, bold
        size -= 2


def card(doc: Document, photo: bytes, font: Path) -> bytes:
    """The card as a JPEG."""
    out = Pillow.new("RGB", SIZE, BACKGROUND)
    logo = resvg_py.svg_to_bytes(svg_string=LOGO.read_text(), width=LOGO_SIDE, height=LOGO_SIDE)
    with Pillow.open(io.BytesIO(bytes(logo))) as drawn:
        out.paste(drawn.convert("RGB"), LOGO_AT, drawn.convert("RGBA"))
    with Pillow.open(io.BytesIO(photo)) as room:
        right = ImageOps.fit(ImageOps.exif_transpose(room).convert("RGB"), (HALF, SIZE[1]))
    out.paste(right, (HALF, 0))

    shade = Pillow.new("L", (1, len(SHADE)))
    shade.putdata(SHADE)
    out.paste("black", (0, 0), shade.resize(SIZE, Pillow.Resampling.BILINEAR))

    over = OVERLINE_SIZE + 2 * OVERLINE_GAP if doc.overline is not None else 0
    headline = plain_text(with_bullets(doc.headline)) or doc.title
    lines, bold = _set(headline, font, TEXT_HEIGHT - over)
    shadow = Pillow.new("L", SIZE)
    text = Pillow.new("L", SIZE)
    top = BOTTOM - len(lines) * bold.size * LEADING
    for layer, offset in ((shadow, 3), (text, 0)):
        draw = ImageDraw.Draw(layer)
        for n, line in enumerate(lines, 1):
            at = (SIZE[0] / 2 + offset, top + (n * LEADING - (LEADING - 1)) * bold.size + offset)
            draw.text(at, line, fill=255, font=bold, anchor="ms")
        if doc.overline is not None:
            left, right = doc.overline
            small = _font(font, OVERLINE_SIZE, OVERLINE_WEIGHT)
            small_bold = _font(font, OVERLINE_SIZE, TITLE_WEIGHT)
            rule = top - OVERLINE_GAP + offset
            start, end = MARGIN + offset, SIZE[0] - MARGIN + offset
            draw.text((start, rule - OVERLINE_GAP), left, fill=255, font=small, anchor="ls")
            draw.text((end, rule - OVERLINE_GAP), right, fill=255, font=small_bold, anchor="rs")
            draw.line((start, rule, end, rule), fill=255, width=2)
    # Twice, so it is dark enough to read the headline over a bright photo.
    for _ in range(2):
        out.paste("black", (0, 0), shadow.filter(ImageFilter.GaussianBlur(4)))
    out.paste("white", (0, 0), text)
    written = io.BytesIO()
    # In the file rather than drawn on it, which goes wherever the card does.
    exif = Pillow.Exif()
    exif[ExifTags.Base.Artist] = PHOTO_CREDIT
    exif[ExifTags.Base.Copyright] = f"Photo: {PHOTO_CREDIT}, {PHOTO_LICENSE}"
    out.save(written, "JPEG", quality=90, exif=exif)
    return written.getvalue()
