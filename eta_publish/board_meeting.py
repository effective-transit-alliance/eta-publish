"""Public comments ETA staff gave at one meeting of the MTA Board or a committee of it.

The document's `URL:` line says so, and when: `/public-comments/mta-board/2026-12-16`.
From the date comes the MTA's own video of the meeting,
and from the time each comment was given at comes where in the video it is,
since YouTube says when a stream started.
On a day the board did not meet, its committees may have, one after another and some at once,
so the times also say which committee's meeting the comments were given at.

What YouTube says is recorded in `recording.json`, which is committed as `embeds.json` is:
the MTA posts most meetings on two channels, whose copies are cut a little differently,
so a later build has to play the one whose times were checked.
"""

import json
from collections.abc import Iterable
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

lazy import requests
lazy from yt_dlp import YoutubeDL

from . import console
from .check_names import Check
from .json_values import json_object, json_str
from .naming import BOARD_COMMENTS
from .nodes import (
    BoardMeeting,
    Document,
    Embed,
    Figure,
    Image,
    Inline,
    Platform,
    Recording,
    Shown,
    SpokenComment,
    Stretch,
    Text,
    plain_text,
)
lazy from .parse import with_bullets

BOARD_URL = f"/{BOARD_COMMENTS}/"
"""What a board meeting's `URL:` line starts with, before the meeting's date."""

PHOTO = "board.photo"
"""The boardroom photo's object id, which stands in for the Docs one other pictures have."""

PHOTO_URL = (
    "https://upload.wikimedia.org/wikipedia/commons/9/98/"
    "New_Board_Room_at_2_Broadway_%2816458634290%29.jpg"
)

PHOTO_CREDIT = "MTA (Patrick Cashin)"
"""Who the photo's license asks to be named:
under it on the page, and in the file of the social title card drawn on it."""

PHOTO_LICENSE = "CC BY 2.0, https://creativecommons.org/licenses/by/2.0/"

PHOTO_NAME = "mta_boardroom.jpg"

PHOTO_ALT = (
    "The MTA\u2019s boardroom during a meeting, with the board around a long table "
    "and staff and the public seated behind"
)

PHOTO_CAPTION = "The MTA\u2019s boardroom at 2 Broadway, during a meeting in 2015."

RECORDING_JSON = "recording.json"

NEW_YORK = ZoneInfo("America/New_York")

CHANNELS = ("@mta-live", "@mtainfo")
"""The YouTube channels the MTA streams its meetings on, the one with every recent meeting first."""

MISSING = 30
"""How many seconds shorter than its stream a video may be before some of it is missing.

The MTA's are 10 to 14 seconds longer than YouTube says the stream was."""

TIMEOUT = 30

HALF_DAY = 12 * 60 * 60

MISDATED = timedelta(days=60)
"""How much older than the meeting a stream is titled before the search stops at it.

The channels list the newest first, so the meeting is not past there,
unless a title has the wrong month."""


def board_meeting(url: str) -> BoardMeeting | None:
    """The meeting a `URL:` line is for, if it is for one."""
    path = f"/{url.strip().strip('/')}"
    if not path.startswith(BOARD_URL):
        return None
    try:
        return BoardMeeting(date.fromisoformat(path.removeprefix(BOARD_URL)))
    except ValueError:
        return None


def _clock(text: str) -> int | None:
    """`20:19` or `1:02:15` in seconds."""
    parts = text.strip().split(":")
    if len(parts) not in (2, 3) or not all(p.isascii() and p.isdigit() for p in parts):
        return None
    numbers = [int(part) for part in parts]
    if any(n >= 60 for n in numbers[1:]):
        return None
    seconds = 0
    for number in numbers:
        seconds = seconds * 60 + number
    return seconds


def _ends(text: str) -> list[str]:
    """The one or two ends of a range written with an en dash, a hyphen, or an em dash."""
    return [
        end.strip()
        for end in text.replace("\u2014", "\u2013").replace("-", "\u2013").split("\u2013")
    ]


def clip(text: str) -> Stretch | None:
    """A `Clip:` line's `20:19\u201321:40`, or `20:19` for all after it, in seconds."""
    ends = [_clock(end) for end in _ends(text)]
    match ends:
        case [int(start)]:
            return Stretch(start)
        case [int(start), int(end)] if start < end:
            return Stretch(start, end)
    return None


def spoken(text: str) -> Stretch | None:
    """A `Time:` line's `9:17:28\u20139:18:49 AM`, in seconds since midnight.

    The start takes the end's `AM` or `PM` where it has none of its own,
    unless that would put it after the end, as in `11:59\u201312:01 PM`."""
    times: list[int] = []
    half = ""
    for end in reversed(_ends(text)):
        written = end.upper().replace(".", "")
        if written.endswith(("AM", "PM")):
            half = written[-2:]
            written = written[:-2]
        elif not half:
            return None
        clock = _clock(written if written.count(":") == 2 else f"{written.strip()}:00")
        if clock is None or not 60 * 60 <= clock < 13 * 60 * 60:
            return None
        times.insert(0, clock % HALF_DAY + (HALF_DAY if half == "PM" else 0))
    match times:
        case [start]:
            return Stretch(start)
        case [start, end] if start < end:
            return Stretch(start, end)
        case [start, end] if start - HALF_DAY < end:
            # `11:59` before `12:01 PM` is in the morning.
            return Stretch(start - HALF_DAY, end)
    return None


def clock_text(seconds: int) -> str:
    """Seconds into a video as YouTube shows them: `20:19`, or `1:02:15` past an hour."""
    minutes, second = divmod(seconds, 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour}:{minute:02}:{second:02}" if hour else f"{minute}:{second:02}"


def listed(names: list[str]) -> str:
    """`A`, `A and B`, or `A, B, and C`."""
    if len(names) < 3:
        return " and ".join(names)
    return f"{', '.join(names[:-1])}, and {names[-1]}"


def describe(doc: Document) -> None:
    """Fill in what the document leaves out of the page: the headline and the picture."""
    if doc.board is None:
        return
    photo = Image(
        object_id=PHOTO,
        filename=PHOTO_NAME.removesuffix(".jpg"),
        named=True,
        alt=PHOTO_ALT,
        live_uri=PHOTO_URL,
    )
    doc.board.photo = photo
    if not doc.blocks or not isinstance(doc.blocks[0], Figure | Embed):
        opening = Figure(
            image=photo,
            caption=[Text(PHOTO_CAPTION)],
            credit=[Text(f"Credit: {PHOTO_CREDIT}")],
        )
        doc.blocks.insert(0, opening)
    topics = [comment.topic for comment in doc.comments if comment.topic]
    if not doc.title:
        for n, topic in enumerate(topics):
            if n:
                last = n == len(topics) - 1
                comma = "," if len(topics) > 2 else ""
                doc.headline.append(Text(f"{comma} and " if last else ", "))
            doc.headline += topic
        doc.title = plain_text(with_bullets(doc.headline))


def name_meeting(doc: Document) -> None:
    """Say which meeting it was: over the headline, in the title, and in the summaries.

    Once the video is known, whose title is what says which committee's it was.
    Only the summaries do: the title is the same for all of the board's meetings."""
    if doc.board is None:
        return
    day = doc.board.day
    comment = "MTA Board Meeting Public Comment"
    meeting = f"{comment} ({day:%b %Y})"
    if doc.title:
        doc.overline = (comment, f"{day:%B %Y}")
        doc.title = f"{meeting}: {doc.title}"
    else:
        doc.title = meeting
    about = listed([plain_text(with_bullets(c.topic)) for c in doc.comments if c.topic])
    meeting_date = f"{day:%B} {day.day}, {day.year}"
    summary = f"ETA's public comments at the {meeting_date} {meeting_name(doc.board)}"
    summary = summary.replace("'", "\u2019") + (f" on {about}." if about else ".")
    for field in ("Short", "SEO Description"):
        if not doc.meta.get(field, "").strip():
            doc.meta[field] = summary


def cut(embed: Embed, stretch: Stretch) -> None:
    """Have `embed` play only `stretch` of a YouTube video, its link starting there too."""
    embed.start = stretch.start
    embed.end = stretch.end
    embed.url = f"https://www.youtube.com/watch?v={embed.key}&t={stretch.start}s"


def titled_date(title: str) -> date | None:
    """The date the MTA ends a video's title with: `MTA Board Meeting - 12/16/2026`, or `/26`."""
    written = title.rpartition(" - ")[2].strip()
    for style in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(written, style).date()
        except ValueError:
            continue
    return None


def is_of(title: str, day: date) -> bool:
    """Whether a stream called `title` is of the whole board's meeting on `day`.

    `MTA Joint Committee & Board Meeting` is, and `MTA Board - Finance Committee Meeting` is not."""
    return "board meeting" in title.casefold() and titled_date(title) == day


def committee(title: str) -> str:
    """Which committee's meeting a stream called `title` is of, or nothing if it is of none's.

    `NYCT Committee` for `MTA Board - NYCT/Bus Committee Meeting - 10/26/2026`,
    since NYCT includes the buses."""
    name, found, _ = title.partition(" Committee Meeting")
    if not found:
        return ""
    name = name.removeprefix("MTA ").removeprefix("Board - ").strip()
    return f"{'NYCT' if name == 'NYCT/Bus' else name} Committee"


def met(board: BoardMeeting) -> str:
    """Which of the board's committees met, `NYCT Committee`, or nothing if the board did."""
    return committee(board.recording.title) if board.recording is not None else ""


def meeting_name(board: BoardMeeting) -> str:
    """The meeting in a sentence: `MTA Board meeting`, or `MTA Board's NYCT Committee meeting`."""
    whose = met(board)
    return f"MTA Board\u2019s {whose} meeting" if whose else "MTA Board meeting"


def find_videos(day: date) -> tuple[str, dict[str, str]]:
    """The id of the MTA's video of the board meeting on `day`, or nothing.

    With nothing, also those of the committees' meetings that day, by committee."""
    committees: dict[str, str] = {}
    options = {"quiet": True, "no_warnings": True, "extract_flat": True}
    with YoutubeDL(options) as ydl:
        for channel in CHANNELS:
            url = f"https://www.youtube.com/{channel}/streams"
            listing = json_object(ydl.extract_info(url, download=False, process=False))
            entries = listing["entries"]
            # A generator that asks for each page of the channel as it is reached.
            assert isinstance(entries, Iterable)
            for item in entries:
                entry = json_object(item)
                title = json_str(entry.get("title") or "")
                if is_of(title, day):
                    return json_str(entry["id"]), {}
                titled = titled_date(title)
                if titled == day and committee(title):
                    committees.setdefault(committee(title), json_str(entry["id"]))
                elif titled is not None and titled < day - MISDATED:
                    break
    return "", committees


def _has_comments(doc: Document, recording: Recording, day: date) -> bool:
    """Whether every comment given a time was given during `recording`, and there is one."""
    started = datetime.fromisoformat(recording.started) if recording.started else None
    at = [_in_video(c, day, started) for c in doc.comments if c.embed is None and c.time]
    return bool(at) and all(s is not None and 0 <= s.start < recording.length for s in at)


def _find(doc: Document, board: BoardMeeting, http: requests.Session) -> Recording | None:
    """The board's meeting that day, or the one committee's that the comments were given during."""
    key, committees = find_videos(board.day)
    if key:
        return read_video(key, http)
    during = {
        name: recording
        for name, video in committees.items()
        if _has_comments(doc, recording := read_video(video, http), board.day)
    }
    if len(during) > 1:
        board.failure = f"the times given are in the meetings of the {listed(list(during))}"
        return None
    return next(iter(during.values()), None)


def read_video(key: str, http: requests.Session) -> Recording:
    """What a YouTube video's own page says of it, which is where a stream's times are."""
    answer = http.get(
        f"https://www.youtube.com/watch?v={key}",
        timeout=TIMEOUT,
        headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"},
    )
    answer.raise_for_status()

    def told(name: str) -> dict[str, object]:
        _, found, rest = answer.text.partition(f'"{name}":')
        return json_object(json.JSONDecoder().raw_decode(rest)[0]) if found else {}

    details = told("videoDetails")
    stream = told("liveBroadcastDetails")
    if not details:
        raise ValueError(f"YouTube does not describe the video `{key}`")
    return Recording(
        key=key,
        title=json_str(details["title"]),
        length=int(json_str(details["lengthSeconds"])),
        started=json_str(stream.get("startTimestamp") or ""),
        ended=json_str(stream.get("endTimestamp") or ""),
    )


def read_recording(doc: Document, dest: Path) -> None:
    """Tell `doc` which video of its meeting the last build found, if it is still the one."""
    index = dest / RECORDING_JSON
    if doc.board is None or not index.is_file():
        return
    saved = json.loads(index.read_text())
    day = doc.board.day
    video = doc.board.video
    if saved.pop("day") == day.isoformat() and (video is None or video.key == saved["key"]):
        recording = Recording(**saved)
        # A committee's was chosen by the comments' times, which may have been corrected since.
        if video is None and committee(recording.title) and not _has_comments(doc, recording, day):
            return
        doc.board.recording = recording


def write_recording(doc: Document, dest: Path) -> None:
    index = dest / RECORDING_JSON
    if doc.board is None or doc.board.recording is None:
        index.unlink(missing_ok=True)
        return
    record = {"day": doc.board.day.isoformat(), **asdict(doc.board.recording)}
    index.write_text(json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def look_up_recording(doc: Document, http: requests.Session | None = None) -> None:
    """Find the meeting's video, by the header's `Video:` link or the date and the comments' times.

    A failure only warns, and nothing is recorded, so the next build asks again."""
    board = doc.board
    if board is None or board.recording is not None:
        return
    console.step("finding the meeting's video")
    try:
        http = http or requests.Session()
        found = (
            _find(doc, board, http) if board.video is None else read_video(board.video.key, http)
        )
    # Broad, as an embed's lookup is: `yt-dlp` and a page that changed raise what they like.
    except Exception as e:
        board.failure = str(e) or type(e).__name__
        return
    # A stream still going has no end, and its length is not its length yet.
    if found is not None and (not found.started or bool(found.ended)):
        board.recording = found


def place_comments(doc: Document) -> None:
    """Give each comment its stretch of the meeting's video, and warn of each left without one."""
    board = doc.board
    if board is None:
        return
    waiting = [c for c in doc.comments if c.embed is None and (c.time or c.clip)]
    recording = board.recording
    where = doc.header_line("Video") or doc.header_line("URL")
    if recording is None:
        if waiting:
            why = f" ({board.failure})" if board.failure else ""
            doc.warn(
                Check.BOARD_VIDEO_NOT_FOUND,
                "no MTA video of the board or committee meeting on {} was found{}, "
                "so the comments have none; "
                "check the date in {} and each {} line, or link the video on a {} line",
                Shown(board.day.isoformat()),
                why,
                Shown("URL:"),
                Shown("Time:"),
                Shown("Video:"),
                marks=[where],
            )
        return
    said = titled_date(recording.title)
    if said is not None and said != board.day:
        doc.warn(
            Check.BOARD_VIDEO_OF_ANOTHER_DAY,
            "the {} line links {}, which is not of the meeting on {}",
            Shown("Video:"),
            Shown(recording.title),
            Shown(board.day.isoformat()),
            marks=[where],
        )
    started = datetime.fromisoformat(recording.started) if recording.started else None
    if started is not None and recording.ended:
        streamed = (datetime.fromisoformat(recording.ended) - started).total_seconds()
        missing = round(streamed) - recording.length
        if missing > MISSING and any(c.clip is None for c in waiting):
            doc.warn(
                Check.BOARD_VIDEO_INCOMPLETE,
                "the meeting's video is {} seconds shorter than its stream was, "
                "so a comment may start or end up to that much early; "
                "check each, and correct it with a {} line",
                str(missing),
                Shown("Clip:"),
                marks=[where],
            )
    for comment in waiting:
        stretch = comment.clip or _in_video(comment, board.day, started)
        if stretch is None or not 0 <= stretch.start < recording.length:
            doc.warn(
                Check.COMMENT_OUTSIDE_VIDEO,
                "the comment by {} is not in the meeting's video at the time given; "
                "if it is in the MTA\u2019s video of additional public comments, "
                "link that on a {} line under it, with a {} line for where",
                Shown(comment.speaker),
                Shown("Video:"),
                Shown("Clip:"),
                marks=[comment.location],
                about=comment.speaker,
            )
            continue
        if stretch.end is not None:
            stretch = replace(stretch, end=min(stretch.end, recording.length))
        comment.embed = Embed(
            url="",
            platform=Platform.YOUTUBE,
            key=recording.key,
            cited=False,
            location=comment.location,
        )
        cut(comment.embed, stretch)


def _in_video(comment: SpokenComment, day: date, started: datetime | None) -> Stretch | None:
    """Where in a video that started at `started` a comment is, from when it was given."""
    if comment.time is None or started is None:
        return None
    # On the clock's midnight, which a day the clocks change is not 24 hours from.
    midnight = datetime(day.year, day.month, day.day)

    def into(seconds: int) -> int:
        at = (midnight + timedelta(seconds=seconds)).replace(tzinfo=NEW_YORK)
        return round((at - started).total_seconds())

    end = comment.time.end
    return Stretch(into(comment.time.start), None if end is None else into(end))


def byline(comment: SpokenComment, board: BoardMeeting, href: str | None) -> list[Inline]:
    """Who gave a comment, at which committee if it was at one, and when, set under its heading."""
    day = board.day
    when = f"{day:%B} {day.day}, {day.year}"
    if comment.time is not None:
        at = datetime(day.year, day.month, day.day) + timedelta(seconds=comment.time.start)
        when += f", {at:%-I:%M %p}"
    whose = met(board)
    at_committee = f" \u00b7 {whose}" if whose else ""
    return [
        Text(comment.speaker, bold=True, href=href),
        Text(f"{at_committee} \u00b7 {when}"),
    ]
