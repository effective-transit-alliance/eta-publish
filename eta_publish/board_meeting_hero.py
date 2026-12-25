"""The picture a board meeting's page opens with: everyone who spoke, side by side.

Made of the frame each comment's video shows (see `embeds.download`),
so it is of this meeting, where the boardroom's photo would be the same on every page.
That photo is still what the page opens with where a frame could not be had.
"""

from pathlib import Path

lazy from PIL import Image as Pillow
lazy from PIL import ImageOps

from .board_meeting import PHOTO, listed, meeting_name
from .naming import IMAGE_DIR
from .nodes import Document, Figure, Image, Text

SPEAKERS = "board.speakers"
"""The picture's object id, which stands in for the Docs one other pictures have."""

SIZE = (1920, 1080)
GAP = 8
MOST = 4
"""How many speakers it shows, the first to speak: with more, each is too narrow to see."""


def write_speakers(doc: Document, dest: Path) -> Path | None:
    """Open `doc` with its speakers rather than the boardroom, drawn if their frames are here.

    A build that writes no pictures still names it, from what `embeds.json` says are frames,
    so it writes the same page. Returns the picture's path if it was drawn.
    """
    first = doc.blocks[0] if doc.blocks else None
    if doc.board is None or not isinstance(first, Figure) or first.image.object_id != PHOTO:
        return None
    # One for each person, however many comments they gave.
    frames: dict[str, str] = {}
    for comment in doc.comments:
        if comment.embed is None or comment.embed.url not in doc.media_frames:
            return None
        frames.setdefault(comment.speaker, doc.media_files[comment.embed.url])
    if not frames:
        return None
    shown = dict(list(frames.items())[:MOST])
    day = doc.board.day
    stem = f"speakers-mta-board-{day.isoformat()}"
    beside = ", side by side" if len(shown) > 1 else ""
    order = "From left, " if len(shown) > 1 else ""
    caption = (
        f"{order}{listed(list(shown))} speaking at the {meeting_name(doc.board)} "
        f"on {day:%B} {day.day}, {day.year}."
    )
    alt = f"{listed(list(shown))} speaking at the {meeting_name(doc.board)}{beside}"
    doc.blocks[0] = Figure(
        image=Image(object_id=SPEAKERS, filename=stem, alt=alt),
        caption=[Text(caption)],
        credit=[Text("Credit: MTA")],
    )
    doc.image_files[SPEAKERS] = f"{stem}.jpg"
    doc.image_shapes[SPEAKERS] = SIZE
    paths = [dest / IMAGE_DIR / file for file in shown.values()]
    if not all(path.is_file() for path in paths):
        return None
    out = Pillow.new("RGB", SIZE, "white")
    for n, path in enumerate(paths):
        left = round(n * (SIZE[0] + GAP) / len(paths))
        right = round((n + 1) * (SIZE[0] + GAP) / len(paths)) - GAP
        with Pillow.open(path) as frame:
            out.paste(ImageOps.fit(frame.convert("RGB"), (right - left, SIZE[1])), (left, 0))
    drawn = dest / IMAGE_DIR / f"{stem}.jpg"
    # As a new file: a link to a kept one is not to be written through.
    drawn.unlink(missing_ok=True)
    out.save(drawn, "JPEG", quality=90)
    return drawn
