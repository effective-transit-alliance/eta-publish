"""Each public comment's part of its video, kept in Drive beside the document.

YouTube refuses every download from GitHub's servers, so CI can never have one from there.
A build on a person's machine downloads each comment's part, and uploads it to the folder
the document is in; `embeds.json` records its id, and every other build downloads that.
Where a comment's end has changed since, that build downloads it again and replaces the file,
and until then the others use the one there is, which starts at the same place.

Kept in the build cache by what part of which video it is, so each is downloaded once.
"""

from pathlib import Path
from secrets import token_hex
from typing import Any

lazy from yt_dlp import YoutubeDL
lazy from yt_dlp.utils import DownloadError, download_range_func

from . import console
from .board_meeting import clock_text
from .build_cache import cache_bytes, cached_path, read_cached
from .check_names import Check
from .nodes import Document, DriveClip, Embed, Shown, SpokenComment
lazy from .fetch import can_upload, download_drive_file, upload_beside

OPEN_ENDED = 60
"""How many seconds are kept of a comment that says only when it starts."""

TRIES = 3
"""How many times a clip is asked for, since YouTube drops some downloads partway."""


def _end(embed: Embed) -> int:
    return (embed.start or 0) + OPEN_ENDED if embed.end is None else embed.end


def recorded(doc: Document, embed: Embed) -> DriveClip | None:
    """The clip in Drive of `embed`, if one is recorded and is still of all of it."""
    clip = doc.media_clips.get(embed.url)
    return clip if clip is not None and clip.end == _end(embed) else None


def wants_upload(doc: Document, embed: Embed) -> bool:
    """Whether this build is one that can put `embed`'s clip in Drive, and it is not there."""
    return recorded(doc, embed) is None and can_upload()


def clip(doc: Document, comment: SpokenComment, embed: Embed) -> Path:
    """The clip of `embed`, from the cache, or else Drive, or else YouTube."""
    start, end = embed.start or 0, _end(embed)
    saved = doc.media_clips.get(embed.url)
    if saved is not None and not can_upload():
        end = saved.end
    kept = cached_path("videos/clips", f"{embed.key} {start} {end}", ".mp4")
    if read_cached(kept) is None:
        if saved is not None and saved.end == end:
            cache_bytes(kept, download_drive_file(saved.file_id))
        else:
            _from_youtube(embed.key, start, end, kept)
    if wants_upload(doc, embed):
        span = f"{clock_text(start)}-{clock_text(end)}".replace(":", ".")
        name = f"{doc.file_title} - {comment.speaker} ({span}).mp4"
        console.step("saving a comment's clip to Drive")
        try:
            file_id = upload_beside(doc.doc_id, name, kept, "video/mp4", replaces=saved)
        # Broad, as signing in is part of it: this build has its clip, whatever stopped the rest.
        except Exception as e:
            doc.warn(
                Check.CLIP_NOT_SAVED,
                "could not save {} in the document's Drive folder ({}), "
                "so the deployed page can't show who is speaking",
                Shown(name),
                str(e),
                marks=[embed.location],
            )
        else:
            doc.media_clips[embed.url] = DriveClip(file_id, end)
            console.write(console.note("saved {} in the document's Drive folder", Shown(name)))
    return kept


def _from_youtube(key: str, start: int, end: int, kept: Path) -> None:
    """Download only `start` to `end` of a video, cut there exactly, which encodes it again."""
    kept.parent.mkdir(parents=True, exist_ok=True)
    partial = kept.with_name(f"{token_hex(8)}.part.mp4")
    options: dict[str, Any] = {
        "format": (
            "bv[height<=1080][ext=mp4][vcodec^=avc1]+ba[ext=m4a]"
            "/bv[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"
        ),
        "merge_output_format": "mp4",
        "outtmpl": str(partial),
        "download_ranges": download_range_func([], [(start, end)]),
        "force_keyframes_at_cuts": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
    }
    try:
        for tried in range(1, TRIES + 1):
            try:
                # `yt-dlp` types `download_ranges` as less than it takes.
                with YoutubeDL(options) as ydl:  # pyrefly: ignore[bad-argument-type]
                    ydl.download([f"https://www.youtube.com/watch?v={key}"])
                break
            except DownloadError as e:
                # Refused outright, which asking again does not change.
                if tried == TRIES or "Sign in" in str(e):
                    raise
        if not partial.exists():
            raise ValueError("YouTube gave no video of that part")
        partial.replace(kept)
    finally:
        partial.unlink(missing_ok=True)
