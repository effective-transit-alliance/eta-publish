"""The social title card of a board meeting's public comments, drawn rather than pasted.

Laid out as ETA's own cards are: the logo on the left, a photo of the boardroom on the right,
and the headline over both, on a shade that darkens toward it.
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
from .nodes import Document, Image

OBJECT_ID = "board.card"

SIZE = (1200, 628)
HALF = SIZE[0] // 2
BACKGROUND = "#000616"
LOGO_AT = (37, 48)
LOGO_SIDE = 533

SHADE = (0, 11, 40, 78, 117, 152, 178, 179)
"""How dark the shade over the card is at even steps down it, out of 255."""

TITLE_SIZE = 64
TITLE_WEIGHT = 600
TOPICS_SIZE = 56
TOPICS_WEIGHT = 480
ONE_LINE = 44
"""The smallest the topics are set to fit on one line, before they are broken over more."""

SMALLEST = 30
LEADING = 1.2
TEXT_WIDTH = SIZE[0] - 2 * 48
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


def _set(doc: Document, font: Path) -> list[tuple[str, ImageFont.FreeTypeFont]]:
    """The headline's lines, as large as leaves the card's top clear:
    up to its colon in bold, then the month, then what the comments are about."""
    title, colon, topics = doc.title.partition(": ")
    month = "" if doc.board is None else f"{doc.board.day:%b %Y}"
    # The topics on one line, if they need not be much smaller for it.
    size = TOPICS_SIZE
    while size > ONE_LINE and _font(font, size, TOPICS_WEIGHT).getlength(topics) > TEXT_WIDTH:
        size -= 1
    if _font(font, size, TOPICS_WEIGHT).getlength(topics) > TEXT_WIDTH:
        size = TOPICS_SIZE
    scale = 1.0
    while True:
        bold = _font(font, round(TITLE_SIZE * scale), TITLE_WEIGHT)
        plain = _font(font, round(size * scale), TOPICS_WEIGHT)
        lines = [(line, bold) for line in _wrapped(title + colon.strip(), bold)]
        lines += [(line, plain) for text in (month, topics) for line in _wrapped(text, plain)]
        height = sum(each.size * LEADING for _, each in lines)
        if height <= TEXT_HEIGHT or size * scale <= SMALLEST:
            return lines
        scale -= 0.05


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

    lines = _set(doc, font)
    shadow = Pillow.new("L", SIZE)
    text = Pillow.new("L", SIZE)
    y = BOTTOM - sum(each.size * LEADING for _, each in lines)
    for line, each in lines:
        y += each.size * LEADING
        for layer, offset in ((shadow, 3), (text, 0)):
            at = (SIZE[0] / 2 + offset, y - each.size * (LEADING - 1) + offset)
            ImageDraw.Draw(layer).text(at, line, fill=255, font=each, anchor="ms")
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
